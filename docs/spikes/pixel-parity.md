# Spike: pixel parity of text (legacy LVGL 6 vs a re-implementation)

Question: can a Rust renderer be pixel-identical to the legacy firmware, or do we
need to link the legacy LVGL 6 C code into the Rust firmware?

Method: `tools/spikes/font_probe.py` parses a legacy font file
(`lv_font_fmt_txt`, 4 bpp, kerning pairs), re-implements the exact glyph
algorithm, renders a string and searches the best (x, y) offset in a real
480x800 screenshot of the legacy unix simulator (`tests/baselines/legacy_sim/`).
Output: number of pixels that differ.

## Result (legacy commit 8eab8c3, main menu screenshot 05_main_menu.png)

| string | font | result |
|---|---|---|
| "What do you want to do?" (title) | Roboto 28, white on #192432 | 0 pixels differ (9548 px) |
| "Deterministic derivation (BIP-85)" (button label) | Roboto 22, #EEEEEE on #506072 | 0 pixels differ (9184 px) |
| "APPLICATIONS" (section header) | Roboto 16 | 13.6 % differ: color not yet identified |
| "Wallets" (first button label) | Roboto 22 | 9.8 % differ: style of the first button not yet identified |
| same title rendered with Roboto 22 or 16 | - | 33 % differ (the probe discriminates fonts) |

Two strings render pixel-identical; the two open cases are color/style
questions, not glyph questions.

## The algorithm that matches (all from the legacy sources)

- Glyph data: continuous bit stream, `box_w * 4` bits per row, MSB first,
  rows top to bottom (`lv_draw_basic.c` `lv_draw_letter`).
- Opacity: `bpp4_opa_table = {0, 17, 34, ..., 255}`; `opa > 254` draws the solid
  color, `opa < 2` draws nothing.
- Blend: `(fg * opa + bg * (255 - opa)) >> 8`, no rounding (`lv_color_mix`).
- Advance: `(adv_w + ((kern * 16) >> 4) + 8) >> 4` with per-pair kerning
  (`get_kern_value`, `lv_font_fmt_txt.c:93`).
- Position: `y = line_top + (line_height - base_line) - box_h - ofs_y`,
  `x = pen + ofs_x`.
- Environment: LVGL 6.0, `LV_COLOR_DEPTH 32`, antialias on, 480x800.

## Consequences for specte-rs

1. Text can be pixel-exact in pure Rust with the legacy bitmap tables (Roboto
   12/16/22/28 and Roboto Mono 12/16/22/28 from `f469-disco/usermods/udisplay_f469/`),
   no LVGL linkage required for glyphs.
2. The remaining pixel work is widget rasterization: rounded rectangles,
   lines, opacity, and label wrapping (`lv_txt` line breaking), each to be
   pinned by the same probe method against full-screen baselines.
3. Decision: re-implement (embedded-graphics or a small custom rasterizer) and
   gate on pixel diff; linking LVGL 6 is the fallback if a widget cannot be
   matched.

## Open items

- Identify the header color and the first-button style (sample the exact
  colors from the trace, `gui.trace` style fields).
- Roboto Mono files use a different descriptor layout (no kern table); extend
  the parser.
- Device vs simulator: the device renders at the same color depth through DSI;
  confirm with one hardware screenshot when `target=serial` exists.
- Font licensing: LVGL MIT, Roboto Apache-2.0, specter-diy MIT: record in
  LICENSES.md before publishing.
