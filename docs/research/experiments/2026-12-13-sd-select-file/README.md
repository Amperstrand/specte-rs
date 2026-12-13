# The panel draws the files of the card in `Select a file` (#341)

Date: 2026-12-13. Lane `sd-select-file`, branch `model/sd-select-file`, from `origin/main`
`6b9cdfa`, merged with `ac92a26` and `3bcef92` on the way (the head of the code: `53d2177`). By
hand, from the session; this lane did not run `tools/gate.sh`. Nothing ran on a board.

## What the issue showed

`Select a file` (`sd.select_file`) drew the title, the three headers and `Cancel`, and no name
of a file, on a card that holds one (the frame of `docs/images/sd-list.png` before this unit:
`before/`). The device had the button: the console lists `sparrow.psbt`, and a click on that
name opens the review (the journey `sd-host` passes on `main`). And a header of a kind without a
file was cut: `.TXT FILES`, where the legacy shows `.TXT FILES - No files`
(`select_file`, src/hosts/sd.py:91-92), uppercased by the port.

## Why

Two walks of the entries of a menu disagreed, in `rust/model/src/lib.rs`:

- `buttons_of` and `labels_of` (what the device has and what the snapshot lists) knew the files
  of the card, through `Model::files_section` and `card_buttons` (`rust/model/src/sdhost.rs`).
- `widgets_of` (what the panel draws) walked the entries on its own and knew one repeated entry,
  `key files`. Any other fell to the rule for an entry without a label: a spacer of 40 px and
  no button.
- For the title of a section, `widgets_of` templated `section` alone; `labels_of` drew the line
  `card_section_empty_line` makes (`<section> - No files`) where the section has no file.

## What changes

`Model::menu_rows`: one walk of the entries of a menu, giving the rows of the menu: a section
(its title, or the line that says it has no file), a button, or a spacer. `buttons_of`,
`labels_of` and `widgets_of` read the same rows, so the panel draws what the device has and the
snapshot says, for every menu. Nothing changes under `spec/`, in the renderer
(`rust/board/render`: it draws the view model it is given, and the cut was not made there), in
the wallet or in the crypto. No constant of the layout moved: a row is drawn where it was drawn
before, and a file takes the row its header had left empty.

Seen on the way: an entry with neither a label nor a `repeat` was a button of an empty text in
`buttons_of` and a spacer on the panel. It is a spacer in both now. No menu of the spec has one.

## The tests

Written before the change, on `6b9cdfa`, red there:

- `rust/model/tests/sdhost.rs`, `the_view_model_draws_every_file_button_and_every_header_whole`:
  a card with one `.psbt`, one `.txt` and a file of a kind the legacy does not list; the view
  model holds the title and the three headers whole, and they are the labels of the snapshot;
  one button per file with the name of the snapshot, under the header of its kind, in order down
  the screen; `Cancel` at the foot (y = 700). Then a card of one `.psbt` (two headers say
  `- NO FILES`) and a name longer than the legacy's cut.
- `rust/model/src/tests/menus.rs`,
  `repeated_wallet_menu_items_draw_buttons_from_the_snapshot`: the same rule on another menu,
  `wallets.list`, with three wallets in the variables: one button per wallet, the last `Back`.
- `rust/board/render/tests/screens.rs`,
  `sd_select_file_draws_file_buttons_and_full_empty_section_header`: the pixels. For
  `sparrow.psbt`, `fingerprint.txt` and `Cancel`, the fill of a button and its text are in the
  box of the button; the header `.JSON FILES - NO FILES` is drawn over more than 180 px.

| | `lib.rs` of `6b9cdfa` | the head `97bb919` |
|---|---|---|
| model, `sdhost.rs` | `FAILED`: `left: ["Select a file", ".PSBT FILES", ".TXT FILES", ".JSON FILES"]` / `right: [..., ".JSON FILES - NO FILES"]` | `ok` |
| model, `menus.rs` | `FAILED`: `left: ["Back"]` / `right: ["Default", "Savings", "Watched (watch-only)", "Back"]` | `ok` |
| panel, `screens.rs` | `FAILED`: `missing button sparrow.psbt` | `ok` |

Logs: `tests-model-before.log`, `tests-render-before.log`.

**The mutant.** At the head, the loop of `widgets_of` of `6b9cdfa` put back (the walk that knows
`key files` alone), everything else of the fix kept: the three tests fail again
(`tests-model-mutant.log`, `tests-render-mutant.log`), and the frame of the three-file card is
the frame of `main`, byte for byte (`mutant/`).

## The frames

480 x 800, read from the loopback with the real wallet: a card image in the slot
(`rust/board/tools/sdcard.py make` and `put`), the PIN set, the test vector recovered, `Open SD
card file`. The frames of `after/` were read by the functions of `rust/board/tools/fb.py`
(`framebuffer`, `decode`, `to_image`) from a scratch driver of the lane that is not kept; those
of `before/` by `fb.py` itself over `loopback_console.py`. The device was started over for each
frame, and each card image was made before its frame. Not edited.

| frame | the card | what is seen |
|---|---|---|
| `before/before-sparrow.png` (`6b9cdfa`) | `sparrow.psbt` | the title; `.PSBT FILES`, `.TXT FILES`, `.JSON FILES`, each cut before ` - NO FILES`; under each the space of a button, empty; `Cancel` |
| `before/before-three-files.png` (`6b9cdfa`) | `sparrow.psbt`, `fingerprint.txt`, `notes.md` | the same picture: the same file as the one before, to the byte |
| `mutant/mutant-three-files.png` | the same card, the mutant at the head | the picture of `main` |
| `after/after-sparrow.png` | `sparrow.psbt` | `.PSBT FILES` over the button `sparrow.psbt`; `.TXT FILES - NO FILES`; `.JSON FILES - NO FILES`; `Cancel` |
| `after/after-three-files.png` | `sparrow.psbt`, `fingerprint.txt`, `notes.md` | `.PSBT FILES` over `sparrow.psbt`; `.TXT FILES` over `fingerprint.txt`; `.JSON FILES - NO FILES`; `Cancel`. `notes.md` is not listed: the legacy lists three kinds |
| `after/after-sparrow-card.png` | `sparrow.psbt`, `73c5da0a-84h-1h-0h.txt`, `specter-diy-73c5da0a-0-all.txt` | `.PSBT FILES` over `sparrow.psbt`; `.TXT FILES` over the two `.txt`; `.JSON FILES - NO FILES`; `Cancel` |

The sha256 of each framebuffer (`screens.jsonl` holds them with the labels and the buttons the
console reports): `d0cafe76…` before and under the mutant; `e2363ecc…`, `7e22a6d9…` and
`f0119f66…` after. The first two frames of `after/` are those the fix gave before and after the
merge of `ac92a26`: the same bytes.

In the card of the last frame, `sparrow.psbt` and `73c5da0a-84h-1h-0h.txt` are the bytes of the
card of `docs/research/experiments/2026-12-12-sparrow-card/card/`; the third file is a few bytes
under the name the device gives its second file, for the name alone. That frame is
`docs/images/sd-list.png` since this unit.

`screens.jsonl` also says what a click on a file did on each card: `sparrow.psbt` opens the
review (`transaction`, `Inputs:`), `fingerprint.txt` the prompt `Success!`.

## On the head, by hand

The logs in this directory are of the run at `53d2177`, after the merge of `3bcef92` (#369: the
tests of `Session` moved to files of their own; nothing of the model, of the renderer or of the
example changed). The same checks gave the same results at `97bb919`, before that merge, and the
frame of the three-file card read again at `53d2177` is `after/after-three-files.png`, to the
byte.

| check | result |
|---|---|
| `cargo test -p specte-model --locked --no-fail-fast` in `rust/` | exit 0: 294 tests in 15 targets, none failed (`tests-model-after.log`) |
| `cargo host-test --locked --no-fail-fast` in `rust/board/` | exit 0: 260 tests, none failed (`tests-board-after.log`) |
| `cargo check -q --locked -p specte-board --target thumbv7em-none-eabihf`, without and with `--features wallet` | exit 0, both |
| `rust/board/tools/test_sdhost.py` | 9 tests ok (`test-sdhost-after.log`) |
| `rust/board/tools/test_sdcard.py` | 11 tests ok (`test-sdcard-after.log`) |
| `rust/board/tools/journey.py --loopback --real --probe sd-host` | pass, 16 of 16 checks; its list is the one the legacy makes of the card, and its buttons `sparrow.psbt`, `fingerprint.txt`, `Cancel` (`journey-sd-host/`) |
| `rust/board/tools/journey.py --loopback --real --card` | every journey passes; `power-cycle` is the known fail of the port (30 of 31 checks, `CAP.storage`, #338), as on `main` |
| `tools/regen.py --check`, `tools/obligations.py --check` | exit 0 after `tools/obligations.py --write` wrote the ledger again: the change moved lines of `rust/model/src/lib.rs` that the ledger cites; no obligation closed, none added |

## Not done here

Seen and left alone, a question of the spec (D1), not of this unit: the compiler folds the
entry `specterdiy<hexid>.<name> files on the SD card` of `storage.select_file` into `wallets`
(`rust/model/src/sdhost.rs:240` says where), so with that keystore the device lists the wallets
under `SD card`. The panel drew a gap there and draws those buttons now, as for any menu.
`SDKeyStore` is read in the `when` of three entries of that menu and set nowhere in the compiled
spec: no story reaches it.

- The size of the image of the firmware was not measured: the firmware was checked for its
  target, not built for size.
- The journey `sd-host` judges the list by the console (labels and buttons), not by pixels; the
  pixels are the frames above and the test of the panel.
- Nothing ran on a board.
