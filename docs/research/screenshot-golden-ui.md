# Screenshot / golden-image UI regression for embedded and wallet firmware

Research notes for specte-rs, collected 2026-12-05. Every link was fetched and
read. Estimates and inferences are marked.

Goal: prove "pixel-close UI" between the legacy MicroPython + LVGL firmware and
the Rust build, on the simulator and on the board, without drowning in false
positives.

## 0. Facts about the legacy display that constrain every design choice

These come from the LVGL configuration of the `f469-disco` commit that
specter-diy `master` pins as a submodule (`9dd8515a`):

- Resolution 480 x 800 (`LV_HOR_RES_MAX 480`, `LV_VER_RES_MAX 800`).
- Colour depth 32 (`LV_COLOR_DEPTH 32`), so LVGL renders ARGB8888 natively.
- Anti-aliasing on (`LV_ANTIALIAS 1`).
- Refresh period 30 ms, animations on, shadows on, GPU (Chrom-ART) on
  (`LV_DISP_DEF_REFR_PERIOD 30`, `LV_USE_ANIMATION 1`, `LV_USE_SHADOW 1`,
  `LV_USE_GPU 1`).
- Fonts: "Robot fonts with bpp = 4" (sic; `LV_FONT_ROBOTO_12/16/22/28`) plus
  custom `square1` to `square10` and `font_roboto_mono_12/16/22/28`, all
  compiled-in bitmap fonts; default `lv_font_roboto_16`
  ([lv_conf.h](https://github.com/diybitcoinhardware/f469-disco/blob/9dd8515aaa0de80cf5d2ae1499de14beb33f863a/usermods/udisplay_f469/lv_conf.h)).
  The UI styles select `lv.font_roboto_28` for titles and `lv.font_roboto_16`
  for hints ([common.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/gui/common.py)).

Consequences:

1. Text parity is a **data** problem, not a rasteriser problem. The glyphs are
   4-bpp bitmaps in C arrays; the Rust build should embed the same bitmaps.
   Re-rasterising Roboto from TTF with another engine will never be
   pixel-identical.
2. The reference pixel format is ARGB8888. Anything that passes through RGB565
   (the open SDL screenshot PR, the fork's host-side decoder) has already lost
   3 bits of red and green and 2 of blue per pixel before the comparison starts.
3. Screens are animated and refreshed every 30 ms, so a screenshot has to be
   taken at a defined "settled" moment, not "whenever the command arrives".
4. With the GPU enabled on hardware, blending may differ slightly between the
   SDL simulator and the board. Legacy sim-vs-board is therefore not a fair
   comparison either; compare like with like.

---

## 1. What exists

### 1.1 Hardware-wallet firmware harnesses

| Project | Target under test | How the UI is driven | How the UI is asserted | Golden images? |
|---|---|---|---|---|
| Ledger Speculos + Ragger | emulator or real device | APDUs + `/button`, `/finger` REST calls or automation rules | exact pixel compare on emulator; a human on real devices | yes, emulator only |
| Blockstream Jade | QEMU emulator or device | CI firmware auto-clicks buttons after a timeout | protocol-level only | no |
| Foundation Passport v1 / v2 | Unix Micro-Python simulator | scripts `exec`'d in the simulator over a Unix socket | text assertions and flow results | no |
| SeedSigner | host, no emulator | - | view objects rendered by a PIL canvas | screenshots are documentation |
| Krux | desktop simulator | replayable text sequences | none for pixels | screenshots are documentation |
| Coldcard | desktop simulator or device | injected key presses | captured **text** lines of the screen | no pixel compare |
| Flipper Zero | real device | on-device `unit_tests` app | unit assertions | no |

Details and sources:

**Ledger.** Speculos exposes REST endpoints used by its Python client:
`GET /screenshot`, `POST /button/{left,right}`, `POST /finger`, `POST /apdu`,
and a screen-event stream `/events?stream=true` and
`/events?currentscreenonly=true`
([client.py](https://github.com/LedgerHQ/speculos/blob/master/speculos/client.py)).
Its `--automation` file maps rules (`text`, `regexp`, `x`, `y`, `conditions`)
to actions (`button`, `finger`, `setbool`, `exit`); "the actions of the first
rule matched are applied"
([automation.md](https://github.com/LedgerHQ/speculos/blob/master/docs/user/automation.md)).
Ragger is "an interface which is implemented by three backends": emulator-only
`SpeculosBackend`, and physical `LedgerCommBackend` / `LedgerWalletBackend`
([README](https://github.com/LedgerHQ/ragger/blob/master/README.md)). All
backends implement
`compare_screen_with_snapshot(golden_snap_path, crop, tmp_snap_path, golden_run)`
([interface.py](https://github.com/LedgerHQ/ragger/blob/master/src/ragger/backend/interface.py)).
On the emulator that ends in `screenshot_equal`, which is
`ImageChops.difference(img1, img2).getbbox() is None`: an **exact** pixel
comparison with an optional crop. On a physical device the backend shows the
golden to a human in a Qt window (`self._ui.check_screenshot(golden_snap_path)`)
and, when no UI is configured, simply `return True`
([physical_backend.py](https://github.com/LedgerHQ/ragger/blob/master/src/ragger/backend/physical_backend.py)).

**Blockstream Jade.** The emulator is run in QEMU; the README says the docker
command will "open the port 30121 to talk to Jade via tcp and 30122 to show the
display on a webpage"
([README](https://github.com/Blockstream/Jade/blob/master/README.md)). The QEMU
sdkconfig sets `CONFIG_DEBUG_UNATTENDED_CI=y`
([sdkconfig_qemu.defaults](https://github.com/Blockstream/Jade/blob/master/configs/sdkconfig_qemu.defaults)).
With that flag, `gui_activity_wait_button` still waits for a button event (up
to the CI timeout) but passes no output pointer, so it returns the
caller-supplied default whichever button was pressed
([gui.c](https://github.com/Blockstream/Jade/blob/master/main/gui.c));
`DEBUG_CI_DEFAULT_PIN 12345` is the CI PIN
([process_utils.h](https://github.com/Blockstream/Jade/blob/master/main/process/process_utils.h)).
The CI itself documents the purpose: "_ci images that auto-click buttons to
allow running test_jade on"
([test_fw.yml](https://github.com/Blockstream/Jade/blob/master/gitlab/test_fw.yml)).
The flag is referenced in 17 files (GitHub code search). Nothing in the tree
compares pixels; the UI is made to get out of the way so protocol tests can
run. The same emulator is what HWI uses for its Jade tests
([HWI test README](https://github.com/bitcoin-core/HWI/blob/master/test/README.md)).

**Foundation Passport.** The public v1 firmware
([passport-firmware](https://github.com/Foundation-Devices/passport-firmware/blob/main/README.md),
last push 2023-08) contains MicroPython's own test tree and vendored library
tests but no app-level screenshot or golden-image harness (tree inspection).
The active v2 firmware runs a simulator test suite in CI with
`xvfb-run -a nix develop .#build -c just test`
([simulator-tests.yaml](https://github.com/Foundation-Devices/passport2/blob/dev-v2.4.0/.github/workflows/simulator-tests.yaml)).
Its fixture launches `simulator.py color --unit-test`, connects to a Unix
datagram socket at `/tmp/passport-simulator.sock`, and runs test scripts
**inside** the simulator with `exec`, reading back `resp` or `excp`
([fixtures/simulator.py](https://github.com/Foundation-Devices/passport2/blob/dev-v2.4.0/ports/stm32/boards/Passport/modules/tests/fixtures/simulator.py)).
Assertions are on UI text and flow results, not pixels.

**SeedSigner.** The screenshot generator "is meant to mostly be a utility and
not really part of the test suite", although it runs under pytest
([tests/README.md](https://github.com/SeedSigner/SeedSigner/blob/dev/tests/README.md)).
It builds view objects on a host and renders them with a PIL-based
`ScreenshotRenderer`, stopping each view at `ScreenshotComplete`
([generator.py](https://github.com/SeedSigner/SeedSigner/blob/dev/tests/screenshot_generator/generator.py)).
CI generates the screenshots and uploads them as artifacts; there is no
comparison step ([tests.yml](https://github.com/SeedSigner/SeedSigner/blob/dev/.github/workflows/tests.yml)).

**Krux.** The simulator replays text sequences with the commands `press`,
`press_amigo_only`, `touch`, `qrcode`, `screenshot`, `wait`, `include`, `x`
([sequence.py](https://github.com/selfcustody/krux/blob/main/simulator/kruxsim/sequence.py)).
84 sequence files exist under `simulator/sequences/`, for example
`_sign-psbt.txt` per device variant. A shell script regenerates all
screenshots for a device and locale
([generate-device-screenshots.sh](https://github.com/selfcustody/krux/blob/main/simulator/generate-device-screenshots.sh)).
The CI workflow runs lint, i18n validation and unit tests only
([tests.yml](https://github.com/selfcustody/krux/blob/main/.github/workflows/tests.yml));
the screenshots are for the documentation.

**Coldcard.** The pytest plugin selects the target: `--sim` (default),
`--dev`, `--dev-serial`, `--manual` ("operator must press keys on real CC"),
`--headless` ("Simulator is running in headless mode"), `--sim-socket`
([conftest.py](https://github.com/Coldcard/firmware/blob/master/testing/conftest.py)).
The README is explicit about the split: "most unit tests will work only on
simulator because the useful hooks are too dangerous in product"
([testing/README.md](https://github.com/Coldcard/firmware/blob/master/testing/README.md)).
The useful hook is a monkey-patched display: "Hack to monitor screen contents,
**as text**" ([sim_display.py](https://github.com/Coldcard/firmware/blob/master/shared/sim_display.py)),
used through fixtures `_cap_story`, `_cap_menu`, `_cap_screen` and
`_need_keypress(device, k)` which sends a simulated key press
([core_fixtures.py](https://github.com/Coldcard/firmware/blob/master/testing/core_fixtures.py)).
Real-device key injection exists only in debug builds (`XKEY`, `EVAL`,
`EXEC`: "we don't ship this code on the real product")
([usb_test_commands.py](https://github.com/Coldcard/firmware/blob/master/shared/usb_test_commands.py)).
Pixels do exist on the simulator: `snapshot()` saves the SDL surface through
`SDL_SaveBMP` plus PIL, and there is a GIF `movie_start` / `movie_end` recorder
([unix/simulator.py](https://github.com/Coldcard/firmware/blob/master/unix/simulator.py)).
The simulator also accepts state presets and key sequences on its command line
(`--seed "..."`, `--pin 123456-123456`, `--xfp F0012345`, `--seq 1234yx34`)
([unix/README.md](https://github.com/Coldcard/firmware/blob/master/unix/README.md)).

**Flipper Zero.** Tests are an app run on the device: build with
`./fbt FIRMWARE_APP_SET=unit_tests updater_package`, flash, then run
`unit_tests` from the CLI
([UnitTests.md](https://github.com/flipperdevices/flipperzero-firmware/blob/dev/documentation/UnitTests.md)).
No screenshot or golden-image test was found in the tree.

### 1.2 Comparison tools

- **pixelmatch**: "anti-aliased pixel detection and a perceptual color
  difference metric" (OKLab + HyAB). Options that matter: `threshold`
  (per-pixel, `0.1` by default, "not a share of the image; to allow some
  percentage of the image to differ, compare the returned count against
  `width * height`"), `includeAA` (`false` by default, i.e. anti-aliased
  pixels are detected and ignored), `ignoreMask` (per-pixel exclusion),
  `windowSize` (max differing pixels in any N x N window, because "a real
  regression usually changes a compact area"). CLI exit codes: `0` match,
  `66` differ, `65` dimension mismatch
  ([README](https://github.com/mapbox/pixelmatch/blob/main/README.md)).
- **odiff**: "Originally written in OCaml, currently in Zig with SIMD
  optimizations"; designed for "significantly similar images like
  screenshots"; anti-aliasing detection, ignored regions, diff output PNG only
  ([README](https://github.com/dmtrKovalenko/odiff/blob/main/README.md)).
- **ImageMagick**: `magick compare -metric AE -fuzz 5%`; `-metric AE`
  "will report ... a count of the actual number of pixels that were masked, at
  the current fuzz factor"
  ([usage.imagemagick.org/compare](https://usage.imagemagick.org/compare/)).
- **SSIM** (Wang et al.): a similarity index built from luminance, contrast and
  structure comparisons over local windows ("the three components are
  combined"), computed "within ... 11 x 11 circular-symmetric Gaussian
  weighting window" and averaged. The paper's motivating example shows images
  "with different types of distortions, all with MSE = 210" whose perceptual
  quality differs drastically
  ([paper](https://ece.uwaterloo.ca/~z70wang/publications/ssim.pdf),
  [project page](https://ece.uwaterloo.ca/~z70wang/research/ssim/)).
- **dssim / dssim-core** (Rust crate 3.5.1): "a variant of the SSIM
  algorithm", multi-resolution in linear-light RGB, L\*a\*b\* colour space.
  The score "is 1/SSIM-1, where 0 means identical image"; "Values are not
  directly comparable with other tools" and "The scale has changed between
  versions" ([README](https://github.com/kornelski/dssim/blob/main/README.md),
  [docs.rs](https://docs.rs/dssim-core/latest/dssim_core/)).
- **Web tooling thresholds**: Playwright's `toHaveScreenshot` offers
  `maxDiffPixels` and `threshold`
  ([test-snapshots](https://playwright.dev/docs/test-snapshots)); BackstopJS
  has `misMatchThreshold` ("Percentage of different pixels allowed to pass the
  test", default `0.1`) and `requireSameDimensions`, plus a `backstop approve`
  command that "will update your reference files with the results from your
  last test" ([README](https://github.com/garris/BackstopJS/blob/master/README.md)).

### 1.3 Capture on the Rust side: embedded-graphics-simulator

The simulator used by the Rust target stack can export and compare without a
window:

- `EG_SIMULATOR_DUMP=screenshot.png` or `EG_SIMULATOR_DUMP_RAW` exports the
  first `Window::update` and exits.
- `EG_SIMULATOR_CHECK=screenshot.png` / `EG_SIMULATOR_CHECK_RAW` compares that
  first frame with a reference PNG; "If the display content of the first
  `Window::update` call doesn't match the reference image the process exits
  with a non zero exit code".
- `to_rgb_output_image` / `to_grayscale_output_image` return an
  `image::ImageBuffer` for in-process comparison.
- SDL2 can be disabled with `default-features = false` for headless CI
  ([docs.rs](https://docs.rs/embedded-graphics-simulator/latest/embedded_graphics_simulator/)).

### 1.4 Hardware framebuffer capture

- **Fork's UART dump** (`feature/hil`). `TEST_FB_DUMP` replies
  `OK:FB:width:height:chunks` and then emits `fb` events, each carrying
  `argb` hex for 256 pixels; the framebuffer address is read at runtime from
  the LTDC layer register `L1CFBAR` (`0x400168AC`), default size 800 x 480
  ([test_mode.py](https://github.com/Amperstrand/specter-diy/blob/feature/hil/src/test_mode.py)).
  The host side expects a `rgb565` key with 512-pixel chunks
  ([hil_events.py](https://github.com/Amperstrand/specter-diy/blob/feature/hil/test/integration/util/hil_events.py)),
  and the architecture doc describes a fixed `0xD0000000` RGB565 buffer read
  with `machine.mem16`
  ([hil-architecture.md](https://github.com/Amperstrand/specter-diy/blob/feature/hil/docs/hil-architecture.md)).
  Three descriptions, one implementation, and the implementation does not match
  either host-side one. Also note the default 800 x 480 disagrees with the
  480 x 800 LVGL resolution in section 0.
- **OpenOCD over SWD.** `dump_image filename address size`: "Dump size bytes of
  target memory starting at address to the binary file named filename". There
  is also `read_memory address width count ['phys']` for small reads
  ([openocd.texi](https://github.com/openocd-org/openocd/blob/master/doc/openocd.texi)).
  So the flow is: `read_memory 0x400168AC 32 1` to learn the layer address,
  then `dump_image fb.bin <address> <bytes>`.
- **SDL screenshot in the legacy simulator.** Open PR adds
  `SDL.screenshot(filename)`: `SDL_RenderReadPixels`, writes RGB565 to a file,
  returns `(width, height, filename)`
  ([PR #39](https://github.com/diybitcoinhardware/f469-disco/pull/39)). Not
  merged, and lossy (RGB565).
- **Camera rigs.** None found in any surveyed repository. The only
  real-device screenshot confirmation mechanism found is Ragger's
  human-in-the-loop GUI.

---

## 2. What they do well

1. **Ledger separates "what is on screen" into two oracles.** A structured
   event stream (`/events`) answers "which text is displayed" cheaply, and the
   screenshot answers "how does it look". Flow tests use the first; golden
   tests use the second; exact pixel equality is affordable because emulator
   output is deterministic.
2. **Ragger uses one backend interface for emulator and metal**, and degrades
   the metal path to a human rather than pretending to compare pixels.
3. **Jade and Coldcard make the UI transparent to protocol tests.** Jade
   auto-accepts dialogs in CI firmware; Coldcard captures rendered text and
   injects key presses. Both keep pixel testing out of the functional suite.
4. **SeedSigner and Krux keep a replayable recipe for every documentation
   screenshot** (a pytest generator; a text sequence per flow). The gallery is
   reproducible per locale and per device variant.
5. **pixelmatch names the three noise sources separately**: per-pixel
   perceptual threshold, anti-aliased edges, and scattered single pixels
   (handled by windowed counts and masks).
6. **Coldcard's simulator CLI presets device state** (seed, PIN, wallet type,
   keypress sequence) so a test can start two clicks away from the screen
   under test.

---

## 3. What to steal

- Ledger's split: a **screen-text / screen-id oracle** for flow tests and a
  **pixel oracle** only where pixels are the claim.
- Ragger's signature: `compare_screen_with_snapshot(golden, crop, tmp,
  golden_run)` with `golden_run` as an explicit, deliberate mode.
- Krux's sequence files and Coldcard's `--seq` as the user-story format that
  the gallery and the Robot suites share.
- pixelmatch's option set as the comparator contract: `threshold`, `includeAA`,
  `ignoreMask` (status bar, battery, clock), `windowSize`, and "returned count
  vs `width * height`" as the pass rule.
- Coldcard's `movie_start` / `movie_end`: a per-story filmstrip artifact is
  the fastest way for a human to see *where* a flow diverged.
- embedded-graphics-simulator's `EG_SIMULATOR_DUMP` as the zero-code capture
  path for the first Rust screens.

---

## 4. What to avoid

- **Exact equality across implementations.** `getbbox() is None` is right for
  Speculos only because both sides are the same emulator build. Between LVGL
  and embedded-graphics it will fail on every anti-aliased edge.
- **Fuzzy equality everywhere.** `-fuzz 5%` or a global SSIM threshold will
  pass a wrong amount or a missing digit in a small font. Totals hide small,
  important regions.
- **Comparing through a lossy format.** RGB565 capture throws away exactly the
  low bits that anti-aliasing lives in.
- **Capturing while animating.** With 30 ms refresh and animations on, two
  captures of the same screen can differ legitimately.
- **A single global SSIM number as a gate.** dssim itself says values are not
  comparable across tools and the scale changed between versions.
- **Treating a physical-device screenshot path as automated** when it is really
  a human looking at a window (Ragger), or nothing at all.
- **Fixing the fork's host decoder to RGB565.** The firmware side (ARGB8888
  from the LTDC register) is the half that agrees with `LV_COLOR_DEPTH 32`.

---

## 5. A comparator pipeline that fits specte-rs

Three tiers, each with its own pass rule. All comparisons are in ARGB8888 at
480 x 800, after normalising orientation, and only between like targets
(sim-vs-sim, board-vs-board).

| Tier | Used for | Metric | Pass rule (proposal, to be calibrated) |
|---|---|---|---|
| T0 exact | Rust sim today vs Rust sim yesterday (determinism) | differing pixels = 0 outside masks | zero |
| T1 structural | legacy vs Rust, same target kind | pixelmatch-style: per-pixel perceptual threshold, AA ignored, masked regions, windowed count | no window of 16 x 16 px with more than N differing pixels; no differences inside masked-out "must match" regions (amounts, addresses) |
| T2 perceptual | information only | dssim score | none; trend tracked per screen |

Masks come from the spec, not from image analysis: every screen in the
extracted spec carries `ignore` regions (status bar, battery icon, clock) and
`must_match` regions (monospace text of addresses and amounts, QR codes).

"Settled" is defined by the driver: after the last screen event, wait until no
framebuffer change has been observed for K consecutive refresh periods
(K x 30 ms), with a hard timeout; a screen that never settles is reported as
animated and compared at a fixed delay instead.

Capture cost on the board, derived from the baud rate (115200 8N1 is
11,520 bytes/s; the fork's doc says "~11KB/s"):

| Encoding | Bytes for 480 x 800 | Time over UART3 | Source |
|---|---|---|---|
| raw ARGB8888 | 1,536,000 | about 133 s | arithmetic |
| fork's hex-in-JSON (`%08x` per pixel) | about 3.1 MB | about 270 s | arithmetic on the code above |
| OpenOCD `dump_image` over USB | 1,536,000 | not measured in any fetched source | needs a benchmark |

A gallery of 200 screens at 270 s each is about 15 hours over UART. The board
gallery therefore wants OpenOCD, run-length compression (UI screens are mostly
flat colour), or a higher baud rate; the UART path stays for a handful of
spot-check frames.

---

## Steal these five

1. **Speculos `/events` + `/screenshot` split** -> **Robot driver**. Expose
   two observables per target: the screen trace already emitted by the legacy
   simulator on port 8787, and a framebuffer capture; flow suites use the
   first, golden suites the second.
2. **pixelmatch's option set** -> **golden-image comparator**. Implement
   `threshold`, `includeAA`, `ignoreMask`, `windowSize` semantics in the Rust
   comparator and report `diff_count`, worst window and a diff PNG per screen;
   pass rule = counts, never a percentage of the image.
3. **Krux sequences + Coldcard `--seq`** -> **spec extractor**. Store each
   user story as a replayable text sequence with expected screen ids; the same
   file drives the gallery, the trace test and the golden capture.
4. **Mask and region annotations on screens** -> **wireframe renderer**. Every
   screen in the spec JSON gets `ignore` and `must_match` rectangles; the
   renderer draws them in review mode so a human can approve them once.
5. **Ragger's `golden_run` + BackstopJS `approve`** -> **CI gate**. Goldens are
   recorded only by an explicit `--golden-run` against the legacy build,
   stored with source commit and target kind, and any later change to a golden
   file must come with a new recording; CI never writes goldens.

## Open questions

- Is the legacy board's LTDC framebuffer 480 x 800 or 800 x 480 in memory, and
  what is its pitch? The fork's defaults and `lv_conf.h` disagree; the dump
  code should read the layer geometry from the LTDC registers instead of
  hard-coding it.
- Does halting the core over SWD freeze a consistent frame (LTDC keeps
  scanning, CPU stops rendering), or can a `dump_image` still catch a
  half-rendered frame? Needs a measurement on the board.
- What is the real throughput of OpenOCD `dump_image` over the on-board
  ST-Link? No fetched source gives a number.
- Do LVGL-on-SDL and LVGL-on-Chrom-ART produce identical anti-aliased blends?
  If not, legacy sim and legacy board need separate golden sets, and the
  simulator is not a proxy for the device at the pixel level.
- Can the Rust target stack render the legacy 4-bpp glyph bitmaps with
  alpha-blended edges exactly? The embedded-graphics docs fetched for this
  note show text drawn with `MonoTextStyle` and `BinaryColor`, and `ImageRaw`
  with `BinaryColor`, `Rgb888` and `Rgb565`; no alpha-blended glyph example
  appeared in them ([docs.rs](https://docs.rs/embedded-graphics/latest/embedded_graphics/),
  [ImageRaw](https://docs.rs/embedded-graphics/latest/embedded_graphics/image/struct.ImageRaw.html)).
  This may need a custom blend path and should be proven with one screen
  before the gallery is built.
- Which screens are inherently non-deterministic (QR codes with random
  splitting, animated loaders, entropy dialogs), and how are they masked or
  excluded in the ledger?
- Is there any place for a physical camera rig (to check the real panel's
  rendering, gamma, orientation)? Nothing surveyed does it; it would be a
  manual, by-hand check on this host.
- Should the simulator goldens be captured through `SDL.screenshot` (PR #39,
  RGB565), an SDL host-side grab, or a new ARGB8888 path in the udisplay
  driver? Only the last preserves the native format.
