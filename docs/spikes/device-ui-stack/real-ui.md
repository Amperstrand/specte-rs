# specte-rs device spike, part 2: what the real `app.slint` costs as no_std firmware for the F469

Host-only spike, 2026-12-07, run by a subagent; rebuilt and re-measured from this location by the lane
that committed it (section 8). Everything reproducible lives in this folder,
`docs/spikes/device-ui-stack/` (called `S` below): the crate in `real-ui/`, the files it
shares with no other in `common/`, its helper scripts in `real-ui/tools/`, six logs in
`real-ui/logs/` and the rendered frames in `real-ui/frames/`. `toy-probe/`, `original-probe/`
and the scratch copy of `baseline-probe/` are not committed again: `slint-mcu-probe/` and
`baseline-probe/` in this folder are the same files. No hardware was touched.

## 1. Goal

Measure what the project's real Slint window (`rust/sim/ui/app.slint`: the data-driven
`DeviceWindow` with labels, buttons, switches, text areas, keypad keys, QR images, a spinner and
message boxes) costs in flash and static RAM when cross-compiled as `no_std` firmware for
`thumbv7em-none-eabihf` (STM32F469I-DISCO) with Slint `=1.15.1` and the features
`compat-1-2, unsafe-single-threaded, libm, renderer-software` - with every widget kind filled with
representative data so no widget code is optimised away - and prove on the host that the real
window draws.

## 2. Environment

| item | value |
|---|---|
| host | x86_64 Linux (`rustc` toolchain `stable-x86_64-unknown-linux-gnu`), `rustc 1.100.1`, `cargo 1.100.1`, 20 cores |
| target | `thumbv7em-none-eabihf`, installed; rustc links it with `rust-lld`; no crt or linker script shipped (the earlier spike's `link_probe.ld` + `.cargo/config.toml` are reused unchanged) |
| tools | binutils `readelf`, `arm-none-eabi-size`, `arm-none-eabi-nm`; Pillow 13.0.0 from the project venv for PPM -> PNG |
| pins | `slint`/`slint-build`/`i-slint-core`/`i-slint-renderer-software` 1.15.1 from the crates.io registry (Cargo.lock copied from the earlier spike) |
| release profile | the project's, copied verbatim: `opt-level = "z"`, `lto = true`, `codegen-units = 1`, `panic = "abort"` |
| CARGO_TARGET_DIR | a scratch build directory outside the repository |

## 3. What was built

```
S/
  Cargo.toml, Cargo.lock, link_probe.ld, .cargo/config.toml   copied from docs/spikes/device-ui-stack (the earlier spike)
  slint-mcu-probe/, baseline-probe/   the first spike's probe and baseline (committed before; called toy-probe here)
  real-ui/
    Cargo.toml               slint = { version = "=1.15.1", default-features = false,
                                        features = ["compat-1-2", "unsafe-single-threaded", "libm", "renderer-software"] }
                             features: v1, v2, v3, sparse, as-is (window variants), host-std = ["slint/std"] (host only)
    build.rs                  slint_build::compile_with_config(<ui file>, CompilerConfiguration::new()
                               .embed_resources(EmbedForSoftwareRenderer)); no style set (app.slint uses primitives only);
                               emits the cfgs window_has_<kind>, window_has_path, fill_sparse
    ui/app.slint              VERBATIM copy of rust/sim/ui/app.slint (sha256 2778332b...aa47b, 205 lines, identical on main
                               and on the spike branch)
    ui/app-nopath.slint       generated: app.slint minus its two `Path { ... }` elements (see 4.A) - the file the target build uses
    ui/v1.slint, v2, v3       generated: reduced windows for the size attribution (tools/make_variants.py)
    src/main.rs               one crate, two builds: target (`app_main` super loop over six screens) and host (`host::run`)
  common/probe.rs             the no_std platform, `DeviceWindow` instantiation, one render pass (core + alloc only)
  common/fill.rs              the representative screens, built from the generated structs Lbl/Btn/Sw/Ta/PadKey/Qr/Spinner/Mbox
  common/mcu.rs               bare-metal scaffolding of the earlier probe, with a 4 MiB bump heap in .sdram (was 1 MiB)
  common/host.rs              host harness: PPM writer, pixel counts, pixel probes, heap report
  real-ui/tools/             make_variants.py, build_target.sh, analyze_elf.py
  real-ui/logs/              the build summary, the as-is error, the sizes, both host runs
  real-ui/frames/            the six screens without std, and the progress screen with std
```

### The data filled in (`common/fill.rs`)

Six screens, laid out with the boxes, colours and font sizes of `rust/model/spec.json`
(`theme.colors`, `theme.layout`, `theme.styles`, the `menu`, `pin`, `xpub`, `progress`,
`exit_dialog`, `mnemonic` templates), converted the way `rust/sim/src/render.rs::show` does
(one `VecModel` per kind, `Color::from_rgb_u8`, `Image::from_rgb8` for the QR). Representative,
not a recorded snapshot; the QR modules are a synthetic pattern (the real encoder is in the
model crate, which is not part of this build).

| screen | labels | buttons | switches | text areas | keys | QR | spinner | message box |
|---|---|---|---|---|---|---|---|---|
| menu | 4 (title 28 px centred, hint 16 px, two section headers) | 5 (440x70 at an 85 px pitch, Back at y=700) | | | | | | |
| pin | 3 | 2 (Next/Cancel pair 210x70) | | 1 ("●●●", 28 px, letter spacing 15) | 12 (3x4 of 160x120, one blank cell; delete key U+2715) | | | |
| xpub | 4 (incl. a 127-char xpub with word-wrap + char-wrap, three lines) | 3 | 2 (one ON with action "toggle", one OFF with no action) | | | 1 (card 320x320, radius 10, 29x29 modules at 8 px, quiet zone 4) | | |
| progress | 2 (wrapping message, title-style read-out) | 1 | | | | | 1 (box 140,150,200,200, width 20) | |
| exit_dialog | | 2 (No / Yes in the row under the box) | | | | | | 1 (40,275,400,250, overlay 0.5, two-line text) |
| mnemonic | 50 (24 words + 24 indices at opacity 0.4, title, hint) | 1 | | | | | | |

Both builds fill all kinds: the target loop shows the six screens in turn (so every repeater,
item and setter is referenced under LTO); the host harness renders each once.

## 4. Commands and results

All run from `S/docs/spikes/device-ui-stack` with a scratch `CARGO_TARGET_DIR`; the outputs that matter are in `real-ui/logs/`.

### A. The verbatim file does not compile without `std` (the `Path` element)

`cargo build --release --target thumbv7em-none-eabihf -p real-ui --features as-is` -> **exit 101**,
38 errors, first line (`logs/03_real_ui_as_is.log`):

```
error[E0433]: cannot find `Path` in `sp`
   --> S/target/thumbv7em-none-eabihf/release/build/real-ui/00dcd963780299a5/out/app.rs:3045:22
```

(34 x `cannot find Path in sp`, 2 x `PathData`, 2 x `cannot find type Path in module sp`; the same
happens on the host with the target features.) Cause, read from the pinned source:
`i-slint-core-1.15.1/items.rs` gates `mod path; pub use path::*;` on `#[cfg(feature = "std")]`,
the software renderer's `draw_path` exists only under `std` (`i-slint-renderer-software-1.15.1/lib.rs`,
`#[cfg(all(feature = "std", feature = "path"))]`), and `std` implies `path`. The compiler also warns
`Path element is not supported with the software renderer` whenever resources are embedded for the
software renderer (`i-slint-compiler-1.15.1/passes/compile_paths.rs`), on the host too. There is no
cargo feature that turns the `Path` item on without `std`: **the spinner of the real window cannot
exist in a Slint 1.15.1 `no_std` build.** All numbers below are therefore for
`ui/app-nopath.slint`: the verbatim file minus the two `Path { ... }` children of the spinner
repeater (`tools/make_variants.py`, 205 -> 195 lines; the spinner box, the `Spinner` struct and
the repeater stay, an arc draws nothing).

### B. Target builds (`tools/build_target.sh`, summary in `logs/00_target_builds_summary.txt`)

| # | command | exit | wall time |
|---|---|---|---|
| 01 | `cargo build --release --target thumbv7em-none-eabihf -p baseline-probe` | 0 | <1 s |
| 02 | `... -p toy-probe` | 0 | 8 s first, 1 s rebuilt |
| 03 | `... -p real-ui --features as-is` (verbatim app.slint) | **101** | <1 s (section A) |
| 04 | `... -p real-ui` (app.slint minus Path, every kind filled) | **0** | 10.5 s |
| 05 | `SLINT_FONT_SIZES=16,28 ... -p real-ui` | 0 | 10 s |
| 06 | `... -p real-ui --features v1` | 0 | 4 s |
| 07 | `... -p real-ui --features v2` | 0 | 4 s |
| 08 | `... -p real-ui --features v3` | 0 | 6 s |
| 09 | `... -p real-ui --features sparse` | 0 | 6 s |

Every ELF has `Entry point address: 0x8000081` (the `Reset` vector of `link_probe.ld`); the
`.ARM.attributes` and section tables were read back with `readelf -S -W` / `arm-none-eabi-size -A`
(`logs/03_sizes.txt`). The crate set compiled for the target is the earlier spike's 29 rlibs
(`libbitflags bytemuck cfg_if chrono const_field_offset critical_section derive_more euclid
field_offset integer_sqrt i_slint_backend_selector i_slint_common i_slint_core i_slint_renderer_software
libm memoffset num_traits once_cell pin_project pin_weak portable_atomic rgb scopeguard slab slint
stable_deref_trait strum unicode_segmentation vtable`): the real window adds no crate.

### C. Sizes (ELF, `opt-level = z`, LTO, 1 CGU, `panic = abort`)

| build | .vector_table | .text | .rodata | .data | .bss | **flash total** | .sdram |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline, no Slint (same session) | 128 | 96 | 0 | 0 | 8 | **224** | 1,816,576 |
| toy probe: 1 text + 1 touch button (same session) | 128 | 131,052 | 46,861 | 120 | 24 | **178,161** | 1,816,576 |
| **real UI, every kind filled (app.slint minus Path)** | 128 | **191,612** | **33,157** | **120** | **64** | **225,017** | 4,962,304 |
| real UI + `SLINT_FONT_SIZES=16,28` (the theme's sizes embedded) | 128 | 191,612 | 70,157 | 120 | 64 | **262,017** | 4,962,304 |
| v1: labels + buttons | 128 | 152,004 | 30,317 | 120 | 32 | **182,569** | 4,962,304 |
| v2: v1 + text area + keypad | 128 | 167,356 | 31,501 | 120 | 48 | **199,105** | 4,962,304 |
| v3: v2 + QR + spinner box + message box | 128 | 184,220 | 32,685 | 120 | 56 | **217,153** | 4,962,304 |
| sparse: full window, only labels + buttons filled | 128 | 189,532 | 32,773 | 120 | 64 | **222,553** | 4,962,304 |

flash total = .vector_table + .text + .rodata + .data (what lives in the 2 MiB flash); `.bss` +
`.data` = 184 B is the whole static SRAM use; `.sdram` is the probe's own choice (heap 1 MiB for
baseline/toy, 4 MiB for real-ui; plus the 768,000 B frame buffer) and not a Slint number.
The same-session toy numbers reproduce the earlier report within 8 B (.text 131,052 vs 131,044:
the crate name `toy-probe` is shorter than `slint-mcu-probe`).

Increments (`logs/03_sizes.txt`):

| what | flash |
|---|---:|
| real UI over the toy probe | +46,856 B (`.text` +60,560, `.rodata` -13,704: two embedded font sizes instead of three) |
| labels + buttons over the toy (v1) | +4,408 |
| + text area and keypad (v2 - v1) | +16,536 |
| + QR, spinner box, message box (v3 - v2) | +18,048 |
| + switches (full - v3) | +7,864 |
| 16 px and 28 px glyph sets (`SLINT_FONT_SIZES=16,28`) | +37,000, all `.rodata` |

Of the real UI's 191,612 B of `.text`, 8,932 B is the probe's own `app_main` (building the six
screens and the QR pattern, the checksum loop; `arm-none-eabi-nm`: toy 3,752 B, v1 6,352 B,
sparse 8,004 B). Slint plus the window's code is therefore about 182,700 B against the toy's
127,300 B (+55,400 B). Largest Slint-side `.text` symbols: `visit_item_tree::<InnerDeviceWindow>`
4,152 B, the window's `ItemTree` vtable functions 3,476 + 2,948 B, `process_rectangle_impl`
3,192 B, `process_mouse_input` 2,470 B (the TouchAreas), `TextParagraphLayout::<PixelFont>`
2,040 + 1,822 B, two monomorphisations of the renderer (`Rgb565Pixel` and `Rgb8Pixel`, ~2,000 B
each), `rem_pio2f` 2,400 B.

The `sparse` build answers the question the task asked: a widget kind that is in the window but
never filled is **not** dropped by the optimiser (222,553 vs 225,017 B: the 2,464 B difference is
the harness's data-building code, not window code). The window's cost is paid by having the
repeater, not by filling it.

### D. Glyph data (`arm-none-eabi-nm --print-size -S`, symbols `SLINT_EMBEDDED_RESOURCE_*GLYPHS*`)

| build | embedded sizes | glyph bytes in .rodata | symbols |
|---|---|---:|---:|
| toy probe | 12 (compiler default), 20, 24 (literals) | 42,731 | 289 |
| real UI | 12, 22 | **24,486** | 193 |
| real UI + `SLINT_FONT_SIZES=16,28` | 12, 16, 22, 28 | **61,487** | 385 |

Real UI, by set: 12 px 5,257 B (96 glyphs), 22 px 15,389 B (95 glyphs), two 1,920 B index tables;
the other 8,671 B of `.rodata` are strings, vtables and constants. Why only 12 and 22: the
compiler embeds a glyph set per font size it can read as a literal (`i-slint-compiler-1.15.1/passes/embed_glyphs.rs`,
`collect_font_sizes_used`: `Expression::NumberLiteral(_, Px)` only) plus the 12 px default. In
`app.slint` the only literal is the button text's `font-size: 22px`; `l.size`, `ta.size`, `k.size`
and `m.size` are runtime values, so the theme's 16 px and 28 px get no set. At run time the
software renderer takes the largest embedded size not above the request (`fonts.rs::match_font`,
`partition_point(|glyphs| pixel_size(glyphs) <= requested)`): a 16 px label draws with 12 px
glyphs and a 28 px title with 22 px glyphs - visible in the host frames, where every text has one
of two sizes. `SLINT_FONT_SIZES=16,28` at compile time is the documented way to add them and costs
37,000 B more flash (262,017 B total). The embedded character set is `a-z A-Z 0-9` punctuation
plus `●` and `…` and the characters of string literals in the `.slint`; the keypad's `✓ ✕ ←`
(U+2713, U+2715, U+2190) are not in it: on the host the delete key draws 0 pixels (section E).

### E. Host render (`logs/30_host_build_nostd.log`, `31_host_run_nostd.log`, `32_..std.log`, `33_..std.log`)

Two host builds of the same source:

1. **Same features as the target** (`cargo build --release -p real-ui`, exit 0, 12.6 s; Slint
   without `std`, app.slint minus Path): `./target/release/real-ui host-frames/nostd` -> **exit 0**,
   six frames written, 21 pixel probes passed, 0 failed. Per screen (480x800, RGB565, full repaint):

| screen | pixels differing from the base colour | pure white | pure black | probes |
|---|---:|---:|---:|---|
| menu | 158,440 of 384,000 | 404 | 0 | top bar #00cbf7 (= #00caf1 in 565), button fill, background: ok |
| pin | 32,612 | 905 | 0 | key fill, blank cell, no network bar: ok; digit '7' draws 77 px, U+2715 draws 0 px |
| xpub | 175,930 | 74,651 | 29,764 | QR finder centre black, quiet zone white, switch 1 green track + right knob, switch 2 grey track + left knob: ok |
| progress | 37,531 | 1,108 | 0 | the ring positions show the background: nothing is drawn for the arc without `Path` |
| exit_dialog | 102,344 vs the dimmed base #081018 | 1,236 | 0 | overlay halves every 565 channel, panel and button #526173: ok |
| mnemonic | 49,325 | 2,960 | 0 | background left of the words and under the table: ok |

   `real-ui/frames/nostd/contact_sheet.png` (looked at): title, hint and section headers, five
   buttons, keypad digits with one blank cell, the three dots of the masked PIN, the QR card with
   three finder patterns, the xpub wrapped over three lines, both switches, the darkened screen
   with the exit dialog and its two buttons, the 24-word table with dimmed indices; no ring on the
   progress screen; all text in one of two sizes.

2. **The verbatim app.slint with `std`** (`--features host-std`, exit 0; the way `rust/sim` builds
   it): `./target/release/real-ui host-frames/std` -> **exit 0**, 21 probes passed, now including
   the ring: track at (150,250) = button colour, segment at (328,234) = white (48,159 non-base
   pixels on the progress screen instead of 37,531). `real-ui/frames/std/contact_sheet.png` shows
   the grey ring with the white segment at the upper right. So the full window draws on the host
   exactly as the simulator draws it; only the `no_std` target lacks the `Path` item.

**Heap (host, 64-bit pointers, std `System` allocator counted; the 768,000 B frame buffer and the
harness's own screen data (273,591 B: strings, Vecs, the 296x296 RGB8 QR image) subtracted):**

| | live bytes |
|---|---:|
| empty `DeviceWindow` after `show()` | 3,821 |
| menu (4 labels, 5 buttons) after its render | **37,661** |
| pin (3 labels, text area, 11 keys + 1 blank, 2 buttons) | 71,797 |
| xpub (QR image 262,464 B, 4 labels, 2 switches, 3 buttons) | 39,629 |
| progress | 22,225 |
| exit dialog | 21,357 |
| mnemonic (50 labels, 1 button) | 163,597 |
| largest transient peak during a screen | 31,974 B (first render); 0 above the earlier peak afterwards |
| largest single Slint-side allocation observed | <= 1,152 B (the frame buffer and the harness's 1,152,015 B PPM buffer excluded) |

About 3.3 KB live per `Text` item on the host (the mnemonic table: 50 labels -> 163,597 B); the
text area with letter spacing and the 11 TouchAreas of the keypad make the PIN screen the second
largest. These are 64-bit host numbers; the 32-bit target was not measured.

## 5. Problems hit

1. The worktree this task read from was switched from `device/ui-stack-spike` to `docs/readme-refresh`
   while the task ran, by the lane that dispatched it (it opened a docs pull request from the same
   worktree), so
   `docs/spikes/device-ui-stack/` vanished from the working tree after it had been read. The probe
   was taken read-only from the branch instead (`git archive device/ui-stack-spike
   docs/spikes/device-ui-stack | tar -x -C S`); `rust/sim/ui/app.slint` is identical on both
   branches (`git diff --stat` empty) and its copy was re-verified by sha256.
2. The verbatim `app.slint` does not compile without `std` (section A). Not solvable inside the
   spike: it needs either the spinner drawn another way (an image, as the QR is; or rectangles) or
   a Slint version with `Path` in `no_std`. Measured instead: the file minus the two `Path` elements.
3. Dynamic font sizes get no embedded glyph set (section D); 16 px and 28 px text renders at
   12 px and 22 px unless `SLINT_FONT_SIZES` is set at compile time. Measured both.
4. My own compile errors on the way, all fixed: `#[path = "../common/.."]` resolved relative to
   `src/` (needs `../../common/`); `core::sync::atomic::AtomicU64` does not exist on
   `thumbv7em-none-eabihf` (no 64-bit atomics; `AtomicUsize`); `vec!` and `ToString` need
   `alloc::vec` / `alloc::string::ToString` in a `no_std` module; `Rgb565Pixel::new` is behind the
   renderer's `rgb` feature (constructed the u16 directly); `Cell<u64>` in a static is not `Sync`.
5. The pixel probes compare against the RGB565-quantised theme colour (the renderer blends in the
   target pixel format: #00caf1 is #00cbf7, #506072 is #526173, and the 50 % overlay of #192432 is
   #081018, not #0c1219); the first version of the probes compared raw 888 colours and failed on that.
6. Nothing was executed on hardware.

## 6. What this does not prove

- Nothing ran on a board: the ELFs are proven to compile and link with a plausible entry vector,
  not to boot, and the target loop with its bump allocator is a size probe, not firmware (the
  allocator never frees; the loop would exhaust any heap after enough screens).
- Speed and runtime RAM on the target are unmeasured: nothing here says how long a 480x800 RGB565
  frame of the real window takes on a Cortex-M4F, nor what the heap need of section E is with
  32-bit pointers.
- `rust/model` (the crate that produces the view model and the QR encoder) is not part of this
  build; its `no_std` port and its own footprint are the earlier spike's section 4.D.
- The display driver (LTDC/DSI over SDRAM) and the touch driver are not written; the probe hands
  pixels to a buffer and never feeds input.
- The data filled in is representative of the spec's screens, not a recorded snapshot; the QR
  image is a synthetic pattern of the right size.
- The glyph numbers depend on which sizes are embedded (two vs four builds are measured); a
  custom font (the theme names Roboto / Roboto Mono, the simulator embeds none) would change them
  and was not measured.
- The `Path` finding is for Slint 1.15.1; whether a later Slint ships `Path` without `std` was not
  checked.

## 7. Fact summary for the decision maker

The project's real window, `rust/sim/ui/app.slint`, does not compile as `no_std` firmware with
Slint 1.15.1 because its spinner uses a `Path` element, which Slint 1.15.1 only provides with
`std`; the same file minus its two `Path` elements compiles and links for `thumbv7em-none-eabihf`
with the features `compat-1-2, unsafe-single-threaded, libm, renderer-software`, and with every
widget kind filled it measures 225,017 B of flash (`.text` 191,612, `.rodata` 33,157, `.data` 120,
`.vector_table` 128; 11 % of the F469's 2 MiB) and 184 B of static SRAM, against 178,161 B for
the earlier two-element probe and 224 B without Slint; of that, 24,486 B is glyph data for only
two font sizes, because the window's font sizes are runtime values the compiler cannot embed, so
16 px and 28 px text renders at 12 px and 22 px unless the sizes are added at compile time, which
costs 37,000 B more (262,017 B total). Labels and buttons account for 182,569 B, the text area and
keypad add 16,536 B, the QR image, spinner box and message box 18,048 B, the switches 7,864 B; a
widget kind present in the window but never filled is not removed (222,553 B). The same crate
with the same features renders all six representative screens correctly on the host (21 pixel
probes pass, QR, switches, keypad, overlay and word table visible; the spinner ring only in the
`std` build), with Slint-side heap of 37,661 B for the menu screen, 71,797 B for the PIN keypad
and 163,597 B for the 50-label word table on the 64-bit host. Nothing ran on hardware, speed and
target RAM are unmeasured, and how the spinner is to be drawn without `Path` is a design question
this spike leaves open.

## 8. Re-measurement before committing (the committing lane, same day)

The crate was rebuilt from its location in the repository, `docs/spikes/device-ui-stack/`, with
a fresh build directory, and the numbers were taken again from the ELF:

| what | subagent | re-measured |
|---|---:|---:|
| real window without the two `Path` elements, every kind filled: flash | 225,017 | 225,017 |
| the same, `.text` / `.rodata` / `.data` / `.bss` | 191,612 / 33,157 / 120 / 64 | 191,612 / 33,157 / 120 / 64 |
| verbatim `app.slint` with the target features (`--features as-is`) | exit 101, `cannot find `Path` in `sp`` | exit 101, the same first line |
| host run from the repository location | exit 0, 21 probes pass, six frames | exit 0, 21 probes pass, six frames byte-identical to the subagent's: yes |

How to reproduce from `docs/spikes/device-ui-stack/`:

```
CARGO_TARGET_DIR=<scratch> cargo build --release --target thumbv7em-none-eabihf -p real-ui
mkdir -p <scratch>/frames && CARGO_TARGET_DIR=<scratch> cargo run --release -p real-ui -- <scratch>/frames
readelf -S -W <scratch>/thumbv7em-none-eabihf/release/real-ui
```

`real-ui/tools/build_target.sh` runs the nine builds of section 4.B; `SLINT_FONT_SIZES=16,28`
before the build gives the row with the theme's font sizes. The binary writes PPM files; the PNGs
in `real-ui/frames/` were converted from them with Pillow.
