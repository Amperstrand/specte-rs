//! The slot of the smartcard on the board: USART2 in its smartcard mode, behind the
//! `Characters` of `specte-satochip` (`iso7816`). Built with the feature `satochip`.
//!
//! **On a unit of the bench the line spoke to the card, and the journeys ran on the board**
//! (report 6, `docs/research/experiments/2026-12-07-hardware-hil/
//! rust-board-06-satochip-on-the-board.md`): the ten journeys of `satochip_journey.py`, the
//! test vector written to the card from the device, a signature judged by Bitcoin Core, the
//! PIN, the session. The T=1 above it is proved on the host, against a peer that speaks it
//! as a card does
//! (`rust/satochip/tests/t1.rs`); the registers here are those of the legacy's reader
//! (`f469-disco` `usermods/scard`, `util.py:15-23`, and the netlist of the Specter Shield).
//! The boot report says what the slot holds ([`wallet`]).
//!
//! Two features are of a bench, and no image of a user has them. `card-relay` makes the
//! card the host's: the wallet does not take it, and the console command `card` reaches the
//! slot (`Reader`), so that a host sets the card up and speaks to it over the console: every
//! command but `GET_STATUS` inside the secure channel of the card, and no PIN in the clear.
//! `bench-console` puts a keeper on the console
//! (`KEEPER_BYTES` every `KEEPER_TICKS`, in `main.rs`): a console daemon that waits for a
//! thousand bytes before it looks at what a tool wrote is kept turning (`rust/board/README.md`,
//! "The console line").
//!
//! The shield wires `SC_IO` to `PA2` alone, and `PA3`, the receiver of the legacy, is a dummy
//! its board does not route: so the legacy hears the card through the pin of its transmitter,
//! keeps the receiver on and drops its own characters as they come back
//! (`ports/stm32/scard_io.c:292`, `358-363`), where [`Usart2Chars::send`] switches the
//! receiver off for a character. The smartcard mode is set after the USART is enabled
//! ([`Slot::into_line`]): written before, the unit heard nothing at all. And `PC2` reads
//! high with a card seated and the card unpowered, before the first reset of it (the
//! datasheet says so, section 6.10: outside a session `OFF` is low without a card and high
//! with one; a unit of the bench that reads it low with a card seated makes every reset
//! answer `CardAbsent`).
//!
//! The card is always taken from cold: [`Characters::deactivate`], the supply gone, then
//! [`Characters::activate`]. A reset with the supply on is a reset too (a warm reset), but
//! it is not what [`specte_smartcard::CardTransport::reset`] promises: a card that lost
//! its session. The applet of v0.14 counts power cycles for its reset to the factory state.
//!
//! The line (RM0386, "USART", smartcard mode): a character is 8 bits and an even parity
//! in 9 bits; the ATR comes in 1.5 stop bits and a guard time of 16, the blocks of T=1 in
//! 1 stop bit and the guard time the card asks for. (The legacy leaves the line in the
//! framing of the ATR for the blocks too, `ports/stm32/scard_io.c:174-196`: this line goes
//! to the framing of the blocks after the ATR, and back at each reset.)
//!
//! The clock of the card is the clock of the peripheral (45 MHz on APB1) by twice the
//! prescaler of 5: 4.5 MHz. The divider makes one element of time of 372 clocks of the
//! card, whatever the clock of the peripheral is (`USARTDIV = 46.5 x prescaler`): the card
//! at its default ratio, `TA1` not negotiated.
//!
//! The pins:
//! - `PA2`, `USART2_TX`: the I/O line of the card (open drain, pulled up);
//! - `PA4`, `USART2_CK`: the clock of the card (push pull);
//! - `PG10`: the reset of the card, as the ST8034HN drives it: low while asserted, high
//!   once released (the card answers with the ATR);
//! - `PC5`: `CMDVCC` of the ST8034HN: low gives the card its 5 V;
//! - `PC2`: `OFF` of the ST8034HN: read while the card has no supply, where it is high
//!   with a card in the seat and low without one. Inside a session it says the card left.

#[cfg(not(feature = "card-relay"))]
use alloc::boxed::Box;

use embassy_stm32::peripherals;
use embassy_stm32::Peri;
use embassy_time::{block_for, Duration, Instant};
#[cfg(feature = "card-relay")]
use specte_device::session::CardAsk;
use specte_satochip::iso7816::Characters;
#[cfg(not(feature = "card-relay"))]
use specte_satochip::SatochipKey;
use specte_smartcard::TransportError;
use stm32_metapac::gpio::vals;
use stm32_metapac::{usart, GPIOA, GPIOC, GPIOG, RCC, USART2};

/// The clock the card is given, in hertz: what its waits are counted in.
pub const CARD_CLOCK_HZ: u32 = 4_500_000;

/// The prescaler of the clock of the card: the peripheral clock by twice this.
const PRESCALER: u8 = 5;
/// The divider of the line: `USARTDIV` is 46.5 times the prescaler, in 12 bits and 4.
const DIVIDER: u16 = 3720;
/// The guard time of the ATR, in elements of time.
const ATR_GUARD: u8 = 16;
/// The reset of the card is held for this long once it has its supply (the legacy holds
/// it as long: `RESET_TIME_MS`): `tACT` is 400 to 40 000 clocks of the card, 89 µs to
/// 8.9 ms at the clock here.
const ACTIVATE_MS: u64 = 5;
/// The supply is off for at least this long before it comes again: `tDEACT` is 250 µs at
/// most (35 µs and 90 µs at least and typically; ST8034HN, section 6.8), the supply takes
/// its time to fall, and the clock of the card must be stable for 5 µs before the next
/// activation.
const DEACTIVATE_MS: u64 = 1;
/// No character is on the line longer than this.
const CHARACTER_MS: u64 = 100;

/// The slot of the smartcard, as the board gives it at boot: USART2, the I/O line, the
/// clock of the card, its reset, its supply, and the pin that says whether it is seated.
pub struct Slot {
    pub usart: Peri<'static, peripherals::USART2>,
    pub io: Peri<'static, peripherals::PA2>,
    pub clock: Peri<'static, peripherals::PA4>,
    pub reset: Peri<'static, peripherals::PG10>,
    pub supply: Peri<'static, peripherals::PC5>,
    pub seat: Peri<'static, peripherals::PC2>,
}

/// The singletons of the slot, held by the line for as long as it lives.
type Held = (
    Peri<'static, peripherals::USART2>,
    Peri<'static, peripherals::PA2>,
    Peri<'static, peripherals::PA4>,
    Peri<'static, peripherals::PG10>,
    Peri<'static, peripherals::PC5>,
    Peri<'static, peripherals::PC2>,
);

/// USART2 in its smartcard mode: the characters of the line, over the pins of the slot.
pub struct Usart2Chars {
    _held: Held,
}

impl Slot {
    /// The line made: the pins in their modes, the USART in its smartcard mode, its clock
    /// running, the card without supply and held in reset.
    pub fn into_line(self) -> Usart2Chars {
        let Slot {
            usart,
            io,
            clock,
            reset,
            supply,
            seat,
        } = self;
        // the ports alone: no reset of them, other pins of these ports are at work
        RCC.ahb1enr().modify(|w| {
            w.set_gpioaen(true);
            w.set_gpiocen(true);
            w.set_gpiogen(true);
        });
        // PA2: the I/O line, alternate function 7, open drain, pulled up
        GPIOA.afr(0).modify(|w| w.set_afr(2, 7));
        GPIOA
            .pupdr()
            .modify(|w| w.set_pupdr(2, vals::Pupdr::PULL_UP));
        GPIOA.otyper().modify(|w| w.set_ot(2, vals::Ot::OPEN_DRAIN));
        GPIOA
            .ospeedr()
            .modify(|w| w.set_ospeedr(2, vals::Ospeedr::HIGH_SPEED));
        GPIOA
            .moder()
            .modify(|w| w.set_moder(2, vals::Moder::ALTERNATE));
        // PA4: the clock of the card, alternate function 7, push pull
        GPIOA.afr(0).modify(|w| w.set_afr(4, 7));
        GPIOA
            .pupdr()
            .modify(|w| w.set_pupdr(4, vals::Pupdr::PULL_UP));
        GPIOA.otyper().modify(|w| w.set_ot(4, vals::Ot::PUSH_PULL));
        GPIOA
            .ospeedr()
            .modify(|w| w.set_ospeedr(4, vals::Ospeedr::VERY_HIGH_SPEED));
        GPIOA
            .moder()
            .modify(|w| w.set_moder(4, vals::Moder::ALTERNATE));
        // PG10: the reset of the card, asserted (low) until the card is activated
        GPIOG.bsrr().write(|w| w.set_br(10, true));
        GPIOG.otyper().modify(|w| w.set_ot(10, vals::Ot::PUSH_PULL));
        GPIOG
            .ospeedr()
            .modify(|w| w.set_ospeedr(10, vals::Ospeedr::LOW_SPEED));
        GPIOG
            .pupdr()
            .modify(|w| w.set_pupdr(10, vals::Pupdr::FLOATING));
        GPIOG
            .moder()
            .modify(|w| w.set_moder(10, vals::Moder::OUTPUT));
        // PC5: `CMDVCC`, high: no supply. PC2: `OFF`, read.
        GPIOC.bsrr().write(|w| w.set_bs(5, true));
        GPIOC.otyper().modify(|w| w.set_ot(5, vals::Ot::PUSH_PULL));
        GPIOC
            .ospeedr()
            .modify(|w| w.set_ospeedr(5, vals::Ospeedr::LOW_SPEED));
        GPIOC
            .pupdr()
            .modify(|w| w.set_pupdr(5, vals::Pupdr::FLOATING));
        GPIOC
            .moder()
            .modify(|w| w.set_moder(5, vals::Moder::OUTPUT));
        GPIOC
            .pupdr()
            .modify(|w| w.set_pupdr(2, vals::Pupdr::FLOATING));
        GPIOC.moder().modify(|w| w.set_moder(2, vals::Moder::INPUT));

        // the USART: reset, its clock on (the kernel clock is APB1, as the reset leaves it)
        embassy_stm32::rcc::enable_and_reset::<peripherals::USART2>();
        // 9 bits: 8 of data and the even parity; sends and receives
        USART2.cr1().write(|w| {
            w.set_m0(usart::vals::M0::BIT9);
            w.set_pce(true);
            w.set_ps(usart::vals::Ps::EVEN);
            w.set_over8(usart::vals::Over8::OVERSAMPLING16);
            w.set_te(true);
            w.set_re(true);
        });
        // the clock of the card on the `CK` pin, low when idle, the last bit of a
        // character clocked too; the ATR in 1.5 stop bits
        USART2.cr2().write(|w| {
            w.set_stop(usart::vals::Stop::STOP1P5);
            w.set_clken(true);
            w.set_cpol(usart::vals::Cpol::LOW);
            w.set_cpha(usart::vals::Cpha::FIRST);
            w.set_lbcl(true);
            w.set_linen(false);
        });
        // no NACK: a character heard wrong is left to the checksum. The smartcard mode
        // itself comes after the enable
        USART2.cr3().write(|w| {
            w.set_scen(false);
            w.set_nack(false);
            w.set_rtse(false);
            w.set_ctse(false);
            w.set_onebit(false);
        });
        USART2.brr().write(|w| w.set_brr(DIVIDER));
        USART2.gtpr().write(|w| {
            w.set_psc(PRESCALER);
            w.set_gt(ATR_GUARD);
        });
        USART2.cr1().modify(|w| w.set_ue(true));
        // the smartcard mode with the USART enabled: set before the enable, the receiver
        // never hears the pin of its own line, neither the ATR of the card nor the
        // characters the line sends itself. The HAL of the legacy enables the USART first
        // and sets `SCEN` afterwards (`HAL_SMARTCARD_Init`); the bench unit hears again
        // as soon as it does the same
        USART2.cr3().modify(|w| w.set_scen(true));

        Usart2Chars {
            _held: (usart, io, clock, reset, supply, seat),
        }
    }
}

/// Waits as long as `ready` says not, for at most `millis`: `Ok` when it came to pass.
fn within(millis: u64, ready: impl Fn() -> bool) -> Result<(), TransportError> {
    let began = Instant::now();
    while !ready() {
        if began.elapsed().as_millis() >= millis {
            return Err(TransportError::CommunicationFailed);
        }
    }
    Ok(())
}

impl Characters for Usart2Chars {
    fn activate(&mut self) -> Result<(), TransportError> {
        // the line as an ATR takes it, whatever the last session left it in (the blocks
        // of T=1 in one stop bit and the guard time the card asked for): 1.5 stop bits
        // and the long guard time. The USART is taken off for the two registers that
        // take a new value, as in [`Self::block_mode`]
        USART2.cr1().modify(|w| w.set_ue(false));
        USART2
            .cr2()
            .modify(|w| w.set_stop(usart::vals::Stop::STOP1P5));
        USART2.gtpr().modify(|w| w.set_gt(ATR_GUARD));
        USART2.cr1().modify(|w| w.set_ue(true));
        // the reset is asserted before the supply comes
        GPIOG.bsrr().write(|w| w.set_br(10, true));
        // the supply, and the reset released `tACT` later
        GPIOC.bsrr().write(|w| w.set_br(5, true));
        block_for(Duration::from_millis(ACTIVATE_MS));
        GPIOG.bsrr().write(|w| w.set_bs(10, true));
        Ok(())
    }

    fn deactivate(&mut self) {
        // the reset first, then the supply goes (ST8034HN, deactivation), and the time it
        // takes to be gone: the card is from cold when it comes again
        GPIOG.bsrr().write(|w| w.set_br(10, true));
        GPIOC.bsrr().write(|w| w.set_bs(5, true));
        block_for(Duration::from_millis(DEACTIVATE_MS));
    }

    fn block_mode(&mut self, guard: u8) -> Result<(), TransportError> {
        // no character is on the line: the USART is taken off for the two registers that
        // take a new value, as the legacy does it before its PPS request
        USART2.cr1().modify(|w| w.set_ue(false));
        USART2
            .cr2()
            .modify(|w| w.set_stop(usart::vals::Stop::STOP1));
        USART2.gtpr().modify(|w| w.set_gt(guard));
        USART2.cr1().modify(|w| w.set_ue(true));
        Ok(())
    }

    fn send(&mut self, byte: u8) -> Result<(), TransportError> {
        // half duplex: the receiver is off while the character goes out, so the line does
        // not hear itself
        USART2.cr1().modify(|w| w.set_re(false));
        let sent = (|| {
            within(CHARACTER_MS, || USART2.sr().read().txe())?;
            USART2.dr().write(|w| w.set_dr(byte as u16));
            within(CHARACTER_MS, || USART2.sr().read().tc())
        })();
        USART2.cr1().modify(|w| w.set_re(true));
        sent
    }

    fn receive(&mut self, deadline_ms: u64) -> Result<Option<u8>, TransportError> {
        loop {
            let status = USART2.sr().read();
            if status.rxne() {
                // the character as it came, wrong when the line says so (a parity that
                // failed): the checksum of the block is what refuses it, and the block
                // is asked for again. Reading the data clears the errors of the line.
                return Ok(Some(USART2.dr().read().dr() as u8));
            }
            if status.pe() || status.fe() || status.ne() || status.ore() {
                // an error without a character (an overrun): cleared by the data register
                let _ = USART2.dr().read();
            }
            if Instant::now().as_millis() >= deadline_ms {
                return Ok(None);
            }
        }
    }

    fn now_ms(&mut self) -> u64 {
        Instant::now().as_millis()
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(GPIOC.idr().read().idr(2) == vals::Idr::HIGH)
    }
}

/// The slot as the reader of a host (the feature `card-relay`): the card behind the same
/// T=1, spoken to as a reader speaks to it. A command the card cannot be asked, for a line
/// that failed or a card that lost its supply, is `Err`: the next one takes the card from
/// cold again, whatever the applet on it kept.
#[cfg(feature = "card-relay")]
pub struct Reader {
    card: specte_satochip::iso7816::T1<Usart2Chars>,
}

#[cfg(feature = "card-relay")]
impl Reader {
    pub fn new(slot: Slot) -> Self {
        Self {
            card: specte_satochip::iso7816::T1::new(slot.into_line(), CARD_CLOCK_HZ),
        }
    }

    /// What a host asks of the card ([`specte_device::session::CardAsk`]): the bytes it
    /// answers, or why it could not.
    pub fn ask(&mut self, ask: CardAsk) -> Result<alloc::vec::Vec<u8>, alloc::string::String> {
        use specte_smartcard::CardTransport as _;
        let said = match ask {
            CardAsk::Transmit(apdu) => self.card.transmit(&apdu).map(|response| {
                response
                    .data
                    .into_iter()
                    .chain(response.sw.to_be_bytes())
                    .collect()
            }),
            CardAsk::Reset => self.card.reset(),
            CardAsk::Present => self
                .card
                .present()
                .map(|present| alloc::vec![u8::from(present)]),
        };
        said.map_err(|error| alloc::format!("{error}"))
    }
}

/// The wallet on the key of the card in the slot: the line, T=1 over it, the applet, and
/// the real wallet behind the model with the key of the card where it keeps a key. The
/// device asks for the PIN of the card at boot. With it, what the slot said when it was
/// asked: the line of the boot report.
#[cfg(not(feature = "card-relay"))]
pub fn wallet(
    network: specte_crypto::Network,
    entropy: impl specte_crypto::Entropy + Clone + specte_model::RandomBytes + 'static,
    slot: Slot,
) -> (specte_crypto::RealCrypto, alloc::string::String) {
    let card = specte_satochip::iso7816::T1::new(slot.into_line(), CARD_CLOCK_HZ);
    let mut key = SatochipKey::new(card, entropy.clone());
    let said = slot_said(specte_crypto::RemoteKey::pin_tries(&mut key));
    (
        specte_crypto::RealCrypto::with_card(network, Some(Box::new(entropy)), Box::new(key)),
        said,
    )
}

/// The line of the boot report: the card as the applet tells of it, or why it cannot.
#[cfg(not(feature = "card-relay"))]
fn slot_said(tries: Result<Option<(u8, u8)>, alloc::string::String>) -> alloc::string::String {
    match tries {
        Ok(Some((left, most))) => {
            alloc::format!("smartcard: in the slot, {left} of {most} PIN tries left")
        }
        Ok(None) => alloc::format!("smartcard: in the slot, without a seed"),
        Err(said) => alloc::format!(
            "smartcard: {}",
            said.strip_prefix("error: ").unwrap_or(&said)
        ),
    }
}
