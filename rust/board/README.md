# The device side of the port, for the STM32F469I-DISCO board

A workspace of its own, nested under `rust/`: these crates are built for
`thumbv7em-none-eabihf`, the workspace above is built for the host. The parts that
touch no hardware build for the host as well and are tested there. `tools/gate.sh`
runs those host tests (`specte-card`, `specte-device`, `specte-render`, `--locked`)
and `cargo check --locked` on `specte-board` for `thumbv7em-none-eabihf`, the default image
with the real wallet (#192; one image since the owner's decision of 2026-12-13, #50
`7680190870`, where two were checked before); a check does not link, so `build_image.py`
still judges the image and its flash size.

| crate | runs on | holds |
|---|---|---|
| `specte-device` | board, tested on the host | what the device does with a touch, with a line from the harness and with a frame the scanner read, the session behind them (the model, the screen last shown, the sequence number), and the glue of the scanner over the async UART it is given (`gm65.rs`, through `gm65-scanner`): no board, no UART of its own, no toolkit |
| `specte-render` | board, tested on the host | draws one screen of the view model into pixels the caller owns, with embedded-graphics |
| `specte-card` | board, tested on the host | the card behind the `Storage` seam of the model: a FAT volume (`fatfs`) over a block device, an image in a file on the host and the slot of the board in the firmware |
| `specte-board` | board | the firmware: the spec, the model, the session and the renderer, wired to the panel, the touch controller, the slot of the card, the scanner and the console |
| `specte-expect` | host (`no_std`), never the board | what a step of a story is held to on the wire: the reader of the twelve keys of an expectation, for the story test of the device crate and for the browser module's `check_expectation`; `expect/README.md` |
| `specte-wasm` | `wasm32-unknown-unknown`, in a browser or under node | the same session on the seams of the web: a framebuffer, a pointer, a card of bytes, an internal flash of bytes, a frame from the page; `wasm/README.md` |

## Build and test

```
cargo host-test                         # the hardware-free crates, on the host
cargo build --release -p specte-board   # the firmware; the board target is the default
arm-none-eabi-size target/thumbv7em-none-eabihf/release/specte-board
```

On a shared build host set `CARGO_TARGET_DIR` to a directory of your own.

The toolchain of this workspace is pinned (`rust-toolchain.toml` beside its `Cargo.toml`:
1.100.1, with the sources of the standard library, `rustfmt` and the target): rustup installs
it where `rust/board` is the directory. Both components are there on purpose: the image
depends on them (the Traps below).

For the image of a commit, as the board's `!identity` names it, do not take the plain build,
which carries the paths it was built at (the Traps below):

```
python3 rust/board/tools/build_image.py                      # build/board-image/specte-board.bin
python3 rust/board/tools/build_image.py --expect <sha256>    # and say whether it is that image
```

It builds the wallet firmware at fixed paths in a box of its own: a mount namespace of
bubblewrap, or with `--box docker` a container, for a user that may not make a namespace of
its own (on both hosts of the lab a plain user may not). The toolchain is the one of the pin,
of which the box sees `cargo`, `rustc` and what the pin names; the network is away; and the
crates of the lock file have to be in the registry already (`cargo fetch --locked` once, with
the network). What comes out is the ELF, `specte-board.bin`, `build.log` and `image.json`
beside each other: the commit, the toolchain, the lock file, the features, and the length, the
CRC of `!identity` and the SHA-256 of the image. The last line is `IMAGE <json>`. `--check`
says whether a host can build it, and with which box; `--checkout` names another checkout; the
docstring of the tool says the rest. The container is built once on a host: `docker build -t
specte-image-box:1 -f rust/board/tools/image-box.Dockerfile rust/board/tools` (on ai-legion
with `--network host`: the resolvers of its daemon do not answer from containers).

The second host of the lab builds the same image from this one, with one command:
`python3 rust/board/tools/second_host.py [--expect <sha256>]`. What goes there is the commit of
the checkout, never the working tree; the first run also brings the crates, the toolchain of the
pin and the container (the same image by its id), and every step says how long it took. It
keeps a directory under the home of the user of ssh there (`specte-second-host`), and
`ssh ai-legion-small rm -rf -- specte-second-host` removes it. What each step cost on
2026-12-10 is in `docs/research/experiments/2026-12-10-second-host-worker.md`.

`cargo host-test` also replays every story of the spec through the session, one line per
step as the harness sends it, checks every expectation on the lines that come back (a step
that asks the host something included: its request goes in as the `host` command, its screens
and its answer come back), and draws every screen on the way.

`cargo host-run -p specte-device --example loopback` is a device that is all console, on the
host: it reads the lines the harness sends the way the firmware's loop reads them and writes
what the firmware writes. It is what a host-side driver can be written against before there
is a board. By default the loopback has the real wallet behind the model's `Crypto` seam
(`rust/crypto`): it comes up without a key and takes one from the words the `mnemonic`
command sends (`--wallet=real` stays accepted for the same default; `--wallet=recorded` puts
the recorded answers behind the seam and `!identity` says `"crypto": "recorded"`).
`--clock=step` makes the clock of the model one that stands still until a `tick` line
steps it, for a capture of an animated code frame by frame (`!identity` then says
`"clock": "step"`; `rust/board/tools/test_stepped_clock.py`).
`--count-turns` makes the loopback say on its error stream, as it ends, how many turns its
loop made and how many ended without a line (`{"event":"loop_stats","turns":N,"timeouts":M}`):
it is how `rust/board/tools/test_animated_redraw.py` counts the wake-ups of a loopback that
shows an animated code (#266).
`rust/board/tools/loopback_console.py` serves that loopback to the story tool as a console
(`tools/run_stories.py --target serial --console socket://…`), with the real wallet by
default (`--real` stays accepted; `--recorded` passes `--wallet=recorded`): both story suites
then run against the wallet on the host, with no board, which is where a board run of the
suites shows its failures first (#136).

`rust/board/tools/loopback_shard.py` runs the story suites on several loopbacks at once:
every shard is its own loopback, its own console port and its own story ids, and what comes
out is the union of the shards, judged as the story tool judges it. A story's time is pacing,
not computing, so this cuts the wall time nearly by the number of loopbacks. With four
loopbacks and the real wallet, the recorded suite took 86 s and the edge suite 124 s, against
5 min 16 s and 7 min 57 s one after the other on one loopback; the three suites (101 stories)
took 222 s in all and gave the same 96 pass, 5 skipped and 0 fail as the board, which took
38 minutes for them (`docs/research/experiments/2026-12-10-simulated-hardware-first.md`). It
takes the example built for the host: the crate's default target is the board's, so build it
with `--target x86_64-unknown-linux-gnu`, as `cargo host-run` does.

```
python3 rust/board/tools/loopback_shard.py --loopback <the example built for the host> \
    --spec 8eab8c3 --shards 4 --real --out build/shards
```

The loopback answers a line whole: every screen of the answer and its acknowledgement are
written before the next line is read, and its `!identity` says so (`"console": "sync"`). So
`tools/run_stories.py --pacing events` judges a step on what the console said for it and
waits for nothing, where the default waits 0.8 s a step for a screen that may still be
coming. It is refused, with the exit code 2, on a device whose `!identity` does not say it
(the firmware of the board does not). With four loopbacks and the real wallet the three
suites took 127 s with `--pacing events` and 223 s without (2026-12-12): a step took 0.49 s
instead of 0.97 s, the same 96 pass, 5 skipped and 0 fail, and the trace of every story the
same bytes. What is left is the read of the console (`python/specter_harness/serial_board.py`:
0.5 s a command, 0.3 s to close). `rust/board/tools/test_loopback_line.py` holds what the
loopback says of its console against what it does
(`docs/research/experiments/2026-12-12-events-pacing/`).

The loopback takes a card: `--sd=<image>` attaches a raw FAT volume in a file to the device,
behind the `Storage` seam of the model (`rust/model/src/storage.rs`), and `!status` answers
`"sd": true` only then; without it there is no card, and a save shows the error the legacy
shows for a missing card. `loopback_console.py --sd IMAGE --sd-keep DIR` gives every device a
copy of the image and keeps the copies; `rust/board/tools/sdcard.py` makes an image and reads
one back with the DOS tools (`mkfs.vfat`, `mtools`, `fsck.fat`), so that what reads a card is
never the port. Both story suites run with the real wallet and a card on the host, none
skipped (`docs/research/experiments/2026-12-10-storage/`). The filesystem is `fatfs`
(`rafalh/rust-fatfs` 0.4.0, at the commit the workspace names) over a block device
(`rust/board/card`), built `no_std` for the host and for `target_os = "none"` alike since
2026-12-12 (`docs/research/experiments/2026-12-12-card-for-the-board/`). The firmware uses
it since its slot had its driver (`firmware/src/slot.rs`;
`docs/research/experiments/2026-12-12-card-slot/`): `main.rs` starts the slot at boot, and
a card that answers is the storage of the model (`specte_card::Fat`), with `AbsentCard`
where there is none. Built and tested on the host; nothing of it has run on a board.

The loopback takes the internal flash too, since #384 (2026-12-14): `--flash=<image>` gives
the device sectors 2 to 4 of the board as a file of 96 KiB (`rust/board/card/src/nor.rs`: a
FAT volume behind `NorCache`, the filesystem the board mounts), made erased where there is no
file and refused where the file is not that size. On it the device keeps its keystore at rest
(`FlashKeyStore`, `rust/model/src/keystore.rs`): a PIN set in one run is asked for at the
next start, the host is refused until it is given, and `!identity` says `"keystore": "flash"`.
Since `4d4371f` (slice S7) a key saved from the screens (Settings, the storage, `Save key`,
`Internal flash`) is on the image too, sealed under `enc_secret` as the legacy wrote it, and
`Load key` on the list brings it back at the start after with no word typed: the device
answers the fingerprint and the account key of the key, and signs for a coin of it.
`--flash-fail=N` loses the power at the Nth erase or program of the run, and nothing more is
written: `rust/board/device/tests/loopback_keystore.rs` cuts every write that way (a wrong
PIN, a first PIN, a change of PIN, the wipe of the user, a save of a key) and holds what each
cut leaves.
Without the image the device keeps no PIN from one start to the next, as before; the journeys
of `journey.py` give every loopback a flash of the run, so that their power cycle passes
(`docs/research/experiments/2026-12-14-keystore-flash-loopback/`).
Since slice S6-a (Refs #338) a wipe erases the medium under the keystore on the loopback:
after the tenth wrong PIN, after the wipe of the user and after `!wipe`, nothing of what the
keystore held is on the image. A wipe erases the three sectors first and makes an empty
volume in their place, so that a new PIN is chosen in the same run; since the review of #560
no file is taken off one by one before the erase, so a loss of power in the wipe never
leaves the bytes of the keystore on a volume that asks for no PIN, on a keystore that lies
in the three sectors too. `!wipe` leaves the image erased, as a chip never written. An image
that is not a volume (a fill of bytes without order, a damaged boot sector) is erased and
made anew at the start, which comes up as a device without a PIN; a volume laid out as the
legacy's `f_mkfs` lays one (one table, 512 entries in the root) mounts as the port's own
does; and a device that does not answer when it is read is an error, which erases nothing
(the review of #560; `rust/board/card/tests/card.rs`, `nor.rs`). The flash itself can say
it since the first prerequisite of S6-b (Refs #338): `Sectors::read` answers a `Result`,
and a start that opens a keystore, on a flash that does not answer at any read of it, is an
error that changes no byte: where before, a device that did not answer could only leave its
buffer as it was, the mount read a boot sector of zeros, and the start erased the keystore
of the legacy (`rust/board/card/tests/nor.rs`). `loopback_keystore.rs` judges all of it
byte for byte and with the DOS tools, at a loss of power in each erase too. The keystore of
the firmware and the erase read on the bench are S6-b and S6-c.

The firmware reads codes through the scanner of the camera host (#57, the half that is
software): a GM65 on USART6 (PG14 sends, PG9 receives, 115200 8N1) through `gm65-scanner`
0.2.0, the crate of the organization for the module, at the commit the workspace names. The
glue is in two halves. `specte_device::gm65` (`device/src/gm65.rs`) is the half that knows
no board: the ladder of the crate over any async UART that can change its baud, the start of
scanning, and each read of the driver told as one of `News` (`Said`, `Frame`, `TooLong`,
`UartError`). `firmware/src/gm65.rs` is the half that is of the board: the UART of USART6
behind that baud-switch hook, the two waits, and the channel to the loop of the console.
`main.rs` starts its task as soon as the console is up. The task waits half a second for the
module, runs the ladder of the crate (115200, then the 9600 of the factory settings, then
the 57600 an M3Y keeps, and back to 115200), and reads from then on in the continuous
policy without the buzzer. The ladder runs apart from the boot: where nothing is where the
scanner would be it takes what the timeouts of the crate add up to, about seven seconds
(6,300 ms: three bauds, each two drains of 50 ms and a command that waits 2,000 ms, and
500 ms of the wait; that is what the virtual clock of the crate's `sim` counts in the test
below, a sum of timeouts and not a measurement on a board), and the device is up before the
scanner has said anything. The console says `scanner: USART6 at 115200, waiting for the
module to answer` at boot, then what the scanner is: `scanner: GM65, reading`,
`scanner: absent (nothing answered where the scanner would be)`, or `scanner: not reading
(<what went wrong>)`. `!status` and `!identity` say the same (`specte_device::scanner`).

A frame the scanner read where a scan is open is handed to the session as the `qr` line of
the console brings one, after `{"event":"scanner","frame":N,"bytes":M}` (the frame's number
since the boot). Where no scan is open it changes nothing and says nothing, and `!status`
counts it. A code longer than the reader holds (2,048 bytes; the codes this firmware shows
go to 2,331) is let go of, the console says `{"event":"scanner","lost":"too long"}`, and the
crate lets it go (Amperstrand/gm65-scanner#120, which the commit the workspace names holds)
and the reader reads on. What the device does with a frame is tested on the host
(`device/tests/scanner.rs`): the frames of the legacy, read as the module sends them, come
to the screens the `qr` line brings. Nothing of it has run on a board: the rig is the
owner's to place (#57, #39).

The glue is tested on the host too, since 2026-12-14 (`device/tests/gm65_glue.rs`): the
real driver of the crate and the real ladder run against the virtual GM65 module of its
`sim` feature, on a virtual clock, through `specte_device::gm65` as the firmware calls it,
and through no mock. A module at 115200, at the 9600 of its factory settings and at the
57600 an M3Y keeps is found, and each says `scanner: GM65, reading` (the crate names every
module that answers a GM65). An absent one is said absent after 6,300 virtual ms, the
bauds the module saw being 9600, 57600 and 115200. One that answers garbage once the probe
is over, or when the scan is to start, says `scanner: not reading (the module did not take
its settings)` in bounded virtual time; one that answers garbage from its first byte is
said absent, as the crate reports it. A code comes out as a frame without its end of line,
and two back to back in turn; a code of 2,300 bytes is `too long` once and the code after
it is a frame, the reader not made anew; an error of the UART injected is `UartError`, and
the code after it is read. `sim` is a dev-dependency of `specte-device` alone: the tests and examples of
that crate get it, and nothing else in the workspace. The firmware gets the crate with
`async` alone, as before (`cargo tree -p specte-board -i gm65-scanner` says `async,sync`).

The loopback has that arm behind a TCP port of its own, for the journey of the camera with
no module (`--scanner=<host>:<port>`, `device/examples/loopback/scanner.rs`). A host writes
one code per line to the port, any bytes up to `\n`. A code may hold 8,192 bytes, twice what
a scan takes, so a frame past the device's own bound reaches the device on this road (where
the reader of the board lets it go at 2,048); a longer one is let go of and said to be, as
the module's reader says of one. Each code is handed to the session by the same
`Scanner::read` the firmware calls, with the same lines on the console, and `!status` and
`!identity` carry `scanner` as on the board. The console says `scanner: a source of frames
on <address>, reading` once, where the board says `scanner: GM65, reading`. Without the
argument the loopback says nothing of a scanner. The journey runs through the port with
`tools/journey.py --loopback --real --journey qr-sign --via scanner`: the tool starts the
loopback with a free port of its own and writes each code to it (`tools/scanner_source.py`).
On this road what runs is what the firmware does with a frame, and nothing more: the
module, its UART and its driver are the crate's (Amperstrand/gm65-scanner;
`specte_device::gm65` and `firmware/src/gm65.rs` run against a virtual module by the tests
above, not on this road), and no board is. Read on 2026-12-14 at `564de04`: the three
forms passed through the port in 16.7 s with 58 checks;
`device/tests/loopback_scanner.rs` and `tools/test_scanner_sign.py` hold it.

The scanner costs the image 15,360 bytes of the flash and 7,260 of the static memory with
the recorded answers, 15,160 and 7,268 with the wallet (2026-12-13, at `99af8f1` and with
the scanner on top of it, built as above: 644,572, 80 and 9,936 against 659,876, 136 and
17,196; 1,483,760, 84 and 10,552 against 1,498,864, 140 and 17,820; 1,437,140 and 598,148
left in the flash). With the crate at the commit of #120 and without the arm that made the
reader anew, the flash grows by 104 bytes with the recorded answers and 328 with the wallet,
and the static memory of the task is 2,056 bytes smaller (2026-12-13, at `ae118ae` against
the same with the change, built the same way: 662,148, 136 and 17,228 against 662,252, 136
and 15,172; 1,500,744, 140 and 17,852 against 1,501,072, 140 and 15,796; 1,434,764 and
595,940 left in the flash). With the glue's hardware-free half in `specte-device` and the
pin at the merge commit of Amperstrand/gm65-scanner#122, `62e13f5` (2026-12-14, against
`01ac662` and in one checkout, as the plain build carries its path): the recorded answers
670,684, 136 and 15,260 against 669,900, 136 and 15,252 (784 bytes of text more); the real
wallet 1,507,792, 140 and 15,852 against 1,506,864, 140 and 15,844 (928 more); 8 bytes of
static memory more in both, the future of the scanner's task, which keeps the count of the
codes too long across a read. The code of the scanner itself is not what grew: its poll is 80
bytes longer and 118 bytes of the channel's sender were inlined away. The rest is in the
generic code of `alloc` and `core` (622 and 278 bytes with the wallet), which the one
optimisation of the image lays out differently; which of its decisions does it was not run
down. The ladder of the boot goes on the heap for as long as it runs
(some 5 KB): a task keeps what its state machine holds for as long as the device runs, and
the ladder's is as large as the buffer of the reader twice over.

The firmware carries the real wallet by default: `wallet` is a default feature of
`specte-board` since the owner's decision of 2026-12-13 (#50 `7680190870`), and it comes
with the small tables of secp256k1 and of the
hash functions (`low-memory` of `specte-crypto`). `--no-default-features` builds the recorded
answers, where #288 keeps them; the entropy of the chip is wired either way, for the shuffled
PIN keypad. The board's profile is `opt-level = "s"`
(`rust/board/Cargo.toml`; the owner's decision of 2026-12-09, #45). At `opt-level = 3` that
build does not link (5,856 bytes over the flash on `main` of 2026-12-09: 5,752 in `.rodata`
and 5,836 in `.data`, the linker's figures), since `main` took the addresses of the wallets
and the lock (#30, #40) and the identity of the image, the figures of the wallet's calls and
the entropy of the chip (#31). Both images are built the same way:

```
cargo build --release -p specte-board                        # the real wallet: the default image
cargo build --release -p specte-board --features satochip    # the wallet, the key on a card
cargo build --release -p specte-board --features satochip,card-relay,bench-console  # a bench (below)
cargo build --release -p specte-board --no-default-features  # the recorded answers
```

| firmware, release | text | data | bss | left in the flash |
|---|---|---|---|---|
| the recorded answers, `opt-level = 3` | 854,424 | 80 | 7,760 | 1,242,608 |
| the recorded answers, `opt-level = "s"` (the board's profile) | 730,364 | 80 | 7,768 | 1,366,704 |
| the real wallet, small tables (`wallet`), `opt-level = "z"` | 1,341,384 | 84 | 8,224 | 755,676 |
| the same, `opt-level = "s"` (the board's profile) | 1,585,832 | 84 | 8,232 | 511,228 |
| the same, `"s"` and the five crates of the crypto stack at `3` | 1,691,704 | 84 | 8,232 | 405,356 |
| the same, `opt-level = 2` | 1,962,388 | 84 | 8,232 | 134,636 |
| the same, `opt-level = 3` | does not link | | | 5,900 over |

The rows are of six builds of one commit (`66d823a`), each in a build directory of its own,
measured by the board window of 2026-12-09 (report 5). With the profile in the manifest, the
same two builds of `main` of 2026-12-09 (after #25, #48 and #49) give: the recorded answers
730,356, 80 and 7,768 (1,366,716 left); the real wallet 1,585,760, 84 and 8,232 (511,308
left); the real wallet at `3` does not link, 5,856 over. With the review of a transaction
whole and the slide on the page (#144), the real wallet is 1,632,924, 84 and 8,384
(464,144 left), 12,032 bytes of text more than `main` at `5a200cc` (1,620,892, 84 and
8,256: 476,176 left).
With the firmware embedding the part of the spec it reads at boot and not the whole of it
(#239; `rust/model/src/device_spec.rs`), the real wallet at `"s"` is 1,334,340, 84 and 8,320
(762,724 left), 531,600 bytes less than `cfab932` (1,865,940, 84 and 8,320: 231,124 left);
the recorded answers at `"s"` are 474,040, 80 and 7,760 (1,623,024 left), 531,680 less than
on `cfab932` (1,005,720, 80 and 7,760: 1,091,344 left). The spec the firmware parses is
141,651 bytes for 672,978: no story (the tests replay them) and no note on where a state, a
transition or a menu comes from, on one line. On the host the parsed whole spec holds
3,295,821 bytes of the heap and the part 782,291. The time of the parse on the board is
not measured for the part (269 ms for the whole at `"s"`).
With the QR encoder of the widget rows from `qrcodegen-no-heap` (#240), which goes to version
40 (2,331 bytes at level M) where the 180 lines of the port went to version 10 (213 bytes),
the real wallet at `"s"` is 1,335,404, 84 and 8,320 (761,660 left), 1,064 bytes more than on
`e8006e6` (1,334,340, 84 and 8,320: 762,724 left); the recorded answers at `"s"` are
475,536, 80 and 7,760 (1,621,528 left), 1,496 more. The crate takes 7,836 bytes of the heap
at each code it makes, free at return. On the board: the time of an encode is not measured
(on the host at `"s"`: 168 µs for 356 bytes, 970 µs for 2,331), and no scanner has read a
code of it.
With one secp256k1 context for the wallet of a session, made by `RealCrypto` and given to
every call that needs one (`rust/crypto/README.md`, "One secp256k1 context for the
session"), the real wallet at `"s"` is 1,324,164, 84 and 8,320 (772,988 left), 19,296 bytes
less than on `b0b2348` (1,343,460, 84 and 8,320: 753,692 left). The three kinds of context
the wallet built per call (signing, verification, both) were three copies of the code of
the library in the flash; the image now creates a context in two places, the one of the
session and the arm of taproot that `miniscript` compiles for a descriptor the device
refuses. The recorded answers at `"s"` are 484,688, 80 and 7,760 (1,612,464 left): the
image of `b0b2348`, byte for byte. The static memory is as it was. The context is one
block of the heap, 180 bytes (the size of the context on this target, read from the debug
information of the image), held from the start of the session; the figures of the heap on
the board are not measured with it.
With the code of the signed transaction on its alert (#201: `specte-qr-encode` in the
model), built from `5241627` on 2026-12-12: without the wallet 510,792, 80 and 7,816
(1,586,360 left), with it 1,348,916, 84 and 8,376 (748,236 left). That is 26,104 and
24,360 bytes of the image more than on `main` (484,688, 80 and 7,760, and 1,324,556, 84
and 8,320), and 56 bytes of the static memory more; the model has four fields more. The
three encoders are linked, and none runs on the board yet: nothing there hands the model a
signed transaction to show (`Model::set_signed_psbt` has no caller outside the tests), so
no way on the board reaches that code. In the image without the wallet, read from its
symbols: 7,412 bytes of `bitcoin_hashes` (the checksum of the fountain), 4,176 of
`specte-qr-encode`, 1,344 of `ur`, 1,120 of `minicbor`; the rest is the methods of the
model and what they make.
With the order of the digits on the PIN keypad drawn from the entropy of the chip (Refs
#59), built from `d89c16f` on 2026-12-12: without the wallet 589,064, 80 and 9,808
(1,508,088 left), with it 1,427,356, 84 and 10,400 (669,796 left). That is 672 and 1,032
bytes of the image more than on `main` (588,392, 80 and 9,800, and 1,426,324, 84 and
10,360), and 8 and 40 bytes of the static memory more. In the image without the wallet
nothing gives the model a source: the drawing from bytes is linked, and the order stays
the clock's.
With the legacy AEAD seal in `specte-model::seal` (Refs #338, slice S1), built from `b721e65`
on top of `8f78b28` on 2026-12-13: without the wallet 662,140, 136 and 15,172 (1,434,876 left
in the flash), with it 1,500,704, 140 and 15,796 (596,308 left). Against `8f78b28` (662,140,
136 and 15,172; 1,501,024, 140 and 15,796; 1,434,876 and 595,988 left), that is 0 bytes and
320 bytes less of text and 0 bytes of static memory: nothing in the firmware calls
`specte_model::seal` yet, so the linker drops the unused module until the keystore slices call
it.
With the virtual NOR flash peripheral (`specte-card::nor`: `Sectors`, `ImageSectors`,
`NorCache`, `format_fat12`, `open_flash`) and the keystore seam (`specte-model::keystore`:
`KeyStore`, `FlashKeyStore`, `MemoryKeyStore`, `AbsentKeyStore`) (Refs #338, slices S2 and
S3), built from `6984245` on top of `564de04` on 2026-12-14: without the wallet 663,780, 136
and 15,180 (1,433,236 left in the flash), with it 1,502,640, 140 and 15,820 (594,372 left).
Against `564de04`, built the same day (663,828, 136 and 15,180; 1,502,656, 140 and 15,820;
1,433,188 and 594,356 left), that is 48 bytes and 16 bytes less of text and 0 bytes of static
memory. Read from the symbols of both images: none of `specte_card::nor`, of
`specte_model::keystore` or of `specte_model::seal` is there, though `FlashKeyStore` calls
the seal; nothing in the firmware calls the keystore yet (and `BlockDevice::flush` stays the
default on `BoardSlot`, the device of the board), so the linker drops the unused modules
until slices S4–S6 wire them in.
With the model asking the seam of the keystore at rest (`Model::with_keystore`,
`Model::keystore_opens`; `AbsentKeyStore` where none is given) (Refs #338, slice S4), built
from `3ec8f44` on top of `4bf4447` on 2026-12-14: without the wallet 666,644, 136 and
15,204 (1,430,372 left in the flash), with it 1,504,928, 140 and 15,844 (592,084 left).
Against `4bf4447`, built the same day with the same tool (663,668, 136 and 15,180;
1,502,456, 140 and 15,820; 1,433,348 and 594,556 left), that is 2,976 and 2,472 bytes of
text more and 24 bytes of static memory more (the model has two fields more: the keystore,
and the old PIN of a change in course). What the firmware links of it is the model's way to
the seam and `AbsentKeyStore`: nothing in the firmware gives the model another keystore, so
the PIN is still kept as before, in the variables of the session.
With a key at rest on the flash, saved, listed, loaded and deleted through the seam of the
keystore (`Model::keystore_step`, `Model::wallet_before`, `Model::keep_key_files`; Refs #338,
slice S7), built from `4d4371f` on top of `00b46fb` on 2026-12-14: without the wallet
670,148, 136 and 15,252 (1,426,868 left in the flash), with it 1,507,472, 140 and 15,844
(589,540 left). Against `00b46fb`, built the same day with the same tool (668,228, 136 and
15,252; 1,505,552, 140 and 15,844; 1,428,788 and 591,460 left), that is 1,920 bytes of text
more in each and 0 bytes of static memory more. What the firmware links of it is the model's
way to the seam, as before: nothing in the firmware gives the model another keystore than
`AbsentKeyStore`, so no key is saved on a board until S6-b.
With the wallet a default feature and the generator of the chip wired whatever the features
(D18, #50 `7680190870`), built from `23cd910` on top of `fced898` on 2026-12-14, the one
after the other in the same checkout, a plain build: the default image, with the wallet,
1,505,112, 140 and 15,844 (591,892 left in the flash, by the length of the image: 1,505,260
bytes), the size to the byte of `fced898` built with `--features wallet` (1,505,112, 140 and
15,844; 1,505,260 bytes); `--features wallet` beside the default asks cargo for the same
build, which it does not make again. `--no-default-features`, the recorded answers with the
generator wired for the keypad, is 667,940, 136 and 15,252 (1,429,072 left), against
666,756, 136 and 15,204 at `fced898` (666,896 bytes; 1,430,256 left): what the generator
costs an image without the wallet is 1,184 bytes of text and 48 bytes of static memory.

With the key on a Satochip in the slot of the board (the feature `satochip` of
`specte-board`, on top of `wallet`; `firmware/src/scard.rs` and `docs/satochip.md`), built
from `a2324a2` on 2026-12-15: with the wallet alone 1,521,440, 140 and 15,852 (575,572 left), with
the card 1,551,696, 140 and 15,852 (545,316 left): 30,256 bytes of the text more, and the static
memory as it was. The line of the slot is USART2 in its smartcard mode, with the registers of the
legacy's reader; the T=1 over it is proved on the host (`satochip/tests/t1.rs`, against a peer
that speaks it for the mock card). **On a bench unit the line spoke to the card** (`SCEN` written after the enable of the USART,
without which the receiver hears nothing): the seat seen by the `OFF` pin, the ATR, and the answer
of the applet (`docs/satochip.md`). **The journeys ran on the board** on 2026-12-16 (report 6,
`docs/research/experiments/2026-12-07-hardware-hil/rust-board-06-satochip-on-the-board.md`): the
test vector written to the card from the recovery screen, a signature judged by Bitcoin Core, a
signed message, the refusals, the session, a wrong PIN, the change of the PIN and the wipe, ten
journeys of ten in one run of 129 s, 37 checks of 37.

Two features of `specte-board` are of a bench, and no image of a user has them. `card-relay` (on
top of `satochip`) makes the card in the slot the host's: the wallet does not take it, `!identity`
says `"smartcard":"reader"`, and the console command `card` reaches the slot
(`firmware/src/scard.rs`, `Reader`), so that a host sets the card up and reads it over the
console of the board (`satochip-tool --socket <path>`, and a relay that turns its frames into
the command); every command of the applet but `GET_STATUS` goes inside the secure channel of
the card, so **no PIN is on the console in the clear** (an earlier sentence here said it was;
the note `docs/research/experiments/2026-12-16-satochip-the-card-asked/README.md` says what
does). `bench-console` puts a keeper on the console: a line of 1,024 bytes every half second
(`KEEPER_BYTES`, `KEEPER_TICKS` in `firmware/src/main.rs`), for a console daemon of a bench
that reads the port in blocks of 1,024 bytes with a timeout of 10 s and looks at what a tool
wrote only between two reads: without it every line costs such a daemon 10 to 20 s. A tool
leaves the keeper's lines out (they start with `keep `).

The flash of the board is 2 MiB (2,097,152 bytes). The figures of the flash are the
image's, as the firmware says them in `!identity` (`image.bytes`): 8 to 48 bytes more than
the text and data that `size` counts. The wallet build at `opt-level = 3` linked until
`main` took the addresses of the wallets and the lock (#30, #40): the image report 4
proves on the board was built at `db17eaf`, before both, and was 2,090,244 bytes with
6,908 left. The five crates of the crypto stack are `specte-crypto`, `secp256k1-sys`,
`secp256k1`, `bitcoin_hashes` and `bip39`; at `"s"` they take 98,732 bytes of the text,
where `miniscript` takes 225,836 (25 % of it: descriptor code the wallet compiles for each
of its key types). The profile of the board is `opt-level = "s"` since 2026-12-09: the owner's
decision, taken on this table (#45). `"z"` is the next lever, for the day an image comes within
150 KB of the flash, and after a run of the journeys on the board with it (IMP-047). On the
board, each built at `66d823a` and run
with the journeys (once each; the image of `main` sixteen times; the image at `2` only with the
fix of the CRC unit, Traps): a key is recovered in 35 to
37 s at `"s"` and at `"z"` (36 to 38 s on the image built at `3`, report 4), and the wallet's
calls to review a transaction and to sign are 11 % shorter than on that image (5.65 s and
5.74 s, against 6.30 s and 6.38 s); the loading of a mnemonic is 46 % longer (871 ms, against
598 ms) and 21 % longer again at `"z"` (1,057 ms), where the spec takes 443 ms to parse
(269 at `"s"`). The five crates at `3` on top of `"s"` cost
105,872 bytes of the flash, make the loading of a mnemonic 30 % shorter (611 ms) and the
review and the signing 12 % longer (6.32 s and 6.41 s). At `2` the spec is parsed in 246 to
248 ms (269 at `"s"`) and the wallet's calls to review and to sign take what they take with
the five crates at `3`, for 134,636 bytes left in the flash; and the image of `66d823a` at
`2` fails its own check of the CRC unit (Traps).
The line of the console is 4,096 bytes long in the memory of the board (`bss`), not in
the flash: it costs the flash 16 bytes.
With the full tables of secp256k1 the wallet does not link: at `main` of 2026-12-08
18:18Z that build needed 3,174,112 bytes of flash, 1,076,960 more than the board has (the
figure the linker reports). Neither build with the wallet links in debug.

The screen tests of `specte-render` also write PNG pictures of what they drew, for a person
to look at: every screen of the spec among them. They go to the directory named by
`SPECTE_RENDER_OUT`, or to a `specte-render` directory under the system's temporary
directory. The picture encoder is behind the crate's `png` feature, which the firmware does
not turn on.

## The board, as the firmware uses it

- Console: USART3, PB10 sends and PB11 receives, 115200 8N1. That is the ST-LINK
  virtual COM port. (PD8 and PD9 are SDRAM data lines on this board.) What it carries is
  below.
- Panel: NT35510, 480 by 800, ARGB8888, in SDRAM from `0xC0000000`. The heap is the
  SDRAM behind the panel.
- Touch: FT6X06 on I2C1.
- **What the camera of the bench reads of the panel** (#540; from its photo of 2026-12-09,
  `docs/research/experiments/2026-12-09-touch-on-the-panel/01-panel-before-960.jpg`, so these
  are the numbers of that one photo): a 960 by 720 frame; the board on its side, its top to
  the left, seen from aside and tilted about 13°, so that the 800 px of the panel are about
  650 px of the photo and its 480 px about 330; soft. It lifts the middle of the range: the
  dark background of the theme comes out at about 96 of 255, the face of a button (97 on the
  panel) at 142 to 177 across the panel, white at about 227; and the wrap over the panel
  throws highlights as bright as white. So, for anything a test is to read from a photo of the
  panel: bright on the background, where white keeps about 130 levels (on a button about 60,
  beside highlights as big); 12 px or more on every side; and counted in whole blocks, not
  placed by an edge. A block is counted against a threshold taken from the frame, and in frames
  made to these numbers a frame is set upright by the four corners of its lit panel; on the one
  real photo those corners are not found under the wrap's glare (that experiment, "What it does
  not show"). The blocks of the hold follow this rule; they were checked in frames made to
  these numbers, not in a photo of a board
  (`docs/research/experiments/2026-12-21-hold-blocks-for-the-camera/`). The board package's
  camera tools on the same photo (2026-12-26, no board touched): by its light the panel is not
  found; laid on the framebuffer by hand it agrees with `menu-frame.png` (0.88), and with the
  same in a mirror (0.86), so the first screen cannot say "nothing mirrored" as it is
  (`docs/research/experiments/2026-12-26-the-photo-of-2026-12-09-through-the-camera-bench.md`).
- Time: `time-driver-any` lands on TIM12 on this chip. `embassy-stm32` generates the
  interrupt handler of the time driver only with its `rt` feature, which is on by
  default: keep the default features, or the board hangs shortly after start.
- Random numbers: the generator of the chip (RNG), whatever the features, for the keys the
  device makes itself and for the order of the digits on a shuffled PIN keypad.
  What is entropy and what is refused is decided apart from the registers
  (`device/src/entropy.rs`, which the tests of the host drive), and the firmware gives the
  registers (`firmware/src/entropy.rs`). One generator is brought up at boot and shared
  between the wallet's `Entropy` and the model's `RandomBytes`; a generator that gives no
  word in 50 ms, reports an error, or gives a word of zeroes for the key, is refused and the
  device stays up to say so. A fill is whole or not at all: one that stops leaves zeros, the
  wallet refuses the key, and the keypad falls back to the boot clock (`Upclock`) so the
  layout still changes without adding a refusal screen. Without the `wallet` feature
  (`--no-default-features`) the firmware has no wallet to make a key, and the keypad keeps
  the generator: `!identity` says `entropy: stm32-rng` in both builds, or the refusal.
- Image: the CRC unit of the chip reads the image it is part of at boot
  (`firmware/src/image.rs`), from the first byte of the flash to the end of the initial
  values of `.data`. The unit is started over before each of its two computations (the
  example of the manual, then the image), and a barrier follows each start (Traps). The
  unit is checked against the software model first, and only a unit that agrees reads the
  image. What the board may then say is `verdict` of `device/src/identity.rs`: a unit that
  disagrees makes the board say that it cannot say which image it runs, and no figure of
  it is published.

## The console line

At boot the console writes what the board found out about itself (SDRAM, heap, touch
controller, how long the spec took to parse and the first screen to draw), ending in a
line that says `console up`. Then the line protocol of the harness starts, and the first
thing it carries is the first screen. The rules are in the module docs of
`specte_device::session`; in short:

- A command is a JSON object on one line, the same commands the simulator takes
  (`click`, `pin`, `type`, `mnemonic`, `digits`, `key`, `screen`, `cancel`, `slide`, and
  `card` in an image with `card-relay`). A line can be
  4,096 bytes: a request of the host to sign a PSBT is one line, and a PSBT is longer than
  512 bytes. A line longer than that is dropped whole and counted in `rx_errors`.
- Any other line is taken as a bare JSON value that the legacy protocol sets on the
  screen, as the legacy trace console takes it. So are the lines that start with `!`: the
  legacy spike's control lines, of which the board answers `!status`, `!identity`,
  `!reset`, `!wipe` and `!fb`. `quit` starts the board over.
- A command answers with the screen it led to (`{"event":"screen",..,"seq":N}`) and then
  `{"event":"ack","cmd":..,"ok":true,"seq":N}`. A command the model refuses answers with
  the acknowledgement alone, `ok` false and the reason in `error`, and the sequence does
  not move. A line that is not JSON is refused the same way, never dropped.
- `{"cmd":"qr","frame":"<the text of a code>"}` is one frame the scanner read
  (`Session::scan`, #294), taken on `qr.scan` alone: a code that is not in parts is the
  request of the host as it is, one in parts (Text, Legacy BC-UR, Crypto-psbt) is read a
  frame at a time with the legacy's marks on the screen, and a code read whole opens the
  review as the `host` command does, as screens and not popups. The answer of a signing
  request is the code on `alert.tx_signed`, in the form that came in: no `host` event is
   sent. The scanner of the camera host reads codes into the same place since #57 (above),
   and the source of codes of the loopback reads them there too (`--scanner=`, below);
   this line is how a code reaches the session from a host and from the tests. The same line
  is taken under the name the spec gives the step, `{"cmd":"scan",..}`. Its acknowledgement
  says what became of
  the frame: a part read with `part` and `of`, a code read whole with `complete`, and a
  frame not taken with `ok` false, `refused` and why (`no scan`, `not in this build`,
  `empty`, `too long`, `too many parts`, `spent`, `conflict`, `unreadable`), the line, and
  how far the code was. A frame that changes nothing is the acknowledgement alone. One the
  host refuses, or one beyond what a scan takes (a frame of 4,000 bytes, a code of 256
  parts, 1,024 frames, 1 mebibyte of frames), ends the scan with the alert of the host, as
  the way of the legacy ends, and the line of the alert names the kind first (#299, carried
  onto this host; `rust/model/tests/qr_scan.rs`, `rust/board/device/tests/qr_io.rs`).
- `{"cmd":"tick","ms":N}` steps the clock of the model by `N` milliseconds on a loopback
  started with `--clock=step`, and sends the screen again (`Session::tick`): the frame of an
  animated code is read on demand, `tick` then `!fb`, and the acknowledgement says which
  part it shows (`part`, `of`). Without `ms`, with `0`, or where the clock of the loopback
   runs on, the line is refused and the sequence does not move. The simulator takes the same
   line with `SPECTER_CLOCK=step`, and `screenshot` reads its frame.
- Where the clock runs on, no line asks for a frame: the loopback, the window and the board
  draw the next part of an animated code by themselves, every 500 ms as the legacy draws it
  (`Session::refresh`, asked on each turn of the loop of the device; #303;
  `rust/board/tools/test_animated_redraw.py`). No event says a frame: `!fb` gives the panel
  as it is. Which frame the clock gives is asked of the model without building the code
  (`Model::signed_psbt_frame_index`; #266), so a turn between two frames allocates nothing,
  and the loopback's wait for a line ends when the next frame is due
  (`Session::next_frame_in_ms`), not every 20 ms: with nothing to animate, or with
  `--clock=step`, it sleeps until a line comes.
- `!fb` sends what the display controller scans out, in the format of the legacy firmware's
  trace console: a header with the geometry as the controller's registers have it, the pixels
  run-length coded in base64 parts, then the acknowledgement (`specte_device::frame`). The
  harness decodes the dump of either firmware with `decode_frame` and `frame_to_image` of
  `python/specter_harness/serial_board.py`.
- `!identity` says what runs: `board`, `chip`, `version`, `spec` (the commit of the legacy
  firmware the spec was compiled from), `wallet` (whether the real wallet is built in),
  `crypto` (`specte-wallet` or `recorded`), `clock` (`step` where `--clock=step` made it
  one a line steps, else `wall`), `renderer`, `entropy` (said once, at boot:
  `stm32-rng`, or why the generator gave no word then), `scanner` (whether the module
  reads codes, as `sd` says whether the card answers), `profile`, and `image`: `bytes` and
  `crc32` of the image as the unit read it, `image_ms` how long that took, and `image_unit`, whether
  with the software model (`specte_device::identity`) on the example of the reference
  manual. When the board cannot say which image it runs, `image` is an `error` and carries
  no figure: the unit disagreed with the model (`image_unit: FAIL`), or the marks of the
  linker say no image. The boot report says the same line after `image: `. The figure is
  published by `verdict` alone (`specte_device::identity`): a line that holds one beside the
  refusal of the unit does not print it. `tools/firmware_queue.py` computes the same CRC
  from an image file: a board whose `image.crc32` equals it runs that file.
- `!status` says `heap_bytes`, `heap_free`, `uptime_ms`, `draws`, `last_draw_ms` (drawing
  and presenting together), `last_present_ms` (the presenting alone), `worst_draw_ms`,
  `rx_errors`, `tx_errors`, `sd`, `scanner` (`reading`, `model`, `error`, and the frames:
  `read`, `handed`, `no_scan`, `unreadable`, `too_long`, `uart_errors`), and `crypto`: for
  every method of the wallet that was
  called, `calls`, `last_us`, `worst_us` and `total_us` in microseconds
  (`specte_device::timed`); `null` where the answers are recorded.
- A tap on the panel does what the command of the widget it lands on does, and is
  answered with the same lines, with one exception, the next point. A finger that moves
  scrolls the page that is up, a row of the page for a row of its way, and taps nothing
  (`specte_device::Session::touch`, #144); a push past an end of the page, even less than a
  row, is forgotten, so that the way back starts at once.
- **The Confirm button of the screens that sign is pressed by holding it** (#535): on the
  confirmation of a transaction (`tx.confirm`) and of a message (`prompt.signmessage`), a
  press on Confirm begins a hold, and the press is made on the first reading, after a second
  (`Session::HOLD_NS`), that finds the finger still on the button. Meanwhile ten blocks
  across the top of the screen, right under the bar of the network, light up one by one, in
  the colour of the button's text: not on the button, where the finger that holds it would
  hide them (#540), and bright on the background, 12 px tall, as the camera of the bench can
  count them ("What the camera of the bench reads", below). The blocks alone are handed to
  the panel (`Session::take_bar`, `show_bar` in `firmware/src/main.rs`),
  as a whole screen costs about 200 ms to draw. **A
  tap on Confirm confirms nothing and refuses nothing**: the request waits, and the button
  reads "hold to confirm" until the screen is shown again. A lift before the count, a finger
  that leaves the button or a page that moves under it ends the hold. Cancel is a tap, and the
  console's `click` on Confirm stays a tap. Not seen on a board: the hold is read by the host
  tests, the bar and the words from pixels on the host, the firmware built for the board and
  not run on it.
  Each pointer event is reported too, as before: one `{"event":"pointer",..}` line per
  event. A tool makes the slide with `{"cmd":"slide","rows":N}` (`Session::slide`): a finger
  that is not on the panel, through the same pointer and slide. It answers the screen and an
  acknowledgement that says `moved`, the rows the window went down the page, and is refused,
  with the sequence unchanged, where nothing moves (`no page on this screen`, `a slide wants
  rows: above zero, or below`, `the page is at that end`). The simulator's console takes the
  same command, and a drag of the mouse on a page of its window goes the same way. The
  journey `slide` of `tools/journey.py` reads a review longer than two screens to its last
  line with it (`docs/research/experiments/2026-12-12-review-slide/`).

The device comes up with no PIN set, on network `regtest` (a constant in
the firmware). It stores nothing of a key, so a reset starts it over as far as the key goes;
since #345 the card keeps the wallets the host brought and the label, and they are back once
the words are given again (#338). A key made on the device ("Generate new key") comes from
the generator of the chip in the default image, with the wallet; on the recorded answers
(`--no-default-features`) the screen shows the recorded words. `!wipe` is the legacy
board's factory reset, which the harness asks for to start from a fresh device. On the
firmware the device keeps no keystore, so there is nothing to erase: it is answered with
`wiping` true, as the legacy board answers it, and the board starts over, which leaves it as
fresh as a wipe would. On the loopback with `--flash=<image>` (slice S6-a, Refs #338) the
session asks the keystore to erase its medium first (`Model::wipe_keystore`): the image is
left erased, as a chip never written, and the start after is that of a device without a PIN;
where the erase failed, the acknowledgement says `ok` false and why, nothing else is asked of
the medium, and the device starts over all the same. The start after finds the keystore as it
was, behind its PIN, where nothing was erased; where the erase had begun, it finds no volume,
makes one anew, and starts as new, without a PIN. A medium that has no erase (a stand-in, a
card image) keeps the bytes of the files it took off, and the acknowledgement does not say so.
Before the reset the session is let go of (`specte_device::session::reset`, which the tests of
the host read at the moment of the reset), so that the key of the session wipes itself: the
SDRAM keeps its bytes over a reset of the chip.

`tools/console.py` sends lines to the port and prints what comes back, each line once the
answer to the one before it has arrived; it needs pyserial and nothing else:

```
python3 tools/console.py --port /dev/ttyACM0 --wait-boot 120 '{"cmd":"screen"}' '!status'
python3 tools/console.py --loopback '{"cmd":"screen"}'        # the same, no board
```

`tools/journey.py` drives the journeys of the brief on a device, a board or the loopback
with `--wallet=real`, and judges each of them from the host: a key against a derivation of
this file (BIP-39, BIP-32, BIP-173, held against published vectors), a signature against a
private node of Bitcoin Core, the code on the panel (read from `!fb` with `zbarimg`) against
the key's master public key, and a key made on the device against the words the panel shows
(read from `!fb` with `tesseract`). A journey that fails goes on record and the run goes on.
In one run it recovers the 12 words of the vector of BIP-84 and signs with the key, exports
the master public key of the standard account and of two other purposes, types a custom
derivation (`84h/1h/5h/7h`) and judges the key the panel shows, enters a passphrase in the
settings and judges the key after it, registers a wallet from the host and signs for it,
locks the device and sees it refuse, resets, makes a key from the entropy of the chip and
exports it again, and recovers 24 words. Four of these are probes, and each runs alone with
`--probe`:
`session`, `export-more`, `derivation` and `passphrase` are journeys the port failed on a
defect that `main` has fixed (#40, #42, #51), kept as their regression journeys; the first
three pass on the board, and `passphrase` passes on the loopback and has not been run on the
board since the fix (#53). A `click` whose text names no button the screen shows is refused
by the tool, not sent. It writes every line, the pictures and `journey.json` to `--out`:

```
python3 rust/board/tools/journey.py --loopback --real --out /tmp/journey
python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted --image specte-board.bin --out evidence
python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted --image specte-board.bin --probe derivation --out evidence
python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted --image specte-board.bin --probe passphrase --out evidence
```

`tools/commands.py` sends the device every request of the legacy host's table (`commands` of
the spec), each as the legacy sends it, answers the panel it opens and judges the answer
where the host can know it: keys against the derivation of `journey.py`, a signature against
Bitcoin Core, a `signmessage` signature by the key it recovers to, `slip77` by the rule of
SLIP-77, the words a panel lists against the key's or the request's. It takes the same
consoles as `journey.py`, resets the device at the end, and writes `commands.json`,
`commands.md` (the table), the console log and the pictures to `--out`:

```
python3 rust/board/tools/commands.py --loopback --real --out /tmp/commands
python3 rust/board/tools/commands.py --port 'rfc2217://host:port' --image specte-board.bin --out evidence
```

`tools/firmware.py` computes from an image file what the firmware says of it in
`!identity` (`image_identity`), and writes the manifest of a build (`manifest`).
`tools/hw_worker.py` is the board window in one command: it takes the place on the bench
under a signed name, opens the console, reads the flash whole (to `/opt/bench/backups/` of
the bench host) and writes the image if the board does not run it (twice at the most: two
writes that do not bring the board up leave it alone, with what ran before written back),
sees the board come up on a reset of its own, drives the journeys, runs the `--then` command
if there is one, and gives the place back on every exit path. Its exit code is 0 when what
was asked was done.

What writes is `--writer`: `st-flash` (the default) or `openocd`. The reset by the debugger
after an `st-flash` write is there because `st-flash` (1.8.0) leaves two things behind: the
vector catches of `DEMCR` set, so that the board halts at its next reset, and the firmware
that ran resumed at the address where it was halted, an address of the new image now: that
board is silent. The bench host's `st-util` and `gdb-multiarch` clear the catches and reset
the core; nothing else is touched. With `--writer openocd`, OpenOCD writes, verifies and
resets (`program <file> 0x08000000 verify reset exit`); the boot report is waited for; what
the write left in `DEMCR` is read after it, said and put on the report (`demcr_after_write`),
and `DBGMCU_CR` is put back to its reset value in the same batch of the debugger, with what
it read before and after on the report (`dbgmcu_cr`). Before `st-flash` reads the flash of a
board that is up, OpenOCD reaches it under reset (`reach_the_board`), which resets the board
and sets the three low-power bits of that register: with them clear the clocks go off when
the core sleeps, and `st-flash`, OpenOCD and the gdb server cannot reach the board plainly.
The words the worker sends to the bench host, and what it makes of the answer, are checked
against a bench host that is not there:
`.venv/bin/python rust/board/tools/test_hw_worker.py`. A board that did not come up is reset
by the debugger, whatever wrote it. Before a window, `test_requirements.py` beside it, run in
the `.venv`, says whether that Python has what the tools need and `requirements.txt` names it.

`--no-journey` brings the board up and runs no journey; `--then` is a command that runs once
the console is closed, with `{console}` replaced by the console's URL.

```
python3 rust/board/tools/hw_worker.py --image specte-board.bin --out evidence \
    --as 'specte-rs#mission~est=1h~wallet-on-board'
python3 rust/board/tools/hw_worker.py --image specte-board.bin --out evidence --writer openocd \
    --as 'specte-rs#mission~est=15m~bring-up' --no-journey --then "tools/console.py --port {console} '!status'"
```

Open the port before the board is reset: the boot report and the first screen come once, at
boot, and a COM port discards what arrived before it was opened.
`--port` also takes a pyserial URL, for a console the bench exporter serves over the
network (`rfc2217://host:port`).

`tools/fb.py` asks for the framebuffer and writes it as a PNG, decoded by the harness's own
`decode_frame` and `frame_to_image`; with `--against` it compares two pictures by the
harness's `compare_images`, at channel thresholds 32 and 0, and `--side-by-side` puts them
next to each other. It needs a checkout whose `python/specter_harness/serial_board.py` has
the decoder (`--harness`, by default this repository's) and its dependencies (Pillow):

```
python3 tools/fb.py --loopback --out host.png
python3 tools/fb.py --port 'rfc2217://host:port' --out board.png --against host.png --side-by-side both.png
```

Memory, as measured on the host with a counting allocator: the parsed spec with the model
built on it takes about 2.1 MiB of the heap, the canvas the renderer draws into 1.1 MiB,
of 14.5 MiB. On the board 1,488,068 bytes of the heap are in use after the model is built
(the boot report says so; 1,488,464 on the image with the wallet). The firmware with the recorded
answers is 834 KiB of the 2 MiB flash, most of it the compiled spec and the fonts; with the
wallet, at `opt-level = "s"`, it is 1,585,924 bytes (Build and test: what the text is).

## The wire of Specter-DIY on a port

The loopback speaks the device side of the legacy's USB protocol on a TCP port, as the legacy
simulator has it on 8789: `--usb=<host>:<port>`. The framing is the legacy's own
(`src/hosts/usb.py` of the firmware, line for line in `specte_device::wire`): a command is
ended by `\r\n`, `\r` or `\n`, the device answers `ACK\r\n` first and then the answer ended by
`\r\n`. A command goes in as a request of the host on the console's path, so it is on the
console's log, and one that needs the user waits for a tap on the console: nothing confirms
over this wire. It has the commands of the legacy's table (`fingerprint`, `xpub`, `sign`,
`signmessage`, `showaddr`, `getrandom`, `addwallet`, `getlabel`, `setlabel`, `listwallets`,
`slip77`, the backup by its prefix `bip39:`, and what the legacy detects: the words of a
mnemonic, a wallet file, an address to verify) and nothing of the console: `!fb`, `!identity`,
`!wipe`, `quit` and a line of JSON are, to it, requests no app knows. The console line is for
developing; this port is what a wallet speaks to. Its vectors are the bytes the legacy
simulator wrote (`device/tests/wire_vectors.json`), and `tools/usb_wire.py` records, replays
and proves them against the port. A command may hold at most 1,048,576 bytes on this port; a
longer one is acknowledged and then answered `error: command too long`. That limit is the
port's, with its reason where it is named (`LIMIT`, `device/examples/loopback/usb.rs`): the
legacy writes the command to a file on its card and has none of its own. The loopback takes a
second port beside it, for the codes of the camera host: `--scanner=<host>:<port>`, said under
the scanner above, one code per line (`device/examples/loopback/scanner.rs`).

One of two commands puts a device on the address. Run both and the second to bind finds the
address taken: the console tool then starts its device without its wire and says so on its
standard output, and the example prints that it cannot listen and ends:

```
cd rust/board && cargo host-run -p specte-device --example loopback -- regtest --usb=127.0.0.1:8789
python3 rust/board/tools/loopback_console.py --usb 127.0.0.1:8789    # prints socket://… and usb=127.0.0.1:8789
```

The device answers a key only once it is unlocked, with a PIN set or entered and a key on it;
until then it answers `ACK\r\nerror: Device is locked\r\n` to everything but an empty command.
With the console tool every connection to `socket://…` gets a device of its own, and the wire
is the first device's: it comes up with the first connection to the console and again after
that device starts over (a `!wipe`, a `!reset`).

A wallet on a computer reaches the device through a serial port. `socat` makes one, a
pseudo-terminal in a temporary directory bridged to the port of the loopback, and the legacy's
own client (`hwidevice.py` in the tree of the legacy, which needs `pyserial` and the `hwi`
package of PyPI for `hwilib`) speaks to the port as it speaks to a board through a cable:

```
D=$(mktemp -d) && export D
socat -d -d pty,raw,echo=0,link=$D/specter-usb tcp:127.0.0.1:8789
```

```python
import importlib.util, os
spec = importlib.util.spec_from_file_location("hwidevice", "<the tree of the legacy>/hwidevice.py")
hwidevice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hwidevice)
wallet = hwidevice.SpecterClient(os.environ["D"] + "/specter-usb")
print(wallet.get_master_fingerprint().hex())     # 73c5da0a for the test mnemonic of the stories
```

A pseudo-terminal is not a USB device, so the client's `enumerate()` does not list it: the
path is given, as a wallet of a computer lets its user name a port. Where the port shares a
network namespace with the legacy simulator, 8789 is the simulator's: the port takes 8790,
which the client looks at too. One connection is served at a time, as the legacy's client
connects (one per query). On the board the firmware has no USB device stack yet: its console
is the serial line of the bench, and the wire on the board's USB connector is a unit that
needs the bench.

## Traps

- The linker is not told to use `link.x` unless someone says so. Without it the link
  "succeeds" with a warning about a missing `_start`, and the image has no vector
  table and no code. `.cargo/config.toml` passes it.
- `embassy-futures` has no `select!` macro. `embassy_futures::select::select` takes the two
  futures and answers with an `Either`; the firmware's loop is written that way.
- `Model::new` needs `std`. On the board, and in the tests of `specte-device`, the model is
  built with `Model::with_clock`, which takes the clock to use.
- In a crate without `std` nothing from `alloc` is in the prelude: `format!`, `vec`, `Box`,
  `String` and `ToString` are each an import away (`use alloc::string::ToString;` and so on).
- The console's driver (`BufferedUartTx` of embassy-stm32 0.6) takes a buffer only as long
  as its ring buffer and refuses a longer one with `BufferTooLong`; and a write that does
  not fit the room left waits without registering a waker, so it moves on only when
  something else wakes the task. The firmware writes every line in pieces that fit and
  waits for each (`Console::text`); a part line of a framebuffer dump is longer than the
  ring buffer. This showed on the board only: the loopback writes to a pipe.
- `st-flash` 1.8 writes a raw image, not the sections of an ELF: `arm-none-eabi-objcopy -O
  binary`, then `st-flash write image.bin 0x08000000`. And once OpenOCD has been used,
  `st-flash` can leave the core parked at the reset vector: `reset run` from OpenOCD starts
  it.
- OpenOCD's write leaves `DEMCR` as it found it: `openocd -f interface/stlink.cfg
  -c 'transport select hla_swd' -f target/stm32f4x.cfg -c 'program image.bin 0x08000000
  verify reset exit'` wrote, verified and reset, `DEMCR` read `0x01000000` before it and
  after it, and the board came up on its own reset with no reset by the debugger: fifteen
  writes of 2026-12-09, one after the other, on the bench host. One thing it does set: the
  target's configuration (`target/stm32f4x.cfg`, at every connect) sets the three low-power
  bits of `DBGMCU_CR` (`0xE0042004` reads `0x7`), which keep the clocks on in the low-power
  modes for a debugger and stay over a reset. The firmware only sleeps (`wfi`), it does not
  stop or stand by, and the journeys pass as before. Since #86 the worker puts the register
  back: after a write OpenOCD made and the boot, the debugger reads it, writes its reset
  value (`0x0`, RM0090) and reads it again, and the report has the two readings
  (`dbgmcu_cr`). That writing ran on the board on 2026-12-09, at the owner's word, as the
  batch alone on a board that was up: the register read `0x7` (what the connect of OpenOCD at
  the write of 11:05 UTC set, kept over the reset that ended that run) and `0x0` after it, and
  the board was as before, not reset (#86). A whole run with `--writer openocd` put the key on
  its report the same evening, on a board found at `0x0`: `0x7` before, `0x0` after, one write,
  and the board up on its own reset (`write-run.board.json`). The twelve journeys then ran on
  that board with the register at `0x0`: twelve of twelve (`journeys-run.journey.json`).
  With the bits clear, no debugger reaches the board while it idles: measured the same day
  with the register at `0x0` and the board up. `st-flash read` failed five times, in about a
  second each ("Failed to connect to target"; in a run of the worker it got as far as "Failed
  to halt the core"), and read the whole flash in 21 s while the board was busy sending a
  dump of its panel. OpenOCD's plain connect said "target stm32f4x.cpu examination failed".
  `st-util` and `gdb-multiarch` halted it once in two. Under reset (`reset_config srst_only
  srst_nogate connect_assert_srst`) OpenOCD connected in half a second. So the worker reaches
  the board under reset before `st-flash` reads (`reach_the_board`), which resets the board,
  and the register reads `0x7` at the put-back whoever set it. Both files are next to the
  experiment of #86 under `docs/research/experiments/2026-12-09-dbgmcu-cr-on-the-board/`.
- The journeys need `cryptography` and `mnemonic`, and `requirements.txt` named neither until
  2026-12-09 (#121). A `.venv` made from it brought the board up and wrote it, then stopped in
  the first journey on the host (`ModuleNotFoundError: No module named 'cryptography'`), after
  the seat was given back: the write was done and the journeys were not. The file names both
  now, and the worker stops before it takes the seat when its Python has no `cryptography`
  (#113). `rust/board/tools/test_requirements.py` holds the file against what the tools
  import. The runs on the board so far used the system `python3`, which has both; none has
  used a `.venv` made from the file.
- The image is not independent of where it is built. It carries absolute paths: 9 of the
  checkout (the files of `specte-crypto`, `specte-model` and `specte-wallet`, which the
  board's workspace names by a path outside its root, in the panic locations) and 1 of the
  target directory (`embassy-stm32`'s generated code). The same commit (`66d823a`,
  `opt-level = "s"`) built three times on one host: 1,585,924 bytes in the checkout
  `specte-rs-mission-hw`, 1,585,844 in `specte-rs-mission` (a shorter path), and 1,585,932
  in a target directory with a longer name. So the `image.crc32` of `!identity` names a
  build, not a commit: a manifest (`tools/firmware.py`) is good for the file it was made
  from, and the figures of the flash are a build's.
  So it is still for a plain build. Built at fixed paths in a mount namespace (the checkout
  at `/src`, the home of cargo at `/cargo`, the build directory at `/target`, the toolchain
  at `/rustc`; `in-the-box.sh` in `docs/research/experiments/2026-12-09-reproducible-image/`,
  the record of the experiment beside it), three builds of `4ed61c7` from two checkouts,
  three build directories and two homes of cargo gave the same bytes, the ELF and the image
  both. One host, and as root, so far. The first image built that way ran on the board the
  same evening: `9beb203`, twelve of twelve journeys (#113).
  `rust/board/tools/build_image.py` is that build for any checkout, with the toolchain of
  `rust-toolchain.toml`. On `9beb203` (the image in the box) it gave `b2ec4c83…` from both
  hosts of the lab on 2026-12-09: ai-legion as root, in the namespace and in the container,
  and ai-legion-small as a user without privileges, in the container; the ELF was the same
  everywhere (`1453d80a…`, 13,251,644 bytes). Four things were learnt on the way. (1) The
  home of cargo of the record's box was reached through two links, and rustc names the
  directory it runs in by the path behind a link: its ELF carried `$HOME/.cargo/registry/…`
  in 34 places (`DW_AT_comp_dir`), so it was the same on one host only; the tool binds it.
  (2) The sources of the standard library (`rust-src`) are an input of the image: with them
  the panic locations of code of the standard library name the files on disk, without them
  the path of the build of the toolchain, and the image of `9beb203` is another one
  (`0d99727b…`, 160 bytes more). (3) The build script of embassy-stm32 runs `rustfmt` on the
  code it generates when it finds it: a toolchain without rustfmt gives another image of
  `9beb203` (`4165034c…`, 59 bytes apart, panic locations). For (2) and (3) the pin names
  the components, the box sees of the toolchain only what the pin names, and the tool refuses
  a toolchain that lacks one. (4) The container carries the headers of newlib
  (`libnewlib-arm-none-eabi`): without them the image of `9beb203` was the same and the ELF
  another (the line tables of the C object of secp256k1). The record has the four in a note
  at its end.
- The CRC unit of the chip (`DR` at `0x40023000`, `CR` at `0x40023008`) loses a word written
  to `DR` in the first cycle or two after the write that resets it (`CR` bit 0): the unit
  then says the CRC of the words after the first. On this board at 180 MHz, with the clock of
  `APB1` at a quarter of it, the word is lost at most phases of that clock when it follows
  the reset write at once or after one instruction, and kept when two or more instructions
  separate the two; a read of `DR` between the reset and the word does not help; a `dsb`
  after the reset does (the experiment of 2026-12-09, report 5). Which it is is decided by
  the code the compiler makes: the wallet firmware of `66d823a` built at `opt-level = 2`
  fails the check of the unit at every boot (`image_unit: FAIL`, and `image` an error
  without a figure) where the same source at `"s"` passes. So `digest` puts a barrier after every reset (`start_over`), and the check
  stays in the boot report. The forum of the vendor has the same for an STM32F407 ("CRC data
  ignored after CRC reset", 2017: one `nop` is not enough, two are, and the reference manual
  names no time to wait). It is seen on the board only: the loopback has no unit.

## Status

Run on the board (STM32F469I-DISCO, the place `f469-specter-film`), with and without the
wallet. The record is in `docs/research/experiments/2026-12-07-hardware-hil/`, files
`rust-board-*.md`.

- Without the wallet: report 3, `rust-board-03-on-the-board.md`: 97 stories, 92 pass, 5
  skipped on an SD card, 0 fail.
- With the real wallet: report 4, `rust-board-04-wallet-on-the-board.md`. The board recovers
  the test vector of BIP-84, signs a transaction that a private Bitcoin Core node builds from
  its master public key, and Core mines what it signed; a wallet of the standard account is
  registered with Core and with the device from the host, and the device signs for it; it
  makes keys from the entropy of the chip, and the words on the panel are the words of the
  key. On the image this branch built before `main` was merged in (`db17eaf`), the recorded
  suite is 38 stories, 35 pass, 3 skipped, 0 fail, and the edges suite 59 stories, 57 pass,
  2 skipped, 0 fail; that image was driven for an hour in a row, fifteen runs, without a
  fault of its own. `!identity` says of the image what `tools/firmware.py` says of the
  file. Every request of the host's table is sent and judged (`tools/commands.py`); on the
  loopback with the real wallet, at the head, every check passes: `showaddr` and
  `verify_address` answer as the legacy does, three entries are not in this build
  (`set_mnemonic`, `addasset`, `dumpassets`), the `backup` request of the legacy is taken
  and the bare word `backup` is refused.
  On the board, with the image of the merged head (`opt-level = "s"`, 1,584,852 bytes,
  written once): the six journeys of the brief pass whole, `generate` included, the two
  probes pass, and every check of the table passes.
- On the image of the merged `main` (`66d823a`, `opt-level = "s"`, 1,585,924 bytes, written
  by OpenOCD): report 5, `rust-board-05-main-on-the-board.md`. The twelve journeys of
  `tools/journey.py` in one run, sixteen times: eleven pass (`identity` included: 24 words
  recovered, a custom derivation judged, the device locked and refusing), and `passphrase`
  says `KNOWN FAIL` every time (defect 5 below); the recorded suite is 38 stories, 35 pass,
  3 skipped, 0 fail, and the edges suite 59 stories, 57 pass, 2 skipped, 0 fail; every check
  of the host's table passes. The same journeys pass on the same source built at `"z"`, and
  at `opt-level = 2` and at `"s"` with the fix of the CRC unit; at `2` without it the board
  refuses itself at boot (Traps).
- Defects of the port, seen on the board and on the loopback, for the wallet stack lane:
  `Lock device` did not lock (the key was answered and a transaction was signed after one
  tap); the export on the panel showed the test vector's key, whatever the key and the
  derivation; "Enter custom derivation" is a stub; the `backup` request of the legacy
  (`bip39:` and a phrase) was not taken, and the bare word `backup`, which the legacy
  refuses, showed the test mnemonic whatever the key held. #40 on `main` took the first, the
  second and the fourth: `tools/journey.py --probe session`, `--probe export-more`, the
  `generate` journey and the `backup` rows of `tools/commands.py` say PASS where they said
  FAIL; the two probes stay as the regression journeys of what was fixed. #42 took the
  third (`--probe derivation`). The fifth was on this image: a passphrase entered in the
  settings did not change the key (the legacy derives the key again from its words with
  the passphrase, `set_mnemonic(password=..)`), so the fingerprint stayed that of the words
  alone, and `--probe passphrase` said `KNOWN FAIL`. #51 takes it on `main`: the probe
  passes on the loopback, and judges too that the key of the words alone is answered again
  with no passphrase typed.

- With the key on a Satochip in the slot of the shield (report 6,
  `rust-board-06-satochip-on-the-board.md`): the ten journeys of `tools/satochip_journey.py`
  in one run on the board, 37 checks of 37, and the signature again in two runs of their own
  after restarts of the board; the card set up from the host through the console of the
  board (the feature `card-relay`).

Not done on the board: a tap on the panel by a hand, and the hold of Confirm that presses
the screens that sign (#535), a photograph of it, the SD card, mainnet. A phrase of 24 words is recovered (`words24`), and a passphrase is entered and
judged: the key does not change on this image (defect 5, taken by #51 on `main`: not run on
the board since). The device keeps no key and no PIN over a power
cycle: every boot asks for the words again (the wallets the host brought and the label are
kept on the card since #345). The wallet firmware of `main` links at `opt-level = "s"` and
at `2`, not at `3` (Build and test); `"s"` is the board's profile since 2026-12-09: the
owner's decision (#45).
