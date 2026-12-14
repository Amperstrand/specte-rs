# 2026-12-14: the loopback keeps its keystore on an image of the flash (#384, slice S5 of #338)

Lane `model/keystore-flash`. The design is `docs/research/2026-12-13-keystore-at-rest.md`:
its tests C, D, E, K, L, N and R (section 3.2), taken at the level of the device, and its row
S5 (section 4). A change to the loopback example, to its tests and to the journey tool: no
file that judges is touched, and the firmware does not change.

## Question

Can the loopback run the keystore of the board (`FlashKeyStore` over the FAT volume of
sectors 2 to 4, behind `NorCache`: `rust/board/card/src/nor.rs`) from a file of the host, so
that a PIN set in one run is asked for at the next start; and, the power being lost at any
erase or program of a write, does what is left stay whole (as it was, or as a new device, or
a keystore that says it is corrupt and is wiped), never a half?

## What was built

- `--flash=<image>` on the loopback (`rust/board/device/examples/loopback/common.rs`): the
  image is a file of 96 KiB. Where there is none it is made erased (`FF` only) and the volume
  is made on it at the first start; where the file is there and is not that size, the example
  refuses it and leaves it as it is. The keystore is `FlashKeyStore` over `Fat` over
  `NorCache` over the file; the random bytes come from the host (`HostEntropy`, as the rest of
  the loopback). `!identity` says `"keystore": "flash"` with the image, `"absent"` without,
  and without it the device keeps `AbsentKeyStore`, as before.
- `--flash-fail=N`: the power is lost at the Nth erase or program (from 1), and nothing more is
  written. `0` is refused, and so is the number without an image.
- `rust/board/device/tests/loopback_keystore.rs`: nine tests behind the console of the device
  (`Session` over `Panel`, as the example builds it), each a row of the design:

  | the test | the row |
  |---|---|
  | `an_erased_flash_is_a_fresh_device_and_the_flags_say_what_keeps_the_pin` | R, and the flags |
  | `the_pin_set_before_is_the_one_asked_for_at_the_next_start` | what S5 is for |
  | `a_wrong_pin_spends_one_attempt_and_releases_nothing` | C |
  | `the_count_is_spent_before_the_pin_is_checked` | D |
  | `the_tenth_wrong_pin_takes_the_keystore_off` | E |
  | `the_wipe_of_the_user_takes_the_keystore_off_and_leaves_the_card` | K |
  | `a_power_cut_in_the_middle_of_a_write_leaves_the_keystore_whole` | L |
  | `no_byte_of_the_keystore_leaves_by_the_console_or_stays_in_the_memory` | N |
  | `the_image_of_the_flash_is_made_erased_and_never_written_over` | R, the image |

- `journey.py`: every loopback of a run is started on a flash of the run (`flash.img`, made
  erased at the start of the run, given last after the card, the wire and the source of
  codes). The PIN is typed once where the device keeps it and twice where it keeps none
  (`card_drives.enter_the_pin`). The journey `power-cycle` passes whole; `KNOWN` is empty.

## Method

- Each test makes its own image in a directory of its own, under the target directory, and
  starts a device on it through `build_device`, from the same arguments the example parses.
- A second keystore, on a copy of the image and with fixed random bytes, says what a cut left
  (`Erased`, `Fresh`, `Locked { left }`, `Corrupt`): `open()` of the keystore wipes what it
  finds corrupt, so it is never asked of the image itself.
- The injector: the number of erases and programs of the run without a cut is counted first;
  then the same run is made again with the power lost at each of them, and once more after
  the last. On what each leaves, a device is started again, and its first screen and the PIN
  it takes are held against the design.
- The filesystem is read from the host with the DOS tools (`fsck.fat`, `mtools`), never
  through the port. The memory of the process is read with `rust/crypto/tests/support/freed.rs`.
- Red before green: the tests alone do not build without the flags (they name `open_keystore`,
  `flash_ops` and the two fields of `DeviceArgs`). A mutant that hands the model
  `AbsentKeyStore` even with `--flash` fails 8 of the 9 at run time; the ninth proves the
  image and its refusals, and asks nothing of the keystore.

## Result

Read at `efad1b9`, on 2026-12-14, on the host of the lane (`heavy cargo host-test`, four
jobs). Nothing ran on a board.

| what ran | result |
|---|---|
| `cargo host-test -p specte-device --locked --test loopback_keystore` | 12 passed (9 of the file and 3 of `freed.rs`), 5.28 s |
| `cargo host-test -p specte-device --locked` (every suite of the crate) | every suite ok, 0 failed |
| the mutant (an absent keystore even with `--flash`) | 8 of 9 failed, as meant |
| `journey.py --loopback --real --probe power-cycle` | PASS, 4.371 s, 36 checks; the PIN typed once, the first screen `Enter your PIN code` |
| `journey.py --loopback --real --card` | PASS: 15 journeys, `power-cycle` among them (4.697 s), said "a defect the port had, taken by #384" |
| `journey.py --loopback --real` (no card) | PASS: 12 journeys |
| `test_power_cycle.py` | 33 OK |
| `test_sdcard.py`, `test_sdhost.py` | 11 OK, 9 OK |
| `test_animated_redraw.py` | 5 OK |
| `test_usb_sign.py`, `test_stepped_clock.py` | 22 OK, 2 OK |
| `test_scanner_sign.py` | 15 OK twice; one run in three failed `crypto: the_review_shows_the_addresses_of_the_outputs`, a read of the panel's pixels by `tesseract`, not of this change |

Before the change, on `main` at `d97ab6c`, the journey was said `KNOWN FAIL` for one check
(`the_pin_set_before_is_the_one_asked_for`: its entry in `KNOWN`, read there; the journey was
not run before the change on this lane).

## Said, not judged

Printed by the tests, at `efad1b9`. They are what the build does today, not what a test holds
it to.

- **Where the power is lost, all of it is lost about half the time.** The volume lives in one
  sector (32 KiB: the boot sector, the tables of the filesystem, the root directory and the
  data), so the erase of a write takes the whole keystore with it. A wrong PIN is 2 erases and
  programs: one stop leaves the keystore as it was, one erases it. A first PIN is 8: 4 stops
  erase, 1 leaves a fresh device (nothing set yet), 3 leave a PIN that opens the device, one
  of them with a count of 9 (the verify that ends `set_pin_unlocked` spends an attempt before
  it resets it; `rust/model/src/keystore.rs`). A change of PIN is 20: 10 erase, 10 leave a PIN
  that opens (7 by the old one, 2 by the new one, 1 wiped for the reason below). The wipe is
  16: 8 erase, 3 leave a fresh device, 3 leave a PIN that opens, 2 are corrupt and are wiped.
- **A PIN new with an `enc_secret` still old wipes the keystore** (one stop in 20 of the
  change): Q5 of the design. The device shows the critical alert, and the next start asks for
  a PIN to be chosen. It fails closed, and neither the old nor the new PIN opens it.
- **A wrong PIN is counted before it is looked at**, and its write is one sector: the stop
  after the write leaves a count of 9, the stops inside leave 10 or nothing.
- **After a wipe the bytes stay.** Where the tenth wrong PIN wipes the keystore, and where the
  user wipes it, the files are gone and the device is new, and the image still holds the device
  secret in clear and the sealed `enc_secret`: a file removed is a directory entry removed. The
  sectors are not erased until the board does it (slice S6). Once the device is new and has
  written its own secret, the old one is gone from the image (overwritten).
- **The memory after a start over.** With the needles armed after the device was up, and
  `start_over` made, no block the allocator then holds free holds the device secret, the
  `enc_secret`, or the `pin_secret` of either PIN (the test holds it). What it does not see:
  the blocks the new session took again, and those freed before the needles were armed (the
  first start, where the secret is made and written). The design expected the buffers of the
  filesystem to keep the secret in clear there; whether they do is not measured by this build.
- **The warning of attempts spent.** A start on a keystore with less than 10 attempts shows
  the warning of the legacy first (`Warning!`, `You only have N of 10 attempts`), and after it
  the right PIN lands on `menu.main`, where a start without the warning lands on `menu.init`:
  the pop under the stack the warning left empty. The model's; not of this slice.

## Findings for what follows

- The erase of the sectors at a wipe (`Board`, slice S6): until then a wiped keystore stays in
  the image in clear, as the legacy's does in its window.
- `!wipe` of the console starts the device over and does not erase the keystore: on the
  loopback the PIN set before is asked for again at the next start. The `Board` hook is S6.
- A cut inside the making of the volume leaves a file the DOS tools do not mount, and the
  device stands at its first PIN until the sectors are erased: the decision of S3 (read from
  the code, not run: no test puts a cut inside the format).
- The transient PIN that `Action::Pin` carries is dropped as it is, unwiped: S4's, to be taken
  with the zeroizing of the model's inputs.
- A key saved to the flash, loaded from it and signed is slice S7: no screen of the model
  reaches it from here, and the journey's step (c) check stays open.
