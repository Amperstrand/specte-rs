//! specte-board: specte-rs on the STM32F469I-DISCO board.
//!
//! The whole device side on one board. The compiled spec and its model (`specte-model`), the
//! session behind the console and the panel (`specte-device`) and the renderer
//! (`specte-render`) come together here with the hardware they run on: the panel, the touch
//! controller, the scanner of the camera host (USART6: PG14 sends, PG9 receives, 115200
//! 8N1; `gm65`) and the ST-LINK virtual COM port (USART3: PB10 sends, PB11 receives,
//! 115200 8N1). With the feature `satochip`, the slot of the smartcard too (USART2 in its
//! smartcard mode; `scard`): the key of the device is the one on the card. With
//! `card-relay` on top of it, the console takes a host to that card as a reader does, and
//! the key is the chip's own; with `bench-console`, a line each half second keeps the one
//! reader of a bench turning.
//!
//! Over the console: at boot what the board found out about itself, then the line protocol
//! the harness speaks with the simulator, on the carrier of the legacy board's trace console
//! (`specte_device::session`), starting with the first screen. And one
//! `{"event":"pointer",..}` line per touch, and one `{"event":"scanner",..}` line per frame
//! the scanner read while a scan was open. `!fb` sends what the display controller scans
//! out, read from its registers (`specte_device::frame`).
//!
//! The device side that touches no hardware is tested on the host; this crate only wires.
//! SDRAM holds the panel first (the LTDC scans it from address zero of SDRAM) and the heap
//! behind it.

#![no_std]
#![no_main]

extern crate alloc;

mod entropy;
mod gm65;
mod image;
#[cfg(feature = "satochip")]
mod scard;
mod slot;

use alloc::boxed::Box;
use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use core::fmt::Write as _;
use core::sync::atomic::{AtomicBool, Ordering};

use cortex_m::interrupt::free as in_critical_section;
use embassy_executor::Spawner;
use embassy_futures::select::{select3, Either3};
use embassy_stm32::crc::Crc;
use embassy_stm32::gpio::{Level, Output, Speed};
use embassy_stm32::i2c;
use embassy_stm32::usart::{self, BufferedUart};
use embassy_stm32::{bind_interrupts, peripherals};
use embassy_stm32f469i_disco::{
    config_180, sdram_init, BoardHint, DisplayCtrl, EdgeFilter, TouchCtrl, FB_HEIGHT, FB_WIDTH,
};
use embassy_time::{Duration, Instant, Ticker};
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::{DrawTarget, Size};
use embedded_io_async::{Read as _, Write as _};
use linked_list_allocator::LockedHeap;
use serde_json::{json, Value as J};
use specte_device::frame::{Frame, Geometry};
use specte_device::lines::{LineBuf, LineReader, EOL};
use specte_device::pointer::{Phase, Pointer, Sample, Slide};
use specte_device::timed::Stats;
#[cfg(feature = "wallet")]
use specte_device::timed::TimedCrypto;
use specte_device::{Board, Flow, Scanner, ScannerTold, Session};
use specte_model::{Clock, Model, Spec, Var};
use specte_render::{bar, draw as draw_screen, present, present_part, Canvas};
use static_cell::StaticCell;
use stm32_metapac::USART3 as CONSOLE_REGS;

/// The network the device says it is on, as the legacy trace console boots.
const NETWORK: &str = "regtest";

/// The panel is 480 by 800 pixels, four bytes each.
const FB_BYTES: usize = FB_WIDTH as usize * FB_HEIGHT as usize * 4;
/// The heap is proved with this many bytes before anything depends on it.
const HEAP_PROBE_BYTES: usize = 4 * 1024 * 1024;
/// The pixel format the display controller is set to: `LTDC_PFCR.PF`, its lowest three bits
/// (RM0386). 0 is ARGB8888, a byte each of B, G, R and A.
const PF_ARGB8888: u32 = 0;

/// A finger must travel this many pixels before it counts as a move.
const MOVE_THRESHOLD_PX: i32 = 8;
const TOUCH_POLL: Duration = Duration::from_millis(20);
/// The console of a bench is kept turning with a line of this many bytes, its end of line
/// counted, every [`KEEPER_TICKS`] (the feature `bench-console`): the one reader of that
/// bench takes the port in reads of 1024 bytes, which end after ten seconds without them.
#[cfg(feature = "bench-console")]
const KEEPER_BYTES: usize = 1024;
#[cfg(feature = "bench-console")]
const KEEPER_TICKS: u32 = 25;
/// Where the SDRAM is on this board.
const SDRAM_BASE: usize = 0xC000_0000;
const HEARTBEAT_TICKS: u32 = 25;

bind_interrupts!(struct Irqs {
    USART3 => usart::BufferedInterruptHandler<peripherals::USART3>;
    USART6 => usart::BufferedInterruptHandler<peripherals::USART6>;
});

#[global_allocator]
static ALLOCATOR: LockedHeap = LockedHeap::empty();

/// Set once the console UART is configured, so a panic does not wait on a silent peripheral.
static CONSOLE_UP: AtomicBool = AtomicBool::new(false);

/// Write bytes by polling the UART's registers: no driver and no interrupt, so it is the
/// one way to speak once something has panicked. Never waits forever.
fn put_raw(bytes: &[u8]) {
    for &byte in bytes.iter().chain(EOL) {
        for _ in 0..4_000_000 {
            if CONSOLE_REGS.sr().read().txe() {
                break;
            }
        }
        CONSOLE_REGS.dr().write(|w| w.set_dr(byte as u16));
    }
    for _ in 0..4_000_000 {
        if CONSOLE_REGS.sr().read().tc() {
            break;
        }
    }
}

#[panic_handler]
fn panic(info: &core::panic::PanicInfo<'_>) -> ! {
    if CONSOLE_UP.load(Ordering::Relaxed) {
        let mut line = LineBuf::<192>::new();
        let _ = write!(line, "[specte-board] panic: {info}");
        // The console's own interrupt handler must not touch the UART while this does.
        in_critical_section(|_| put_raw(line.as_bytes()));
    }
    loop {
        cortex_m::asm::wfi()
    }
}

/// A line goes to the console in pieces of this many bytes. The console's driver takes a
/// buffer only as long as its ring buffer (`TX_BUF`), refuses a longer one, and does not wake
/// a writer that waits for room; a piece that fits an empty ring is started at once.
const CONSOLE_PIECE: usize = 256;

/// The console on the ST-LINK virtual COM port, in its two halves: the loop waits for a
/// line to come in and answers it in the same step, which needs the two directions apart.
struct Console {
    rx: usart::BufferedUartRx<'static>,
    tx: usart::BufferedUartTx<'static>,
    /// how many writes the driver refused (nothing of them went out)
    tx_errors: u32,
}

impl Console {
    /// Write one short line built from a format, ended as a terminal expects it.
    async fn line(&mut self, args: core::fmt::Arguments<'_>) {
        let mut buf = LineBuf::<160>::new();
        let _ = buf.write_fmt(args);
        self.text(buf.as_str()).await;
    }

    /// Write one line of any length as it is, ended as a terminal expects it.
    ///
    /// The line goes out in pieces, each waited for before the next is given to the driver:
    /// the driver starts a piece only when its ring is empty, and wakes nobody for room.
    /// A piece that is refused ends the line, and the error is counted for `!status`.
    async fn text(&mut self, text: &str) {
        for piece in text.as_bytes().chunks(CONSOLE_PIECE) {
            if !self.piece(piece).await {
                return;
            }
        }
        self.piece(EOL).await;
    }

    /// Give the driver one piece that fits, and wait until it is on the wire.
    async fn piece(&mut self, bytes: &[u8]) -> bool {
        let sent = self.tx.write_all(bytes).await;
        let drained = if sent.is_ok() {
            self.tx.flush().await
        } else {
            sent
        };
        if drained.is_err() {
            self.tx_errors += 1;
            return false;
        }
        true
    }

    /// Write lines of any length as they are, each ended as a terminal expects it.
    async fn lines(&mut self, lines: &[String]) {
        for line in lines {
            self.text(line).await;
        }
    }

    /// Wait until everything written is on the wire.
    async fn flush(&mut self) {
        let _ = self.tx.flush().await;
    }
}

/// The model's clock: the time since boot. Times animated QR frames, and serves as the fallback
/// seed of a shuffled keypad when the generator of the chip refuses.
struct Upclock;

impl Clock for Upclock {
    fn now_ns(&mut self) -> u64 {
        Instant::now().as_micros() * 1000
    }
}

/// What the board knows about itself, for the spike's `!status` and `!identity` lines.
struct Facts {
    started: Instant,
    heap_bytes: usize,
    /// the commit of the legacy firmware the compiled spec was taken from
    spec: String,
    draws: u32,
    last_draw_ms: u64,
    /// the last hand-over of a frame to the panel, apart from the drawing of it
    present_ms: u64,
    worst_draw_ms: u64,
    /// how many times the console lost what came in (more arrived than its buffer holds)
    rx_errors: u32,
    /// how many pieces of output the console's driver refused
    tx_errors: u32,
    /// the first address behind the SDRAM
    sdram_end: usize,
    /// how long the wallet took, call by call; `None` where the answers are recorded
    wallet: Option<&'static Stats>,
    /// what feeds the chip's entropy (the wallet and the shuffled keypad): `stm32-rng`, or the
    /// refusal of the generator
    entropy: &'static str,
    /// what the chip's CRC unit said of the image it is part of
    image: specte_device::identity::ImageSaid,
    /// what the boot found out about the SD card slot
    card: specte_device::slot::CardSaid,
    /// what the scanner said of itself and what it read, as the loop last heard it
    scanner: ScannerTold,
    /// the slot as the reader of a host (`card-relay`)
    #[cfg(feature = "card-relay")]
    reader: scard::Reader,
}

impl Board for Facts {
    fn status(&mut self) -> J {
        json!({
            "heap_bytes": self.heap_bytes,
            "heap_free": ALLOCATOR.lock().free(),
            "uptime_ms": Instant::now().duration_since(self.started).as_millis(),
            "draws": self.draws,
            "last_draw_ms": self.last_draw_ms,
            "last_present_ms": self.present_ms,
            "worst_draw_ms": self.worst_draw_ms,
            "crypto": Stats::status_field(self.wallet),
            "rx_errors": self.rx_errors,
            "tx_errors": self.tx_errors,
            "sd": self.card.status_sd(slot::detect_present()),
            "scanner": self.scanner.status_json(),
        })
    }

    fn identity(&mut self) -> J {
        let mut event = json!({
            "board": "STM32F469I-DISCO",
            "chip": embassy_stm32::uid::uid_hex(),
            "version": env!("CARGO_PKG_VERSION"),
            "spec": self.spec,
            "wallet": cfg!(feature = "wallet"),
            "crypto": if cfg!(feature = "wallet") { "specte-wallet" } else { "recorded" },
            "renderer": "embedded-graphics",
            "entropy": self.entropy,
            "profile": if cfg!(debug_assertions) { "debug" } else { "release" },
            "sd": self.card.is_ready(),
            "scanner": self.scanner.is_reading(),
        });
        // the slot of the smartcard, where the build has it: the key is the card's, or a
        // reader of a host takes it (`card-relay`)
        #[cfg(all(feature = "satochip", not(feature = "card-relay")))]
        if let J::Object(event) = &mut event {
            event.insert("smartcard".to_string(), J::String("satochip".to_string()));
        }
        #[cfg(feature = "card-relay")]
        if let J::Object(event) = &mut event {
            event.insert("smartcard".to_string(), J::String("reader".to_string()));
        }
        // the image says of itself what it can: its length, its CRC, whether the unit agreed
        if let (J::Object(event), J::Object(image)) = (&mut event, self.image.json()) {
            event.extend(image);
        }
        if let (J::Object(event), J::Object(card)) = (&mut event, self.card.identity_json()) {
            event.extend(card);
        }
        event
    }

    /// What the display controller scans out: its first layer, as its registers say.
    fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
        let controller = stm32_metapac::LTDC;
        let layer = controller.layer(0);
        if !controller.gcr().read().ltdcen() {
            return Err("the display controller is off".into());
        }
        if !layer.cr().read().len() {
            return Err("layer 1 is off".into());
        }
        let geometry = Geometry {
            base: layer.cfbar().read().cfbadd(),
            // the line length is in bytes; a pixel is four
            width: u32::from(layer.cfblr().read().cfbll() / 4),
            lines: u32::from(layer.cfblnr().read().cfblnbr()),
            pitch: u32::from(layer.cfblr().read().cfbp()),
            pixel_format: layer.pfcr().read().0 & 0b111,
            background: controller.bccr().read().0,
        };
        if geometry.pixel_format != PF_ARGB8888 {
            return Err(format!(
                "pixel format {}: only ARGB8888 can be read",
                geometry.pixel_format
            ));
        }
        // whether the range lies inside the SDRAM is decided by `specte_device::frame::read`,
        // which a test of the host drives, and which asks for the slice only once the range
        // was shown to lie inside
        specte_device::frame::read(&geometry, SDRAM_BASE..self.sdram_end, &|base, bytes| {
            // SAFETY: the whole range was just shown to lie inside the SDRAM, which was
            // brought up and tested before anything was drawn, and the controller reads it
            // constantly.
            unsafe { core::slice::from_raw_parts(base as *const u8, bytes) }
        })
    }

    fn now_ms(&mut self) -> u64 {
        Instant::now().duration_since(self.started).as_millis()
    }

    /// The card of the slot, as the reader of a host asks it (`card-relay`).
    #[cfg(feature = "card-relay")]
    fn card(&mut self, ask: specte_device::session::CardAsk) -> Result<Vec<u8>, String> {
        self.reader.ask(ask)
    }
}

/// Draw the session's screen into the canvas and hand the canvas to the panel: how long
/// each of the two took, in milliseconds.
fn show<D>(session: &Session, pixels: &mut [Rgb888], panel: &mut D, facts: &mut Facts) -> (u64, u64)
where
    D: DrawTarget<Color = Rgb888>,
{
    let size = Size::new(FB_WIDTH as u32, FB_HEIGHT as u32);
    let Some(mut canvas) = Canvas::new(pixels, size) else {
        return (0, 0);
    };
    let began = Instant::now();
    draw_screen(&mut canvas, session.screen());
    let drawn = Instant::now();
    let _ = present(&canvas, panel);
    let done = Instant::now();
    let (draw_ms, present_ms) = (
        drawn.duration_since(began).as_millis(),
        done.duration_since(drawn).as_millis(),
    );
    facts.draws += 1;
    facts.last_draw_ms = draw_ms + present_ms;
    facts.present_ms = present_ms;
    facts.worst_draw_ms = facts.worst_draw_ms.max(facts.last_draw_ms);
    (draw_ms, present_ms)
}

/// The bar of a hold on a button moved on ([`Session::take_bar`]): the bar alone is drawn
/// again and handed to the panel. Not the whole screen, as [`show`] draws it: that takes
/// about 200 ms on this board, and would keep the loop from the touch controller that long,
/// while the hold is judged on every reading.
fn show_bar<D>(session: &Session, pixels: &mut [Rgb888], panel: &mut D, button: usize)
where
    D: DrawTarget<Color = Rgb888>,
{
    let size = Size::new(FB_WIDTH as u32, FB_HEIGHT as u32);
    let Some(mut canvas) = Canvas::new(pixels, size) else {
        return;
    };
    let Some(part) = bar(&mut canvas, session.screen(), button) else {
        return;
    };
    let _ = present_part(&canvas, part, panel);
}

/// Fill the heap with a pattern and read it back: SDRAM that is not wired right fails here.
fn heap_probe(bytes: usize) -> bool {
    let mut probe = alloc::vec![0u8; bytes];
    for (i, byte) in probe.iter_mut().enumerate() {
        *byte = (i % 251) as u8;
    }
    probe
        .iter()
        .enumerate()
        .all(|(i, byte)| *byte == (i % 251) as u8)
}

fn phase_name(phase: Phase) -> &'static str {
    match phase {
        Phase::Down => "down",
        Phase::Move => "move",
        Phase::Up => "up",
    }
}

#[embassy_executor::main]
async fn main(spawner: Spawner) {
    let p = embassy_stm32::init(config_180());

    // The console comes first: every step after it can report.
    static TX_BUF: StaticCell<[u8; 512]> = StaticCell::new();
    static RX_BUF: StaticCell<[u8; 1024]> = StaticCell::new();
    let mut config = usart::Config::default();
    config.baudrate = 115_200;
    let uart = BufferedUart::new(
        p.USART3,
        p.PB11,
        p.PB10,
        TX_BUF.init([0; 512]),
        RX_BUF.init([0; 1024]),
        Irqs,
        config,
    )
    .expect("console UART");
    CONSOLE_UP.store(true, Ordering::Relaxed);
    let (tx, rx) = uart.split();
    let mut console = Console {
        rx,
        tx,
        tx_errors: 0,
    };
    console
        .line(format_args!("specte-board: booting, sysclk 180 MHz"))
        .await;

    // The scanner of the camera host comes up apart from the boot (`gm65`): its ladder takes
    // seconds, six where nothing is where the scanner would be, and this board without the
    // rig boots as it did. The loop below hears what the scanner is once it has said.
    static SCANNER_TX_BUF: StaticCell<[u8; 64]> = StaticCell::new();
    static SCANNER_RX_BUF: StaticCell<[u8; 512]> = StaticCell::new();
    let mut scanner_config = usart::Config::default();
    scanner_config.baudrate = 115_200;
    let scanner_uart = BufferedUart::new(
        p.USART6,
        p.PG9,
        p.PG14,
        SCANNER_TX_BUF.init([0; 64]),
        SCANNER_RX_BUF.init([0; 512]),
        Irqs,
        scanner_config,
    )
    .expect("scanner UART");
    spawner.spawn(gm65::task(scanner_uart).expect("one task of the scanner"));
    console
        .line(format_args!(
            "scanner: USART6 at 115200, waiting for the module to answer"
        ))
        .await;

    // The green LED (PG6, on when low) stays off until the board has proved itself.
    let mut green = Output::new(p.PG6, Level::High, Speed::Low);

    let mut sdram = sdram_init!(p);
    let sdram_base = sdram.base_address();
    let sdram_ok = sdram.test_quick();
    let sdram_bytes = sdram.into_bytes();
    let (fb_bytes, heap_bytes) = sdram_bytes.split_at_mut(FB_BYTES);
    let heap_addr = heap_bytes.as_mut_ptr() as usize;
    // SAFETY: the heap gets the SDRAM behind the panel and nothing else holds that range:
    // `heap_bytes` is not used again.
    unsafe {
        ALLOCATOR
            .lock()
            .init(heap_bytes.as_mut_ptr(), heap_bytes.len())
    };
    let heap_ok = heap_probe(HEAP_PROBE_BYTES);
    console
        .line(format_args!(
            "sdram: {} at {sdram_base:#010x}, quick test {}; heap {} bytes at {heap_addr:#010x}, probe {}",
            FB_BYTES + heap_bytes.len(),
            if sdram_ok { "PASS" } else { "FAIL" },
            heap_bytes.len(),
            if heap_ok { "PASS" } else { "FAIL" },
        ))
        .await;

    console
        .line(format_args!(
            "display: NT35510 480x800 ARGB8888, {} bytes of framebuffer",
            FB_BYTES
        ))
        .await;
    let mut display = DisplayCtrl::try_new(
        fb_bytes,
        p.LTDC,
        p.DSIHOST,
        p.PJ2,
        p.PH7,
        BoardHint::ForceNt35510,
    )
    .expect("display init");
    let mut fb = display.fb();

    let i2c = i2c::I2c::new_blocking(p.I2C1, p.PB8, p.PB9, i2c::Config::default());
    let mut touch = TouchCtrl::new(i2c).with_filter(EdgeFilter::default_ft6x06());
    let mut touch_line = LineBuf::<64>::new();
    match (touch.read_vendor_id(), touch.read_chip_model()) {
        (Ok(vendor), Ok(model)) => {
            let _ = write!(
                touch_line,
                "FT6X06 vendor {vendor:#04x}, model {model:#04x}"
            );
        }
        (vendor, model) => {
            let _ = write!(touch_line, "no answer ({vendor:?}, {model:?})");
        }
    }
    console
        .line(format_args!("touch: {}", touch_line.as_str()))
        .await;

    // The device as the harness sees it: the compiled spec parsed into the heap, the model
    // built on it (it boots itself: no PIN is set, so the first screen asks for one), and the
    // session around both.
    let began = Instant::now();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(NETWORK.into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let spec = Spec::load();
    let legacy = spec.legacy_commit.clone();
    // The wallet, where the build has it: the real one behind the model's `Crypto` seam, a
    // key made from the entropy of the chip or from words, and every call of it timed for
    // `!status` (the figures live apart from the wallet the model holds). With the feature
    // `satochip` the key is the one on the card in the slot instead, and the wallet starts
    // locked on the PIN of the card (`scard`). The same hardware generator is shared with
    // the model's `RandomBytes` seam to shuffle PIN keypads.
    #[cfg(feature = "wallet")]
    static WALLET_STATS: StaticCell<Stats> = StaticCell::new();
    #[cfg(feature = "wallet")]
    let wallet_stats = WALLET_STATS.init(Stats::default());
    static CHIP_ENTROPY: entropy::SharedCell = StaticCell::new();
    let entropy = entropy::ChipEntropy::new();
    let entropy_said = entropy
        .state()
        .err()
        .map(specte_device::entropy::Refusal::say)
        .unwrap_or("stm32-rng");
    let shared_entropy = entropy::SharedChipEntropy::share(&CHIP_ENTROPY, entropy);
    let mut board_slot = slot::start(slot::Pins {
        sdio: p.SDIO,
        dma: p.DMA2_CH3,
        clk: p.PC12,
        cmd: p.PD2,
        d0: p.PC8,
        d1: p.PC9,
        d2: p.PC10,
        d3: p.PC11,
        detect: p.PG2,
    });
    let card_said = board_slot.probe();
    console.text(card_said.boot_line().as_str()).await;
    let storage: Box<dyn specte_model::Storage> = if card_said.is_ready() {
        Box::new(specte_card::Fat::new(board_slot))
    } else {
        Box::new(specte_model::AbsentCard::new())
    };
    #[cfg(not(feature = "wallet"))]
    let recorded: Box<dyn specte_model::Crypto> = Box::new(specte_model::VectorCrypto::new(&spec));
    #[cfg(all(feature = "wallet", not(feature = "satochip")))]
    let wallet = specte_crypto::RealCrypto::with_entropy(
        specte_crypto::Network::from_name(NETWORK).expect("a network the device knows"),
        Box::new(shared_entropy),
    );
    // the card in the slot takes the pins of its line for as long as the board runs
    #[cfg(all(feature = "wallet", feature = "satochip", not(feature = "card-relay")))]
    let (wallet, slot_said) = scard::wallet(
        specte_crypto::Network::from_name(NETWORK).expect("a network the device knows"),
        shared_entropy,
        scard::Slot {
            usart: p.USART2,
            io: p.PA2,
            clock: p.PA4,
            reset: p.PG10,
            supply: p.PC5,
            seat: p.PC2,
        },
    );
    #[cfg(all(feature = "wallet", feature = "satochip", not(feature = "card-relay")))]
    console.text(&slot_said).await;
    // the slot is the reader of a host (`card-relay`): the key is the chip's own, as it is
    // without a card, and the pins of the line are the reader's for as long as the board runs
    #[cfg(feature = "card-relay")]
    let wallet = specte_crypto::RealCrypto::with_entropy(
        specte_crypto::Network::from_name(NETWORK).expect("a network the device knows"),
        Box::new(shared_entropy),
    );
    #[cfg(feature = "card-relay")]
    let reader = scard::Reader::new(scard::Slot {
        usart: p.USART2,
        io: p.PA2,
        clock: p.PA4,
        reset: p.PG10,
        supply: p.PC5,
        seat: p.PC2,
    });
    #[cfg(feature = "wallet")]
    let model = Model::with_random_bytes(
        spec,
        "boot",
        vars,
        Box::new(Upclock),
        Box::new(TimedCrypto::new(
            Box::new(wallet),
            Box::new(|| Instant::now().as_micros()),
            wallet_stats,
        )),
        storage,
        Box::new(shared_entropy),
    );
    #[cfg(not(feature = "wallet"))]
    let model = Model::with_random_bytes(
        spec,
        "boot",
        vars,
        Box::new(Upclock),
        recorded,
        storage,
        Box::new(shared_entropy),
    );
    let mut session = Session::new(model);
    let model_ms = began.elapsed().as_millis();
    let used = ALLOCATOR.lock().used();
    console
        .line(format_args!(
            "model: spec {} parsed, {} ms, {} bytes of heap in use; state {}",
            legacy,
            model_ms,
            used,
            session.model().state
        ))
        .await;

    // What the chip says of the image it runs, for `!identity`: a host that computes the same
    // CRC over an image file knows that the board runs that file, and need not flash it.
    let image = image::digest(&mut Crc::new(p.CRC));
    // built whole in the device crate, and sent as it is: `Console::line` keeps 160
    // bytes, and the line of a unit that disagrees is longer
    console.text(image.boot_line().as_str()).await;

    // The renderer draws into pixels of its own; the whole frame goes to the panel in one go.
    let mut pixels = vec![Rgb888::BLACK; FB_WIDTH as usize * FB_HEIGHT as usize];
    // what the scanner said and what became of every frame it read
    // (`specte_device::scanner`, tested on the host)
    let mut scanner = Scanner::new();
    let mut facts = Facts {
        started: Instant::now(),
        heap_bytes: heap_bytes.len(),
        spec: legacy,
        draws: 0,
        last_draw_ms: 0,
        present_ms: 0,
        worst_draw_ms: 0,
        rx_errors: 0,
        tx_errors: 0,
        sdram_end: sdram_base as usize + FB_BYTES + heap_bytes.len(),
        #[cfg(feature = "wallet")]
        wallet: Some(wallet_stats),
        #[cfg(not(feature = "wallet"))]
        wallet: None,
        entropy: entropy_said,
        image,
        card: card_said,
        scanner: scanner.told(),
        #[cfg(feature = "card-relay")]
        reader,
    };
    let (draw_ms, present_ms) = show(&session, &mut pixels, &mut fb, &mut facts);
    // shown once: the loop does not need to draw it again
    session.take_screen();
    green.set_low();
    console
        .line(format_args!(
            "specte-board: up; the first screen took {} ms to draw, {} ms to present; console up",
            draw_ms, present_ms
        ))
        .await;
    let opening = session.opening();
    console.text(&opening).await;

    // a line of the console holds a request of the host: a PSBT to sign is one, and it is
    // longer than 512 bytes
    let mut reader = LineReader::<4096>::new();
    let mut chunk = [0u8; 64];
    // the lines one step of the loop has to send, reused
    let mut out: Vec<String> = Vec::new();
    let mut pointer = Pointer::new(MOVE_THRESHOLD_PX);
    let mut slide = Slide::new();
    let mut ticker = Ticker::every(TOUCH_POLL);
    let mut ticks = 0u32;
    let mut events = 0u64;
    let mut flow = Flow::Open;
    loop {
        // a line from the harness, the next look at the touch controller, or a frame the
        // scanner read: whichever comes first
        match select3(
            console.rx.read(&mut chunk),
            ticker.next(),
            gm65::news().receive(),
        )
        .await
        {
            Either3::First(Ok(n)) => {
                reader.feed(&chunk[..n], |line| {
                    if flow == Flow::Open {
                        flow = session.command(line, &mut out, &mut facts);
                    }
                });
                console.lines(&out).await;
                out.clear();
            }
            Either3::First(Err(_)) => facts.rx_errors += 1,
            Either3::Third(news) => {
                // what the scanner said of itself is a line of the console, as the lines
                // of the boot are; a frame is handed to the session, which says on the
                // console what became of it
                let mut said = false;
                match news {
                    gm65::News::Said(what) => {
                        scanner.said(what);
                        said = true;
                    }
                    gm65::News::Frame(frame) => {
                        scanner.read(&mut session, &frame, &mut out);
                    }
                    gm65::News::TooLong => scanner.too_long(&mut out),
                    gm65::News::UartError => scanner.uart_error(),
                }
                facts.scanner = scanner.told();
                if said {
                    console.text(facts.scanner.said_line().as_str()).await;
                }
                console.lines(&out).await;
                out.clear();
            }
            Either3::Second(()) => {
                ticks = ticks.wrapping_add(1);
                if ticks.is_multiple_of(HEARTBEAT_TICKS) {
                    green.toggle();
                }
                // the one reader of the console on a bench is kept turning (`bench-console`)
                #[cfg(feature = "bench-console")]
                if ticks.is_multiple_of(KEEPER_TICKS) {
                    let said = format!("keep {:>9}", facts.now_ms());
                    let blanks = KEEPER_BYTES.saturating_sub(said.len() + EOL.len());
                    console
                        .text(&format!("{said}{blank}", blank = " ".repeat(blanks)))
                        .await;
                }
                let reading = touch.get_touch().ok().flatten().map(|t| Sample {
                    x: t.x as i32,
                    y: t.y as i32,
                });
                // a slide of the finger scrolls the page that is up, a tap is the command of
                // the widget it lands on: what the device does with a finger is the device's
                let event = session.touch(&mut pointer, &mut slide, reading, &mut out);
                if let Some(ev) = event {
                    events += 1;
                    console
                        .line(format_args!(
                            "{{\"event\":\"pointer\",\"phase\":\"{}\",\"x\":{},\"y\":{},\"tap\":{},\"n\":{}}}",
                            phase_name(ev.phase),
                            ev.x,
                            ev.y,
                            ev.tap,
                            events,
                        ))
                        .await;
                }
                // what the finger made the device say goes out at once: a hold on Confirm
                // that comes to its count says its lines while the finger is still down,
                // and the pointer tells nothing then
                console.lines(&out).await;
                out.clear();
            }
        }
        facts.tx_errors += console.tx_errors;
        console.tx_errors = 0;
        // the frame of an animated code is a function of the clock: each turn of the loop asks
        // whether the one on the panel is past (`Session::refresh`), and the ticker above wakes
        // the loop every 20 ms, so a frame is never more than that late
        session.refresh();
        // the answer goes out first; then the panel shows what the answer was about: the
        // bar of a hold alone where only it moved, else the whole screen
        if let Some(button) = session.take_bar() {
            show_bar(&session, &mut pixels, &mut fb, button);
        }
        if session.take_screen().is_some() {
            show(&session, &mut pixels, &mut fb, &mut facts);
        }
        if flow != Flow::Open {
            console.flush().await;
            // the session is let go of before the chip starts over: SDRAM keeps its bytes
            // over a reset, and the key of a session left alive would stay in it
            specte_device::session::reset(session, cortex_m::peripheral::SCB::sys_reset);
        }
    }
}
