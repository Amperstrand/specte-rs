# Visual A/B presentation of user stories across executors

Question: how does the testing ecosystem show, side by side and over time, what
two implementations of the same user story display, so a reviewer sees the
transitions and where the two diverge?

## What the ecosystem offers

| family | examples | what it gives | fit for us |
|---|---|---|---|
| per-test screenshot assertions | Playwright `toHaveScreenshot` (pixelmatch, `threshold`, `maxDiffPixels`, `mask`), Vitest browser `toMatchScreenshot` | three images per assertion (reference, actual, diff), masks, tolerances; Vitest's UI mode adds an A/B slider | idea only: they drive a browser DOM, we drive two device simulators over a step protocol |
| scenario runners with an HTML diff report | BackstopJS (Resemble.js, `misMatchThreshold`), reg-suit | reference / test / diff panels with a scrubber to compare before and after, driven from a config | closest to the report we want; web-only and BackstopJS has had no release since 2024 |
| hosted review workflows | Percy, Chromatic, Argos, Applitools | approval UI, history, baselines rendered remotely so they do not depend on the CI OS | needs an account and a web page; firmware frames never go there |
| Robot Framework capture | built-in `Screenshot` library, ScreencapLibrary | `Take Screenshot` into the log directory; WebM video and GIF recording embeddable in `log.html` | usable to put recordings inside Robot logs; for the legacy simulator it would record the same X display our tool grabs |

Two findings from published comparisons matter more than the tools: default
tolerances fail in opposite directions (a zero tolerance flags a timestamp,
a 0.1% ratio hides a real regression), and baselines are only valid on the
environment that made them. Both argue for explicit masks of dynamic content
and for never comparing frames across machines.

Sources: Playwright visual comparisons (playwright.dev/docs/test-snapshots),
Vitest browser visual regression testing (vitest.dev/guide/browser/visual-regression-testing),
BackstopJS and tool comparisons (diffy.website/blog/visual-regression-testing-tools,
renderscreenshot.com/blog/best-visual-regression-testing-tools,
uiverify.ai/blog/open-source-visual-regression-testing-tools),
ScreenCapLibrary (github.com/rticau/ScreenCapLibrary, rticau.github.io/ScreenCapLibrary).

## What we built

`tools/ab_report.py` replays a story on two executors through the existing
harness (default A = the legacy firmware in its simulator, B = the Rust port
on its loopback) and writes `build/ab/<story>/index.html`:

- a **filmstrip**: one frame per step, A above B, so the transitions read left
  to right;
- per step: both screens with an **A/B slider** and a **blink** toggle, a
  **diff image** (differing pixels in magenta, BackstopJS style) with the
  percentage of pixels that differ, the snapshot each executor reported and
  what the story expected;
- **screen recordings**: A is a live capture of the simulator display
  (`ffmpeg -f x11grab` on its private X server), B is built from its step
  frames, and a side-by-side video retimes both so every step starts at the
  same moment;
- an index over all stories with mean and worst diff per story.

`--max-diff P` turns the percentage into a gate. By default it is not one:
pixel identity is not a goal of the project (`docs/parity.md`); the diff is a
review aid for look and feel, and the numbers are dominated by toolkit
differences (font, anti-aliasing) until the port renders the same widgets.

First run (`crawl.009`, the wallet address story, 9 steps): mean 25%, worst
66% at the wallet screen, because the port does not render the QR code, the
address or the arrow buttons yet; the PIN screens lack the keypad, the
recovery screen lacks the word table; the menus are nearly identical apart
from the font. The run also exposed a parity detail: the legacy wallet title
carries an LVGL recolor directive (`#708092` plus a glyph) that is a colour,
not text, and the port was printing it.

## Where it goes next

- Masks for dynamic content (mnemonic words, addresses, QR codes) before the
  percentage is used as a gate.
- Call the report from the Robot keyword that saves a failing story's trace,
  so every red story comes with its A/B page; ScreencapLibrary if recordings
  should live inside `log.html`.
- A third column for the spec model's own rendering once the wireframes are
  generated from the same view model.
