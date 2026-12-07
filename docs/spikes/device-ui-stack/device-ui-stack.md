# specte-rs device spike: Slint 1.15.1 as no_std firmware, and the model crate's no_std blockers

Host-only spike, 2026-12-07, run by a subagent and re-measured by the lane that committed it
(section 12). Everything reproducible lives in this folder, `docs/spikes/device-ui-stack/`
(called `SP` below). The one exception is the scratch copy of `rust/model` the model numbers were
measured on (`SP/model-ws/` in the text): it is not committed; `model-no-std.patch` is the exact
difference and section 4.D says how to rebuild it. No hardware was touched.

## 1. Goal

Give the "Slint on the MCU vs. a second renderer" decision three measured facts:

1. Does the Slint version specte-rs pins (`=1.15.1`) cross-compile as `no_std` firmware for
   `thumbv7em-none-eabihf` (Cortex-M4F, STM32F469I-DISCO)?
2. How large is it in flash/RAM, measured from the ELF, against a no-Slint baseline built the same way?
3. What in `rust/model` (crate `specte-model`) blocks a `no_std` build, and how big is the port?

Plus functional evidence that the software-renderer path the MCU would use actually draws (host run).

## 2. Environment

| item | value |
|---|---|
| host | x86_64 Linux (`x86_64-unknown-linux-gnu`; the first version of this report said aarch64, which was wrong), `rustc 1.100.1 (20ddd0171 2026-11-25)`, `cargo 1.100.1` |
| target | `thumbv7em-none-eabihf`, installed; rustc links it with `rust-lld` (`-flavor gnu`) |
| sysroot for target | `core` + `alloc` rlibs only; **no** self-contained crt or linker script shipped |
| tools | `readelf -S -W` (binutils 2.42); the original run also used `arm-none-eabi-size`, `-nm`, `-objdump` |
| pins | `slint`/`slint-build`/`i-slint-core`/`i-slint-renderer-software` 1.15.1 from the crates.io registry (`~/.cargo/registry/src/*/slint-1.15.1`) |
| project release profile (copied verbatim) | `opt-level = "z"`, `lto = true`, `codegen-units = 1`, `panic = "abort"` |
| CARGO_TARGET_DIR | a scratch directory outside the repository, for both workspaces |

## 3. What was built

```
SP/
  Cargo.toml                 workspace: members = ["slint-mcu-probe", "baseline-probe"], resolver = "2",
                             [profile.release] copied from rust/Cargo.toml
  .cargo/config.toml         [target.thumbv7em-none-eabihf] rustflags = ["-C", "link-arg=-T<SP>/link_probe.ld"]
  link_probe.ld              minimal bare-metal linker script (no cortex-m-rt): FLASH 2 MiB @0x08000000,
                             RAM 192 KiB @0x20000000, SDRAM 16 MiB @0xC0000000; .vector_table, .text, .rodata,
                             .data (RAM, loaded from FLASH), .bss (RAM), .sdram (NOLOAD, SDRAM); stack top = RAM end
  slint-mcu-probe/           the probe crate (one source, two builds: target and host)
    Cargo.toml, build.rs, ui/probe.slint, src/main.rs, src/probe.rs, src/mcu.rs
  baseline-probe/            empty no_std bin: same mcu.rs (via #[path]), same heap, same frame buffer, same script
  model-ws/rust/             NOT committed: scratch workspace around a copy of rust/model; rebuild it from
                             model-no-std.patch (section 4.D)
    Cargo.toml (members = ["model", "model-size"]), Cargo.lock (copied from the project), model/, model-size/
  target/, model-ws/target/  build outputs
  logs/                      every command's output (numbered, see section 4)
  probe_frame.ppm/.png       the rendered host frame
  REPORT.md                  this file
```

### 3.1 `slint-mcu-probe/Cargo.toml`

```toml
[dependencies]
slint = { version = "=1.15.1", default-features = false }

[build-dependencies]
slint-build = "=1.15.1"

[features]
default = ["compat-1-2", "unsafe-single-threaded", "libm", "renderer-software"]
compat-1-2 = ["slint/compat-1-2"]
unsafe-single-threaded = ["slint/unsafe-single-threaded"]
libm = ["slint/libm"]
renderer-software = ["slint/renderer-software"]
host-std = ["slint/std"]   # escape hatch, never used
```

The project's `rust/sim` uses `default-features = false, features = ["std", "renderer-software", "compat-1-2"]`;
the probe drops `std` and adds `unsafe-single-threaded` + `libm` - exactly the recipe in the pinned
crate's own `slint-1.15.1/mcu.md` (`cargo add slint@1.15 --no-default-features --features "compat-1-2 unsafe-single-threaded libm renderer-software"`).

Feature facts read from the pinned source (`slint-1.15.1/Cargo.toml`):
`renderer-software = ["i-slint-backend-selector/renderer-software", "dep:i-slint-renderer-software"]` - **does not require `std`**
(only `std`, the `backend-*` features, `renderer-femtovg*` and `renderer-skia*` pull `std`).
`std = ["i-slint-core/std", "i-slint-renderer-software?/std"]`, `libm = ["i-slint-core/libm", "i-slint-renderer-software?/libm"]`,
`unsafe-single-threaded = ["i-slint-core/unsafe-single-threaded"]`, `compat-1-2 = []`.

### 3.2 `build.rs` and `ui/probe.slint`

```rust
slint_build::compile_with_config("ui/probe.slint",
    slint_build::CompilerConfiguration::new()
        .embed_resources(slint_build::EmbedResourcesKind::EmbedForSoftwareRenderer))
.expect("Slint UI must compile");
```

The UI is a 480x800 `Window` (the panel size), black background, one `Rectangle` (400x120, `#1f2a44`, radius 8) with a
centered white `Text` "specte-rs probe" at 24px, and one button made of `Rectangle` + `TouchArea` + `Text` ("OK", 20px).
No images, no custom font (so Slint's default font is embedded the way a first bring-up would).

### 3.3 `src/main.rs` / `src/probe.rs` / `src/mcu.rs`

- `#![cfg_attr(target_os = "none", no_std)]`, `#![cfg_attr(target_os = "none", no_main)]`, `extern crate alloc`.
- `probe.rs` (shared, `core`+`alloc` only): `ProbePlatform` implementing `slint::platform::Platform`
  (`create_window_adapter` returns the one `Rc<MinimalSoftwareWindow>`; `duration_since_start` from a `Cell<u64>`;
  `debug_log` silenced). `MinimalSoftBuffer` does **not exist in 1.15.1**; the no_std path is
  `slint::platform::software_renderer::MinimalSoftwareWindow` (`RepaintBufferType::NewBuffer`), exactly as in `mcu.md`.
  `render_one_frame(&mut [Rgb565Pixel])`: `set_platform(Box::new(..))`, `window.set_size(480x800)`,
  `ProbeWindow::new()` (returns `Result` with `compat-1-2`), `show()`, `update_timers_and_animations()`,
  `draw_if_needed(|r| r.render(frame, 480))`, returns the repainted bounding box.
- `mcu.rs` (target only): `#[panic_handler]` (spin), a 1 MiB **bump allocator** (`#[global_allocator]`) over a
  `#[used] #[link_section = ".sdram"] static mut HEAP` (would be SDRAM on the board), a `Reset` handler that copies
  `.data`, zeroes `.bss` and calls `app_main`; the vector table (initial MSP = 0x20030000, reset = `Reset`) is written by `link_probe.ld`.
- `app_main()` (target): a `#[link_section = ".sdram"] static mut FRAME: [Rgb565Pixel; 480*800]` (768,000 B), then
  `loop { render_one_frame(&mut FRAME); volatile checksum over every pixel into a #[no_mangle] static; spin_loop() }`.
- host `main()`: same `render_one_frame` into a `Vec`, histogram, PPM writer, assertions, and a counting `#[global_allocator]`
  (`heap_stats`) to report Slint's heap use on the host.
- The host build uses the **same crate features** as the target (no `host-std`): `cargo tree -f "{p} [{f}]"` shows
  `i-slint-core [libm, unsafe-single-threaded]`, `i-slint-renderer-software [libm]` on both.

## 4. Commands and results

All run from `SP` with `CARGO_TARGET_DIR=SP/target`; raw outputs in `SP/logs/`.

### A. Cross-compile (logs `02_slint_full_build.log`, `20_feat_*.log`)

| # | command | result |
|---|---|---|
| A0 | `cargo build --release --target thumbv7em-none-eabihf -p baseline-probe` | **exit 0**, 0.17 s |
| A1 | `cargo build --release --target thumbv7em-none-eabihf -p slint-mcu-probe` (default features) | **exit 0** ("Finished `release` profile [optimized]"); first full build 26 s wall / 2 m 55 s CPU |
| E1 | `... --no-default-features --features renderer-software` | exit 101, `compile_error!` in `i-slint-core-1.15.1/lib.rs:22`: "At least one of the following feature need to be enabled: `std` or `unsafe-single-threaded`" (+92 errors: `cannot find value GLOBAL_CONTEXT/CURRENT_TIMERS/CURRENT_BINDING/CURRENT_ANIMATION_DRIVER`, `unresolved import num_traits::Float`, `no method ceil for f32`) |
| E2 | `... --features renderer-software,libm` | exit 101, same `compile_error!` (+53 errors: `cannot find thread_local in the crate root`, `GLOBAL_CONTEXT`, ...) |
| E3 | `... --features renderer-software,unsafe-single-threaded` | exit 101, 39 errors, all float math: `unresolved import num_traits::Float` (animations.rs:10), `no method named ceil/round/powf/cbrt/sin for type f32` |
| E4 | `... --features renderer-software,libm,unsafe-single-threaded` (no `compat-1-2`) | exit 101, `compile_error!` in `slint-1.15.1/lib.rs:207`: "The feature `compat-1-2` must be enabled to ensure forward compatibility with future version of this crate" |

Conclusion of the experiment: all four features are required, none of them needs `std`, and
`renderer-software` does not require `std`. 29 crates were compiled to rlibs for the target
(`logs/40_target_rlibs.txt`: i-slint-core, i-slint-renderer-software, i-slint-backend-selector, i-slint-common, slint,
euclid, libm, num-traits, once_cell, pin-project, pin-weak, vtable, field-offset, const-field-offset, strum, chrono,
unicode-segmentation, rgb, bytemuck, cfg-if, critical-section, portable-atomic, slab, ...); the `slint-build` toolchain
(i-slint-compiler, resvg, image, ...) and the proc-macro crates compile for the host only.

Two compile errors in my own code were fixed on the way (`ProbeWindow::new()` returns `Result` under `compat-1-2`;
a `*mut [u16; N]` indexing typo). No error came from Slint itself.

### B. Sizes (logs `03_sizes.txt`)

`arm-none-eabi-size -A` and `readelf -SW` on the final ELFs (`opt-level=z`, LTO, 1 CGU, `panic=abort`):

| section | baseline-probe | slint-mcu-probe | model-size (section 7) |
|---|---:|---:|---:|
| `.vector_table` | 128 | 128 | 128 |
| `.text` | 96 | **131,044** | 72,276 |
| `.rodata` | 0 (absent) | **46,861** | 458,902 |
| `.data` (RAM) | 0 | **120** | 0 |
| `.bss` (SRAM, 192 KiB) | 8 | **24** | 40 |
| `.sdram` (SDRAM, 16 MiB; probe heap 1,048,576 + frame buffer 768,000) | 1,816,576 | 1,816,576 | 1,048,576 |
| **flash total** (vector_table+text+rodata+data) | **224** | **178,153** | 531,306 |

- Slint increment over the baseline: 178,153 - 224 = **177,929 B (173.8 KiB)**; `.text` +131 KiB, `.rodata` +46.9 KiB, `.data` +120 B, `.bss` +16 B.
- 43,547 B of the 46,861 B `.rodata` are `SLINT_EMBEDDED_RESOURCE_*GLYPHS` symbols (1,747 of them): with
  `EmbedForSoftwareRenderer` the default font is embedded as pre-rasterised `PixelFont` glyph data, not as a TTF
  (`strings` shows "Noto Sans"; three glyph sets of 6,432 B each among them). More font sizes add glyph sets.
- `.text` carries two monomorphisations of the software renderer (`render_buffer_impl<Rgb565Pixel>` and
  `<Rgb8Pixel>` for Slint's internal snapshot path), libm (`rem_pio2f`), the item tree, layout and text layout.
- Of the 2 MiB flash of the STM32F469, the Slint probe uses 8.7 %.
- SRAM: `.bss` + `.data` = 144 B; everything else is in the `.sdram` region by the probe's own choice (heap, frame buffer).

### C. Host render (logs `30_host_build.log`, `31_host_run.log`, `probe_frame.ppm`, `probe_frame.png`)

`cargo build --release -p slint-mcu-probe` (x86_64 host, same features) -> exit 0 (10.3 s).
`./target/release/slint-mcu-probe SP/probe_frame.ppm` -> exit 0, output verbatim:

```
frame: 480x800 pixels, 768000 bytes RGB565
renderer reported repainted bounding box: x=0 y=0 w=480 h=800 (384000 px)
distinct RGB565 colours: 133
non-background pixels (RGB565 != 0x0000): 63908 of 384000
top colours (rgb565, approx rgb888, count):
  0x0000  #000000  320092
  0x1948  #182842  46654
  0x231d  #2161ef  15661
  0xffff  #ffffff  374
  0xf7be  #f7f7f7  108
  0xffdf  #fffbff  56
  0xb5f8  #b5bec6  52
  0x322a  #314552  40
pure white pixels (text colour #ffffff, 0xffff): 374
heap (host, 64-bit pointers, std System allocator counted): live after one frame = 771780 B, peak = 773964 B, allocation calls = 105
```

The two fill colours have the expected counts (panel 400x120 = 48,000 minus 8 px rounded corners -> 46,654;
button 200x80 = 16,000 minus 10 px corners -> 15,661), white text pixels 374 plus 130 antialias shades; the PPM was
converted to PNG and inspected: black screen, dark rounded panel with white "specte-rs probe", blue rounded "OK" button.
Minus the 768,000 B host-side frame `Vec`, Slint's own heap for this UI is **3,780 B live / 5,964 B peak, 105 allocations**
(64-bit host; not a target measurement).

### D. Model crate no_std blockers (logs `10_..`, `11_..`, `12_..`, `13_..`, `14_..`, `15_..`, `16_..`)

> **Superseded the same day.** The crate itself builds without `std` since the change described
> in section 14: a `std` feature that is on by default, and a clock the caller injects. The
> patch below is the record of the spike and no longer applies to `rust/model`.

Copy: `git archive origin/main rust/model | tar -x -C SP/model-ws` -> `SP/model-ws/rust/model/`
(unchanged content; `Cargo.toml.orig` / `lib.rs.orig` keep the originals for diffing). Workspace root `SP/model-ws/rust/Cargo.toml`
with `members = ["model"]`, the project's `[workspace.package]`, `[profile.release]` and a copy of the project's `Cargo.lock`.

| run | command | result |
|---|---|---|
| D1 | `cargo check --target thumbv7em-none-eabihf -p specte-model` (unmodified copy) | exit 101: `error[E0463]: can't find crate for std` in `memchr-2.8.3/src/lib.rs:198` (`extern crate std;`) - "...the `thumbv7em-none-eabihf` target may not support the standard library". The dependency layer (serde_json default `std` feature) fails before the crate itself is compiled. |
| D2 | + `#![no_std] extern crate alloc;` in `lib.rs`; `serde = { version = "1", default-features = false, features = ["derive"] }`, `serde_json = { version = "1", default-features = false, features = ["alloc"] }` | exit 101: 282 errors in the crate. Categories (script in section 7): `String` not in scope 152, `Vec` 60, `vec!` 26, `to_string` 28, `format!` 9, explicit `std::` paths 3 (2 lines), cascades 4. All dependencies compile. |
| D3 | + prelude imports (`use alloc::format; use alloc::string::{String, ToString}; use alloc::vec; use alloc::vec::Vec;`) and `use alloc::collections::BTreeMap;` instead of `std::collections::BTreeMap` | exit 101: 22 errors - 20 are `Vec`/`vec!` inside the nested `pub mod qr` (needs its own `use alloc::vec; use alloc::vec::Vec;`), 2 are the `std::time::SystemTime::now()` / `std::time::UNIX_EPOCH` expression at `lib.rs:620`. |
| D4 | + the two imports in `mod qr`; the clock expression replaced by a clearly marked constant stub (`let clock: u64 = 0;`) | **exit 0** - `cargo check --target thumbv7em-none-eabihf -p specte-model` passes (2 dead-code warnings: `truthy`, `answer_prompt`). |

Exact diff vs `origin/main` (20 added lines in `src/lib.rs`, 2 dependency lines in `Cargo.toml`):

```diff
 [dependencies]
-serde = { version = "1", features = ["derive"] }
-serde_json = "1"
+serde = { version = "1", default-features = false, features = ["derive"] }
+serde_json = { version = "1", default-features = false, features = ["alloc"] }
```
```diff
+#![no_std]
+extern crate alloc;
+use alloc::format;
+use alloc::string::{String, ToString};
+use alloc::vec;
+use alloc::vec::Vec;
 use serde::Deserialize;
 use serde_json::Value as J;
-use std::collections::BTreeMap;
+use alloc::collections::BTreeMap;
...
 pub mod qr {
+    use alloc::vec;
+    use alloc::vec::Vec;
...
-            let clock = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos() as u64).unwrap_or(0);
+            let clock: u64 = 0;   // SPIKE stub: a real port injects a time/entropy source here
```

The clock is used for one thing: seeding the shuffle of the PIN/keypad digits (`show_screen`, `lib.rs:620`). It is the
only semantic blocker; a firmware port needs a time or entropy source injected (HAL timer / RNG), which is a design
decision, not a mechanical change. `tests/stories.rs` uses `std` and stays host-only (`cargo test`), which is unaffected.
`include_str!("../spec.json")` is a `core` macro and is *not* a blocker.

**Footprint of the no_std model** (`model-size` bin, same linker script and profile, target build exit 0;
`logs/14_model_size_target_build.log`, `15_..`, `16_..`):

- flash **531,306 B**: `.rodata` 458,902 B, of which **447,733 B is the embedded `spec.json`** (`git cat-file -s origin/main:rust/model/spec.json` = 447,733); `.text` 72,276 B (serde_json parser + the interpreter; largest: `Model::snapshot` 4,924 B, serde_json `Deserializer` 2.8-3.2 KB, `POW10` 2.5 KB); `.data` 0; `.bss` 40.
- heap (host run of the same `Spec::load()` + `Model::new(.., "boot", ..)` + `snapshot()` under a counting allocator, 64-bit pointers, `size_of::<serde_json::Value>() = 32`): **live after `Spec::load()` 2,137,135 B**, peak 2,144,075 B, 21,422 allocation calls. The `Spec` owns `serde_json::Value` subtrees (`theme`, `templates`, `pipelines`, `commands`, `default_variables`) for the Model's whole life. On the 32-bit target `Value` is 16 B, so expect roughly half, i.e. still around 1 MiB - not measured.

## 5. Size table (summary)

| | flash (B) | of which .text | of which .rodata | .data (B) | .bss (B) | .sdram (B) |
|---|---:|---:|---:|---:|---:|---:|
| baseline (no Slint) | 224 | 96 | 0 | 0 | 8 | 1,816,576 |
| Slint 1.15.1 probe (480x800, 1 text, 1 touch button) | 178,153 | 131,044 | 46,861 | 120 | 24 | 1,816,576 |
| Slint increment | 177,929 | 130,948 | 46,861 | 120 | 16 | 0 |
| specte-model no_std (model-size bin) | 531,306 | 72,276 | 458,902 (447,733 = spec.json) | 0 | 40 | 1,048,576 (heap) |

## 6. Host render result

Rendered through the same `i-slint-renderer-software` code and the same crate features as the target build:
full-frame repaint (480x800), 63,908 of 384,000 pixels differ from the black background, text visible (374 pure white
pixels + antialiasing), `probe_frame.ppm` / `probe_frame.png` in `SP`.

## 7. Model no_std blockers (categories with counts, from `logs/11_model_check_nostd_alloc.log`)

| category | errors | distinct lines | fix |
|---|---:|---:|---|
| `String` not in scope (E0425 141 + E0433 11) | 152 | 126 | `use alloc::string::String;` |
| `Vec` not in scope (E0425 57 + E0433 3) | 60 | 58 | `use alloc::vec::Vec;` (crate root and inside `mod qr`) |
| `to_string` method missing (E0599) | 28 | 28 | `use alloc::string::ToString;` |
| `vec!` macro missing | 26 | 19 (+7 in `mod qr` at D3) | `use alloc::vec;` (crate root and inside `mod qr`) |
| `format!` macro missing | 9 | 9 | `use alloc::format;` |
| explicit `std::` paths (E0433) | 3 | 2 | `alloc::collections::BTreeMap`; **`SystemTime::now()` needs a port decision** |
| cascades (E0277 `[str]` unsized 2, E0614 deref `i64` 2) | 4 | 4 | disappear with the above |
| `include_str!` | 0 | - | not a blocker (core macro) |
| serde / serde_json | 0 (after feature change) | - | `default-features = false`, serde_json `features = ["alloc"]` |
| total (D2) | 282 | | |

Judgement: **small** as a mechanical port - 20 lines of imports/attributes plus two dependency feature flags make
`cargo check` pass on the target, with one semantic hole (the shuffle clock) that needs an injected time/entropy source.
The real cost of putting this crate on the device is not the port but its footprint: 447 KB of JSON in flash and a
~1-2 MiB live heap (parsed `Value` trees) that the 192 KiB SRAM cannot hold - it would have to live in SDRAM, or the
spec would need to be compiled into a static representation instead of being parsed at runtime.

## 8. Problems hit and how they were solved or left open

1. `cargo`'s default cwd in this shell pointed at a missing worktree -> every command was given an explicit `workdir`.
2. rustc ships no crt/linker script for `thumbv7em-none-eabihf` -> wrote `link_probe.ld` (no cortex-m-rt), vector table
   in the script, reset handler in Rust (`mcu.rs`). Verified: entry `0x08000081`, initial MSP `0x20030000`.
3. `ProbeWindow::new()` returns `Result` under `compat-1-2` in 1.15.1 -> `.expect()`; `MinimalSoftBuffer` does not exist in 1.15.1 -> used `MinimalSoftwareWindow` per `mcu.md`.
4. LTO constant-folded the baseline's single `Box::new(7)` and removed the 1 MiB `HEAP` (`.sdram` shrank to 768,000 B) -> `#[used]` on `HEAP`; the Slint probe keeps rendering live with a volatile per-pixel checksum.
5. Nested `model-ws/rust/.cargo/config.toml` + the spike root's config were merged by cargo's walk-up discovery, so `-T link_probe.ld` was passed twice (`rust-lld: error: region 'FLASH' already defined`) -> removed the nested file.
6. `cargo tree --target` still lists host build-dependencies; the target-only crate list was taken from the rlibs in `target/thumbv7em-none-eabihf/` instead.
7. Open: the model's heap need on the 32-bit target is extrapolated from the host (64-bit) run, not measured; the probe's bump allocator never frees and is not a production allocator.

## 9. What this does not prove

- Nothing was executed on hardware: the ELF was not flashed or run, so the probe is proven to *compile and link*, not to boot.
- RAM use at runtime on the target is unmeasured. `.bss`/`.data` (144 B) are measured from the ELF; Slint's heap need
  (3.8 KB live on the 64-bit host for this tiny UI) and the model's heap need (2.1 MB on the host) are host numbers.
- Rendering speed is unmeasured (no board): nothing here says how long a 480x800 RGB565 frame takes on a Cortex-M4F at 180 MHz, or whether `render()` into a full buffer vs. `render_by_line()` is the right choice.
- The real display driver (LTDC/DSI over the FMC/SDRAM frame buffer on the STM32F469I-DISCO) and the touch driver were not written; `MinimalSoftwareWindow` only hands pixels to a buffer.
- The size numbers are for a two-element UI. The real window was measured the same day in a second spike: section 13.
- The model's `SystemTime` stub changes behaviour (deterministic shuffle); it exists only to show that nothing else blocks `no_std`.
- Nothing was installed globally; `cargo fetch` from crates.io was the only network use.

## 10. Fact summary for the decision maker

Slint 1.15.1, the exact version the simulator pins, cross-compiles for `thumbv7em-none-eabihf` as `no_std` with the
features `compat-1-2, unsafe-single-threaded, libm, renderer-software` (each one is required, none pulls `std`; the
recipe is the pinned crate's own documentation), producing a 178,153 B flash image for a 480x800 screen with text and a
touch button against a 224 B baseline - 131 KB of code and 47 KB of read-only data, 93 % of which is pre-rasterised
glyph data for the default font, with 144 B of static SRAM. The same software-renderer code, compiled with the same
features, draws the UI correctly on the host (63,908 non-background pixels, text legible in the written frame), and the
no_std window adapter, platform trait and RGB565 renderer API the firmware would use are the ones the probe exercised.
Those are facts about compiling and linking; how fast that software renderer fills the 480x800 DSI panel from SDRAM on
a Cortex-M4F, and what the LTDC/DSI and touch drivers cost, remain unmeasured. Independently, the `specte-model` crate
is a small mechanical step from `no_std` (20 lines of `alloc` imports plus two dependency feature flags; one clock
call needs an injected time source), but as designed it embeds a 447 KB JSON and keeps a parsed copy of it on the heap
for the device's whole life - 2.1 MB on the 64-bit host, roughly half expected on the target - which the 192 KiB SRAM
cannot hold, so on the device it would live in SDRAM or the spec would have to be compiled into static data. Which
renderer to choose, and whether the model's runtime-parsed spec belongs on the device at all, are decisions this spike
deliberately leaves open.

## 11. Logs index

In `logs/` in this folder: `03_sizes.txt`, `40_target_rlibs.txt`, `40_target_deps.txt` and
`41_target_runtime_deps.txt`. Every other log named below stayed in scratch; the report quotes
the lines that matter.

| file | content |
|---|---|
| `logs/01_baseline_build.log` | baseline target build |
| `logs/02_slint_full_build.log` | final Slint probe target build (both packages) |
| `logs/03_sizes.txt` | `readelf -SW` of the three ELFs |
| `logs/20_feat_E1..E4_*.log` | the four feature experiments |
| `logs/30_host_build.log`, `logs/31_host_run.log` | host build and run of the probe |
| `logs/40_target_rlibs.txt` | crates compiled to rlibs for the target |
| `logs/10_model_check_asis.log` ... `13_model_check_compiles.log` | model crate checks D1-D4 |
| `logs/14_model_size_target_build.log`, `15_model_size_host_build.log`, `16_model_size_host_run.log` | model footprint bin |

## 12. Re-measurement before committing (the committing lane, same day)

The report above is the subagent's own. Before it was committed, the numbers were taken again,
independently, from the build outputs, and the probe was rebuilt and rerun from the location it
has in the repository:

| what | subagent | re-measured |
|---|---:|---:|
| baseline, flash (vector table + text + rodata + data) | 224 | 224 |
| Slint probe, flash | 178,153 | 178,153 |
| Slint probe, `.text` / `.rodata` / `.data` / `.bss` | 131,044 / 46,861 / 120 / 24 | same |
| Slint probe, `.sdram` (probe heap 1 MiB + frame 768,000) | 1,816,576 | 1,816,576 |
| model, flash (`model-size`, patched copy) | 531,306 | 531,306 (`.text` 72,276, `.rodata` 458,902) |
| `rust/model/spec.json` on `main` | 447,733 | 447,733 |
| `cargo build --release --target thumbv7em-none-eabihf -p slint-mcu-probe` | exit 0 | exit 0 |
| `cargo check --target thumbv7em-none-eabihf -p specte-model` (patched copy) | exit 0 | exit 0 |
| host frame | 63,908 of 384,000 pixels not background | the written frame was opened and looked at: black screen, dark rounded panel with the white text "specte-rs probe", blue rounded "OK" button |

How to reproduce from this folder (`docs/spikes/device-ui-stack/`, with a scratch build
directory of your choice):

```
CARGO_TARGET_DIR=<scratch> cargo build --release --target thumbv7em-none-eabihf -p baseline-probe
CARGO_TARGET_DIR=<scratch> cargo build --release --target thumbv7em-none-eabihf -p slint-mcu-probe
CARGO_TARGET_DIR=<scratch> cargo run --release -p slint-mcu-probe -- <scratch>/probe_frame.ppm
readelf -S -W <scratch>/thumbv7em-none-eabihf/release/slint-mcu-probe
```

For the model numbers: copy `rust/model` into a scratch workspace, apply `model-no-std.patch`
with `patch -p1`, add a bin that calls `Spec::load()` and `Model::new(.., "boot", ..)`, and build
it with the same linker script and profile.

## 13. The real window (second spike, same day)

A second spike built the project's real `rust/sim/ui/app.slint` for the same target with the
same features, every widget kind filled. Its report is `real-ui.md` in this folder, its crate is
`real-ui/`. Three facts this report did not have:

1. **The verbatim file does not compile without `std`.** Its spinner uses a `Path` element, and
   Slint 1.15.1 provides `Path` only with `std` (`i-slint-core-1.15.1/items.rs:62`,
   `#[cfg(feature = "std")] mod path;`). The file minus its two `Path` elements compiles and
   links: **225,017 B of flash** with every kind filled (`.text` 191,612,
   `.rodata` 33,157), 11 % of the board's 2 MiB. The spinner needs another way of
   drawing on the board.
2. **Font sizes that are runtime values get no embedded glyph set.** The compiler embeds sets
   only for literal sizes (12 px and 22 px here); 16 px and 28 px text then draws with those.
   `SLINT_FONT_SIZES=16,28` at compile time adds them for 37,000 B (262,017 B in total).
3. **The keypad's symbol glyphs are not in the embedded character set** and draw nothing.

What each group costs: labels and buttons 182,569 B; text area and keypad add 16,536 B; QR,
spinner box and message box add 18,048 B; switches add 7,864 B. A widget kind that is in the
window but never filled is not removed by the optimizer. The same crate with the same features
draws six representative screens on the host (`real-ui/frames/nostd/`); the spinner ring appears
only in the `std` build (`real-ui/frames/std/`). Slint's heap for a filled screen on the 64-bit
host: 37,661 B for the menu, 71,797 B for the PIN keypad, 163,597 B for the 50-label word table.

## 14. The model crate builds without `std` (the change itself, same day)

Section 4.D measured what blocks a `no_std` build of `rust/model`. The block is gone in the
crate, so the simulator and the firmware share one model:

- `rust/model/Cargo.toml`: a `std` feature, on by default (`serde/std`, `serde_json/std`);
  both dependencies without their default features otherwise. `Cargo.lock` does not change.
- `rust/model/src/lib.rs`: `#![cfg_attr(not(feature = "std"), no_std)]`, `alloc` imports, and
  the one thing the crate cannot do without an operating system, reading a clock, behind a
  trait. `Model::new` (the simulator, the tests) takes the system clock; without `std` the only
  constructor is `Model::with_clock(..)`, so a device has to say where the seed of its
  shuffled keypad comes from. A test with a fixed clock pins that down. `Clock` requires
  `Send`, because the simulator keeps one model behind a mutex shared by its threads (the
  first version without it failed the gate on `specte-sim`); a test keeps the model `Send`.

Verified the same way on three builds, each read back from the units cargo recorded
(`.fingerprint/*.json`: their `features`):

| build | `specte-model` | `serde_json` | `serde` | result |
|---|---|---|---|---|
| `cargo test -p specte-model`, default features | `default`, `std` | `alloc`, `std` | `derive`, `serde_derive`, `std` | 15 unit tests and the 120 committed stories pass; the dependency features are those of `main` before the change |
| `cargo build --release --target thumbv7em-none-eabihf -p specte-model --no-default-features`, from `rust/` | none | `alloc` | `derive`, `serde_derive` | exit 0 |
| `model-probe`, host (`cargo run -p model-probe --bin host_replay`, from this folder) | none | `alloc` | `derive`, `serde_derive` | the crate built without `std` replays all 120 stories, 932 steps, screen, title and buttons of every step as expected: 0 failures |

**The image** (`cargo build --release --target thumbv7em-none-eabihf -p model-probe --bin model-probe`,
the same linker script and profile as the other probes; `model-probe/` depends on the crate of
the main tree by path, not on a copy): flash **555,992 B**, 27 % of the board's 2 MiB, made of
`.rodata` 461,172 B (448,155 of it the embedded `spec.json`), `.text` 94,692 B and the vector
table 128 B; `.data` 0, `.bss` 16 B; the heap is the probe's own 4 MiB in SDRAM. Of the `.text`
symbols (`arm-none-eabi-nm -C -S`): the model crate 48,118 B, `serde_json` 16,160 B, core,
`alloc` and compiler builtins 24,830 B, the probe's own replay 5,482 B.

What it does not prove: nothing ran on a board. The probe would parse the spec three times
(one per model and one to read the stories), and the heap that needs with 32-bit pointers was
not measured (2.1 MB live per parsed spec on the 64-bit host, section 4.D). The crate still
panics on some inputs it does not check (slice indices, a trace that is empty); a `no_std`
build has no unwinding, so on a device each of those is a reset. Listing them is the next unit,
not this one.
