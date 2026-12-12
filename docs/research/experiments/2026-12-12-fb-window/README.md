# Desktop framebuffer window (`examples/window.rs`)

Evidence for #279 (slice 2, first half): a desktop window that displays the 480x800 ARGB8888
framebuffer drawn by `specte-render` for the real `specte_device::Session`, and feeds mouse
clicks and drags into `Session::touch`.

## Library choice

- **`minifb` 0.28** (MIT / Apache-2.0) added as a `[dev-dependencies]` of `rust/board/device`:
  never linked into the STM32F469 firmware (`specte-board`).
- Built in 8.8 s in a scratch spike under `/tmp/opencode/fb-window/spike-minifb`, loads X11 via
  `dlopen` (no C header packages needed), and opens cleanly under Xvfb.
- Chosen over keeping Slint as a shell because Slint lives in the parent workspace (`rust/`),
  pulls in a full GUI toolkit, and is unnecessary for blitting a raw `u32` framebuffer and
  reading mouse coordinates.

## Touch seam

Mouse button state and coordinates (mapped via `window_to_panel(x, y, scale)`) are fed into
`Session::touch(&mut pointer, &mut slide, reading, &mut out)` using `Pointer::new(MOVE_PX)`
and `Slide::new()`, the same seam used by `rust/board/firmware/src/main.rs`.

## Artifacts

- `frames/frame-0000.png` .. `frames/frame-0003.png`: unedited 480x800 PNGs dumped by
  `window regtest --scale 2 --dump ...` during the PIN -> confirm PIN -> main menu journey.
- `loopback-menu.png`: 480x800 PNG decoded from `!fb` on `loopback` via `rust/board/tools/fb.py`
  for the same main menu state.
- `console.log`: the console input and JSON event lines corresponding to the dumped frames.
- `result.json`: SHA-256 digests and pixel-for-pixel comparison (`pixel_for_pixel_equal: true`).

## Independent tests

- `cargo host-test -p specte-device --example window`: unit tests for `window_to_panel` and
  `copy_panel_to_window` across scales 1, 2, 4.
- `.venv/bin/python rust/board/tools/test_fb_window.py -v`:
  - `test_dumped_png_matches_loopback_fb_pixel_for_pixel`: passes (480x800 RGB bytes identical).
  - `test_xdotool_click_reaches_touch_seam`: passes (`xdotool` click produces `pointer` `down`
    and `up` with `tap: true` on the console).
- Guard tests: `test_loopback_console.py` (10/10) and `test_loopback_line.py` (3/3) pass.
- Firmware check: `cargo check --locked -p specte-board` and
  `cargo check --locked -p specte-board --features wallet` both pass.
