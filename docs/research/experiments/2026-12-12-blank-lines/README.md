# Message and note labels keep their blank lines

## Root causes

1. `rust/model/src/lib.rs`: `push_label` ran `plain()`, which collapses all whitespace including `\n`, instead of `plain_lines()` (which titles already used). Messages and notes with line breaks or blank lines (e.g. `prompt.sd_saved`, `alert.mnemonic_saved`, `alert.xpub_saved`, `alert.wallet_saved`, `prompt.card_delete`, `alert.sd_no_files`, `input.passphrase`) were flattened onto a single paragraph.
2. `rust/sim/ui/app.slint`: the `Text` inside `for l in labels: Rectangle` set `width: parent.width` with implicit height and no explicit `y: 0`. In Slint, an element with implicit height and no `y` is centered vertically in its parent (`y = (parent.height - self.height) / 2`). Message boxes in `alert`, `prompt`, `progress`, and `qr_alert` have `h = 0`, so multi-line messages shifted upward by half their height and overlapped the title. Setting `x: 0; y: 0;` anchors label text to the top of its box, matching `vertical-alignment: TextVerticalAlignment.top` and `rust/board/render/src/draw.rs` (`VAlign::Top`).

## Measured vertical bands (`prompt.sd_saved`)

State `prompt.sd_saved`, `file = "sparrow.signed.73c5da0a.psbt"`, message `"\n\nProcessed request is saved to\n\n{{file}}\n\nShow as QR code?"` (box `[20, 60, 440, 0]`):

| Renderer | Title y-band | Message y-bands | Pitch | File |
|---|---|---|---|---|
| `legacy_sim` (LVGL) | `(23, 44)` | `(125, 146), (177, 198), (229, 247)` | 52 px | `legacy.png` |
| Board renderer (before) | `(27, 39)` | `(64, 80), (88, 104), (112, 124)` | 24 px | `before.png` |
| Board renderer (after) | `(27, 39)` | `(112, 128), (160, 176), (208, 221)` | 48 px | `after.png` |
| Slint simulator (after) | `(29, 50)` | `(125, 147), (185, 207), (245, 265)` | 60 px | `slint-after.png` |

- `compare.png`: top 320 px of all four side by side.
- `slint-alerts.png`: A/B captures (`legacy_sim` vs `rust_sim`) of `crawl.020` step 7 (`alert.xpub_saved`) and `crawl.013` step 9 (`alert.wallet_saved`) after the Slint fix.

## Verification

- `cargo test --quiet -p specte-model -p specte-sim`: all passing, including new model test `view_model_tests::message_and_note_labels_keep_their_blank_lines`, updated `rust/model/tests/storage.rs` (`expected_drawn`), and new Slint pixel-band assertions in `rust/sim/src/render.rs`.
- `cd rust/board && cargo host-test --quiet`: all passing, including new `text::tests` blank-line cases and `screens::a_message_keeps_its_blank_lines_as_the_legacy_draws_them`.
- `journey.py --loopback --real --card`: 14/14 pass; `--probe slide`: pass.
- Firmware `.text` + `.rodata` size (`arm-none-eabi-size`): unchanged (588,440 B base; 1,426,372 B `--features wallet`).
- `tools/ab_report.py`: `crawl.020`, `crawl.013`, `qr.xpub_native_segwit` OK on `legacy_sim` and `rust_sim`.
- `tools/regen.py --check`: pass.

## Separate observations (not changed here)

- `xpubs.menu_more` has button labels containing `\n` (e.g. `"Single Native Segwit\nm/84h/1h/0h"`). Legacy renders two-line buttons; both port renderers currently flatten button labels with `plain()` and draw single-line buttons.
- No story in `spec/stories/` reaches `prompt.sd_saved` (`port/obligations.json` already tracks it as unreached), and `rust/sim` has no SD backend.
