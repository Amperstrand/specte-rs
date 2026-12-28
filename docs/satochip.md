# The Satochip: the key on a card

`specte-satochip` (`rust/satochip`) speaks to the Satochip applet of a JavaCard, so that
the key of the device is one the device never holds. The seed stays on the card; the device
asks it, inside the secure channel of the applet, for extended public keys (BIP-32) and for
signatures over the 32-byte digests of a transaction, and it asks the card whether the PIN
its user typed is the one of the card. The client speaks protocol v0.14 and protocol v0.16
with one handshake, and gates the commands that differ by the version the card reports.

## Where it runs

| where | how | proved |
|---|---|---|
| the loopback of the host, a real card | `--wallet=real --smartcard=unix:<socket>`, the socket of a relay (`satochip-tool serve`) over a reader of pcscd | 10 journeys of 10 on a Gemalto J3R180 with the applet v0.14-0.2, on a bench reader, on 2026-12-14 (`satochip_journey.py`) |
| the loopback of the host, the simulators | the same, the relay over `--sim` to jcardsim | the same 10 journeys of 10 on v0.14-0.2 and on v0.16-0.1, and the lifecycle of a card to the end (setup, block, unblock, reset, factory reset) |
| the device crate without hardware | `SatochipKey` over `MockCard`: `rust/satochip/tests/device_flow.rs` (11) and `cross.rs` (2), and the tests of the crate over the mock (22) | the flows of the model with a card behind the `Crypto` seam, and the session of the client: its bounds, a card that leaves or is swapped, a channel that is lost, a card the transport took from cold |
| T=1 over a line of characters | `rust/satochip/tests/t1.rs` (12), a peer that speaks T=1 as a card does (the side of the standard, over `MockCard`) | the protocol: the ATR, the PPS, the sizes, the numbers of the blocks over a session, the chaining both ways, the S-blocks both ways, the faults of the line, the card taken from cold, the seats that are empty or deaf |
| the tool | `satochip-tool` (`cargo run -p specte-satochip --features tool -- …`) | the commands of the applet from a host, on the real card and on the simulators |
| the firmware | the feature `satochip` of `specte-board` (`firmware/src/scard.rs`) | **on the board of a bench unit: the ten journeys in one run, 37 checks of 37** (report 6, below) |

## The parts

- `protocol.rs`: the instructions, the status words and the AIDs. `error.rs`: the refusals,
   each one named.
- `channel.rs`: the secure channel (INS 0x81 and 0x82). The shared secret is the x
   coordinate of the ECDH point (never the SHA-256 of the compressed point, which is what
   `SharedSecret::new` of `secp256k1` returns); the keys are `HMAC-SHA1(x, "sc_key")` and
   `HMAC-SHA1(x, "sc_mac")`, the MAC is truncated to 16 bytes, the encryption AES-128-CBC
   with PKCS#7, and the IV is 12 random bytes and a counter that is odd and counted up by
   the card.
- `client.rs`: the commands of the applet a wallet needs. A command inside the channel
    recovers once. On `9C20` to `9C23` (the card has no channel of ours) the applet is
    selected, a new handshake is made, the PIN of the session is given again and the
    command once more; on `9C06` (the card forgot the PIN) the PIN of the session is given
    again and the command once more. At most one handshake and one PIN again for a command
    and for every command it needed, never two: a card that refuses still is refused. The
    PIN again is the one the session was given by a `verify_pin`, never the one a command
    carries (`change_pin`, `reset_seed` and `setup` let the PIN of the session go). A
    SELECT closes the channel and logs the card out, on both protocols. A signature is
    sent once: where the channel is lost between the key and the signature, the key is
    asked for again first (the card forgets it with the channel). The session is lost on
    an error of the transport, on a card that answers with another authentikey and on a
    record that does not verify, and wherever the card forgot the PIN without the client
    being asked for it: `Satochip::session_lost` says so until a `verify_pin` succeeds. On
    protocol v0.14 the card does not name its authentikey in the handshake, so the client
    asks for it (`0xAD`) right after the PIN, and from there on every record is checked
    against it.
- `key.rs`: `SatochipKey`, the card behind `RemoteKey` of `specte-crypto`: the tries of the
    PIN, the PIN, the change of it, the import of a seed, the fingerprint, the extended
    public keys, the signatures. It never asks the card to reset its seed or to go back to
    the factory. The account keys are asked of the card once and kept; the keys below an
    account are derived by the wallet, as the legacy does. Every record the card answers is
    checked against the authentikey of the card (the key it signs with), and the wallet
    can pin that key (`pin_card_authentikey`): from then on a card with another is
    refused at the handshake, before any PIN is sent.
- `iso7816.rs`: T=1, the protocol of the blocks, over a line of characters (`Characters`:
   send one, receive one until a deadline, the clock, the card from cold and back without
   supply, the guard time). `T1::reset` always takes the card from cold: the supply off for
   the line's wait (`tDEACT` is 250 µs at most), then the activation. A reset with the
   supply on is a warm reset, and the card keeps over it what a power cycle makes it forget
   (the applet of v0.14 counts power cycles). `T1` reads the ATR (and refuses a card that
   speaks T=0 only, a card in the specific mode, a card that wants the CRC), does the PPS,
   asks for the size of the blocks the device sends, and exchanges the I, R and S blocks
   with the LRC. The numbers of the blocks are the session's: a reset or a resynchronization
   starts them over, a command does not. An R-block names the error of the block its sender
   awaited (`0`: it took it, `1`: the checksum failed, `2`: anything else), and only the
   first is an acknowledgment; a block that fails the LRC, comes out of turn, or does not
   come is asked for again with that code, ten times, then the exchange starts over
   (S(RESYNCH), three times: the sizes go back to 32, and the size the device takes is
   asked for again). A card that asks to start over is answered, and the command goes again
   from its first block; one that asks for time (S(WTX)) gets it; one that ends the
   exchange (S(ABORT)) is answered, and the session is over: the next command takes the
   card from cold.
- `unix.rs`: a card reached through a socket of the host. The frame is a tag and a body:
   `0x01` transmits, `0x02` resets, `0x03` asks whether a card is there; `0x81` answers,
   `0x80` fails, with the text of the error of the card; the client reads `card is not present`
   back from it, and anything else is `failed to communicate with card`. The relay is the
   tool's `serve`.
- `pcsc.rs`, `sim.rs`: the reader of pcscd and a simulator of jcardsim, for the tool. Over a
   reader of pcscd the card is taken again where pcscd says it left (removed, reset, no card)
   and the command goes once more: a card put back in its reader needs no relay started again.
- `mock.rs`: the applet as a mock, for the tests of every crate above it.

In the model, the card is behind the `Crypto` seam (`rust/model/src/crypto.rs`):
`card_pin_tries`, `verify_pin`, `change_pin`, `card_setup`, `on_card` and
`card_session_lost` are hooks a wallet with a card answers and a wallet without one leaves
to its default, so that a wallet of the device itself behaves as before. `verify_pin`
answers a `PinOutcome`: verified, wrong (with the tries the card has left) or an error with
its line. `RealCrypto::with_card` (`rust/crypto/src/lib.rs`) is the wallet with a card: it
starts locked, refuses every export of a secret with `error: Not available with a
smartcard key`, and forgets the PIN with the card (`LOGOUT`) when the device is locked. A
lost session locks it from that moment: `is_locked` says so, the host is refused
(`error: Device is locked`), and the next tap, on whatever screen, takes the device back
to its PIN screen. An error dismissed while the card wallet is locked ends there too. The
wallets are those of the key that is on the card: at every unlock the fingerprint is read
again, and the wallets are made anew where the key changed.

## What a user sees

- **At boot**, "Enter your PIN code": the PIN of the card. The count of the tries is the
    card's: a wrong PIN costs one, and a right one gives it back (`OwnerPIN`, which both
    applets use). A wrong PIN is an alert with the tries left; a card whose PIN is blocked
    is an error, not the alert of a wipe, titled "Smartcard error: The PIN of the smartcard
    is blocked." and saying under it "No more PIN attempts! Unblock it with your PUK
    code." The seed is safe on the card, and the PUK of the card unblocks it
    (`satochip-tool unblock`). A PIN that is not four to sixteen characters long
    ("Smartcard error: a PIN is 4 to 16 bytes"), or a card that is not in its seat, is an
    error of its own: no try is spent, and OK returns to the PIN.
- **A card without a seed** comes to the menu of the first boot. "Generate new key" makes
  words from the entropy of the chip, shows them once ("Your recovery phrase:"), and writes
  the seed to the card; "Enter recovery phrase" writes the seed of the words of the user.
  The seed goes in over the secure channel and stays there. On a card with a seed no words
  are made (`error: The smartcard has a seed already`): shown, they would pass for the key
  of the device, and they would not be it.
- **"Lock device"** forgets the PIN, on the card too: the next screen asks for it again.
- **"Change PIN code"** in the device settings changes the PIN of the card; the card checks
    the old one itself, and forgets that it verified a PIN (`OwnerPIN.update`), so the new
    PIN is verified on the card at once.
- **The card leaves** while the device is open, or the line fails: the device is locked
    from that moment. The host is refused (`error: Device is locked`), and the next tap,
    on whatever screen, takes the device back to "Enter your PIN code". A request that
    waited for its signature (the card taken while a transaction was on screen) ends
    otherwise: nothing is signed, the host has what the card said (`error: card is not
    present`), and the panel says "Smartcard error: Nothing was signed (card is not
    present). Put the card back and enter its PIN.", its OK going to "Enter your PIN code".
    The card in its seat again, and the PIN opens the device again. Once the wallet has pinned the
    authentikey of the card (below, in Limits: from the first unlock of a start), another
    card in its place is refused at the handshake, before the PIN is sent: "Smartcard
    error: the card is not the one that was provisioned".
- **"Wipe the device"** wipes the device, not the card: the host is closed, the wallets are
   forgotten and the network goes back to `main`; the card keeps its PIN and its seed.
- **Refused, with the line of the legacy's wallet or a line of its own**: the recovery
   phrase, the slip77 key, the BIP-85 derivations, a passphrase (`error: Not available with
   a smartcard key`); a card that was never set up: "The smartcard is not set up. Set it up
   from a host first (satochip-tool setup), then enter its PIN here." The device does not
   choose the PIN of a card, and does not set one up.

## Differences from the legacy

The legacy (Specter-DIY, `fa39eb7`) has no Satochip. Its keystore "Smartcard"
(`keystore/memorycard.py`) is for the MemoryCard applet of its devkit: the secret is kept
on the card under the PIN and moved to the memory of the device when the PIN is entered, so
the device derives and signs, and can show the words. Here the Satochip applet is the key:
there is one boot, and it asks for the PIN of the card; the seed never enters the device.
Both change the PIN of the card from the device, and lock it. What differs: in the port
the recovery screens write the seed itself to a card without one, over the commands of the
Satochip that the applet of the legacy does not have (`SETUP`, `IMPORT_SEED`,
`UNBLOCK_PIN`, `FACTORY_RESET`); a card that is blocked is shown as blocked, where the
legacy wipes the device (its `CriticalErrorWipeImmediately`); and the words are never
shown, where the legacy shows them from the memory of the device. What the legacy has, and
the port does not: the screen of the card's information ("Get card info"). The ledger
keeps the list: `satochip-key-on-a-card`.

## Running it

The tool, on a host with a reader:

```
cargo run -q -p specte-satochip --features tool -- --reader "Gemalto PC Twin Reader (BCF852F0) 00 00" status
cargo run -q -p specte-satochip --features tool -- --reader "…" xpub --path m/84h/1h/0h --testnet --slip132 --pin 1234
```

The commands: `status`, `info`, `setup`, `import-seed`, `unlock`, `xpub`, `sign`,
`change-pin`, `unblock`, `reset-seed`, `factory-reset`, `selftest`, `serve`. Each command
is one session with the card, so a command that needs the PIN takes `--pin`. `status --json`
answers one line of JSON and nothing else — the reader, the ATR as pcscd gave it (`null` for
a card reached otherwise), then what `GET STATUS` said — for a tool that reads the slot. The tool
relays the card to the device with `serve --socket <path>`; a simulator of jcardsim is a
reader with `--sim <host>:<port>`.

**A Satochip with no hardware, at the level of PC/SC**: `rust/board/tools/vsatochip/` brings
the inputs of the card from their sources and runs the applet behind a vpcd slot that a pcscd of
the run serves, with the relay of specte-rs on the reader `SatochipSim` — the path of the card
of the bench, with no bench and no lease: `vsatochip.sh up 0.14-0.2`, then the commands
above on that reader. A card taken out and put back is the same card (`unplug`, `replug` on the
control port of the bridge); `fresh` is another one, factory-fresh. The report:
`docs/research/experiments/2026-12-17-virtual-satochip/README.md`.

**A slot of the JavaCard farm**: `rust/board/tools/jcslot/` is the consumer's side of a slot
that a provider brings up elsewhere (the Oracle JCDK Simulator with real CAP bytes behind a
pcscd of its own): the consumer takes the socket of the lane (`PCSCLITE_CSOCK_NAME`), never the
system pcscd, and drives this tool through it — `check`, `status`, an L1 `journey` (SETUP, the
PIN, the account key, one signature; judged as `satochip_journey.py` judges them), an L2 `transport`
(the card taken out and put back through the relay), and a result file of the records. The
contract, what L1 and L2 prove, and how to run: its `README.md`. In a job VM of the factory
(`Amperstrand/kali-live-headless`) the VM itself lends the slot and the workflow
`.github/workflows/javacard-lane.yml`, dispatched by hand, runs the journey there:
`rust/board/tools/jcslot/JOB-VM.md`.

The device of the loopback, with the card behind the relay:

```
cargo run -q -p specte-satochip --features tool -- --reader "…" serve --socket /tmp/satochip.sock &
cd rust/board && cargo host-run -p specte-device --example loopback -- regtest \
    --wallet=real --smartcard=unix:/tmp/satochip.sock
# or the journey, which starts the loopback itself (built beforehand, `SPECTE_LOOPBACK`)
python3 rust/board/tools/satochip_journey.py --socket /tmp/satochip.sock \
    --wrong-pin --wipe-device --out /tmp/satochip-journey
```

`!identity` says `"smartcard": "satochip"`. The journey is the journey of the device with
the keys it expects from a card that holds the test words: boot, a wrong PIN, the unlock,
the fingerprint and the xpub, a signature judged by Bitcoin Core on a private regtest node,
a signed message, the refusals, the session (the lock and a reset), and with the options
the change of the PIN (`--change-pin`, which restores it) and the wipe (`--wipe-device`).
`--provision` is for a card without a seed: the words are imported through the device.
On a simulator the journey runs whole, with the lifecycle of the card at the end; on a real
card, `reset-seed` and `factory-reset` are never run. It ran whole on the simulators of
v0.14-0.2 and of v0.16-0.1 (37 checks of 37 on each), and on the real card of v0.14-0.2 the
part that leaves the card as it is: the boot, the unlock, the key, the signature, the signed
message, the refusals and the session (25 checks of 25). **On the board** of a bench unit, with
a real card in the slot of its shield, the ten journeys ran in one run on 2026-12-16 (37 checks of
37), and `provision` once before, on the card without a seed (report 6,
`docs/research/experiments/2026-12-07-hardware-hil/rust-board-06-satochip-on-the-board.md`). On a
board one reaches in turns (a bench that keeps it to itself between them) the journeys are run
with `--only boot,unlock,key` and the like, in as many runs as there are turns; a run that leaves
`boot` out unlocks the device where it asks for the PIN. On a board whose console a tool hands on
(`hw_worker.py --no-journey --then`; `{console}` is the URL of that console), `--port <url>` runs
the journeys on the board itself, with neither a loopback nor a socket: the board speaks to its
card, and is reset over its console before the journeys, as the loopback is started anew, so every
run finds a device as it boots; `--booted` is for a board that was reset already, whose boot report
is still to come. `rust/board/tools/test_satochip_journey.py` keeps the two consoles apart.

The tests:

```
cargo test -q -p specte-satochip                                   # the crate
cargo test -q -p specte-satochip --test t1                         # T=1 over a line
cargo test -q -p specte-satochip --test device_flow                # the model with a card
cargo check -q -p specte-satochip --no-default-features --features crypto,low-memory
cd rust/board && cargo build --release -p specte-board --features satochip
```

## The firmware, and what is not proved

The feature `satochip` of `specte-board` puts USART2 in its smartcard mode
(`rust/board/firmware/src/scard.rs`) and the card behind the wallet. The line is the one of
the legacy's reader on the Specter Shield: `PA2` is the I/O line of the card (open drain,
pulled up), `PA4` its clock, `PG10` its reset, `PC5` the `CMDVCC` of the ST8034HN, `PC2`
its `OFF` pin (read while the card has no supply: high with a card in the seat, low without
one). The card is always taken from cold: the supply goes off for a millisecond before
every activation. The clock of the card is 4.5 MHz (the
clock of APB1 by twice the prescaler of 5) and one element of time is 372 clocks of it, as
the legacy leaves it; the ATR comes in 1.5 stop bits and a guard time of 16, the blocks of
T=1 in one stop bit and the guard time the card asks for. The receiver is switched off
while a character goes out, so the line does not hear itself. The image with the card takes
30,256 bytes of the flash more than the image with the wallet alone (`rust/board/README.md`).

**On a unit of the bench the line spoke to the card, and the journeys ran on the board** (report
6, `docs/research/experiments/2026-12-07-hardware-hil/rust-board-06-satochip-on-the-board.md`). The
shield gives the line to `PA2` alone (`SC_IO`, pin 6 of `J12`, the pin its sheet names `USART2_TX`:
`shield/03_Peripherals.pdf` of the legacy), and the legacy declares `PA3`, the receiver of
`USART2`, a dummy that the board does not route (`mpconfigboard.h` of its `STM32F469DISC`). So the
legacy hears the card through the pin of its transmitter. It keeps its receiver on and drops as
many characters as it wrote, since its own come back on the line; switching the receiver off made
it miss a quick answer, it says (`ports/stm32/scard_io.c:292`, `358-363`). This line switches the
receiver off for the time a character goes out and on when the line is done with it. The unit (an
STM32F469I with the Specter Shield, and a card in its slot that is neither of the test cards) read
`PC2` high with the card seated and unpowered, and heard the card through that pin: the ATR (`3B
D5 18 FF 81 91 FE 1F C3 80 73 C8 21 10 0A`, T=1 with 254 bytes to a block), the PPS, the answer to
the `S(IFS request)`, and the answer of the applet to `detect`, a card with the applet and without
a seed. The boot report says of the slot what it found (`smartcard: in the slot, without a seed`;
the tries of the PIN when the card has one; why it cannot be asked otherwise). It heard all that
with `SCEN` written after the enable of the USART, the order of `HAL_SMARTCARD_Init`: written
before it, as the firmware had it, the receiver heard nothing at all, neither the card nor the
characters the line sends itself, with every register as the legacy leaves it (the diagnostic
images of the unit say it; in its half duplex mode the line heard itself). The unit heard its own
characters when the receiver stayed on, as the legacy says. A note of the bench read `PC2` low
with a card seated: a unit that reads it so makes every reset answer `CardAbsent`; this one reads
it high. The device does not set a card up (`satochip-tool setup` does it from a host), and the
unit has no line from a host to its slot: the card was set up over the console of the board, with
the feature `card-relay` (below), and from there the journeys ran on the board: the test vector
written from the recovery screen of the device, a signature judged by Bitcoin Core, a wrong PIN
(counted by the card, 4 of 5 left), the change of the PIN, a reset in the middle of a session. What
the board still has to show: what a cut of the supply of the card in the middle of an exchange
leaves on the line, and a soak. The framing of the line and the drain of its receiver at each
activation are taken on the unit by `connect` alone and by the journeys.

## The card in the slot to a host

The feature `card-relay` of `specte-board` (on top of `satochip`) is of a bench: the wallet does
not take the card (it is the entropy wallet of the chip, `!identity` says `"smartcard":"reader"`)
and the console command `card` reaches the slot (`firmware/src/scard.rs`, `Reader`):
`{"cmd":"card","apdu":"<hex>"}` answers `{"event":"card","seq":N,"hex":"<data and status word>"}`,
`{"cmd":"card","reset":true}` the ATR, and `{"cmd":"card","present":true}` `01` or `00`; a failure
of the line is `{"event":"card","seq":N,"error":".."}`. Every command of the applet but
`GET_STATUS` goes to the card inside its secure channel (`rust/satochip/src/channel.rs`: the
handshake of INS `0x81`, then every command in INS `0x82`, AES-128-CBC and HMAC-SHA1), so **no
PIN is on the console in the clear**; what is on it is the whole exchange, ciphertexts included,
and whoever writes to the console speaks to the card as a host does. No image of a user has the
feature. (An earlier sentence here said the PIN travelled in the clear: it was wrong, and
[the card asked](research/experiments/2026-12-16-satochip-the-card-asked/README.md) says what
does.) On a host, a relay turns the frames
of `unix.rs` (the socket `satochip-tool --socket <path>` speaks to) into these commands, and the
tool runs as it does over a reader: `setup` sets the PIN and the PUK of the card, `status` and
`info` read it. With the card set up, an image without the feature takes it as its key, and the
journeys run. The feature `bench-console` goes with it on a bench whose console daemon reads the
port in blocks: a keeper of 1,024 bytes every half a second keeps the daemon answering in a
second instead of ten (`rust/board/README.md`, "The console line"). The runs of the board, and the
scripts of the bench as they ran, are report 6.

## Limits

- A card that two factors protect (`needs_2fa`) is refused; so is a passphrase.
- The authentikey of the card (the key it signs its records with) is checked on every
    record, and **the pin of it is per boot**: `RealCrypto` keeps the key it pinned in RAM
    (`pin_card_authentikey` is not wired to the keystore at rest). The first unlock after a
    start takes the card in the seat on trust: its PIN is sent, and the authentikey it
    names is the one pinned from then on, for that start. From there another card is
    refused before its PIN is sent. The key is a stable one to pin: the applet v0.14-0.2
    makes it once, in its constructor (`CardEdge.java:563-573`), and neither the import of
    a seed (1692-1729) nor the reset of it makes another, and `0xAD` answers it on a card
    without a seed.
- The tries of the PIN are counted by the card (`OwnerPIN`, in both applets): a wrong PIN
    costs one, a right one gives it back, and a PIN that was changed is one the card has
    not verified (`update` resets the validated flag), which is why the new PIN is verified
    at once. Measured on the real card of v0.14-0.2 with the tool: five tries, a wrong PIN,
    four, the right one, five. The device shows the count the card gives, and warns at a
    start where it is below its maximum.
- T=0, the CRC of T=1 and the specific mode of an ATR are refused by `T1` (the cards of the
  bench are T=1 with the LRC, in the negotiable mode).
- A simulator of jcardsim cannot be reset by a relay (`reset-seed` on v0.14 and
  `factory-reset` on v0.14 need it): the tool says so.
