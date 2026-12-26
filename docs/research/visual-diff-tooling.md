# Visual differential testing: the tools, and the dependencies it adds

Research and decision notes for specte-rs, collected 2026-12-26 in the spike of
`tools/visual/` (the method itself is in `docs/visual-parity.md`; what the ecosystem
offers for A/B presentation was already read in `docs/visual-ab.md` and is not repeated).
Every figure marked *measured* comes from a command in this repository's lane on
2026-12-26; what was only read is marked *read*.

## 1. The question

What the legacy firmware and the port show has to be compared mechanically, at every
step of every story, without a person looking at 1500 pairs of images and without
a camera on the bench. Three needs: a pixel comparison that knows about anti-aliasing,
a structural measure (SSIM), a colour-distance measure (CIEDE2000), and a QR decode to
check that the code on the panel carries the address written beside it.

## 2. What was considered

| option | what it gives | why not, or why |
|---|---|---|
| ImageMagick `compare -metric AE/SSIM` | one number per pair, CLI only | *read*: no anti-aliasing awareness, no mask by region, no structured output; a shell wrapper around it ends up re-doing the pipeline |
| OpenCV (absdiff, `matchTemplate`, phase correlation) | the fastest primitives | *read*: a 60 MB wheel with a patent-encumbered history in `opencv-contrib`; the same primitives are in scipy/numpy for what this needs (labelling, dilation, FFT) |
| odiff, reg-suit, BackstopJS, Resemble.js | browsers' screenshot diffing, HTML reports | *read* (`docs/visual-ab.md`): web-only drivers; the report we want is written by `atlas.py` in 200 lines instead |
| `pixelmatch` (mapbox) | the perceptual pixel diff Playwright uses: colour-distance in a YUV-like space with alpha blending, anti-aliasing detection, a diff image | used: it is the reference implementation of the anti-aliasing-aware pixel diff (7055 stars, pushed 2026-11-24, ISC) |
| scikit-image | SSIM, CIE Lab, CIEDE2000, well tested against the reference implementations | used |
| scipy.ndimage | connected components, binary dilation, Gaussian filter | used (numpy alone would mean writing labelling by hand) |
| zxing-cpp | QR decoding (already a dependency of the gate: `requirements.txt`) | used, nothing added |

## 3. The dependencies, recorded

Versions are the ones pinned in `tools/visual/requirements.txt`, the ones the measurements
of the spike were made with.

| package | version | license | upstream | maintenance (PyPI, fetched 2026-12-26) | used for | trust |
|---|---|---|---|---|---|---|
| scikit-image | 0.26.0 | BSD-3-Clause | github.com/scikit-image/scikit-image (scikit-image.org) | on PyPI since 2012-10-14; latest 0.26.0 on 2026-10-27 | `structural_similarity` (RGB SSIM), `rgb2lab`, `deltaE_ciede2000` | a project of the scientific Python stack; its SSIM and CIEDE2000 are checked against the papers' reference values in its own test-suite |
| pixelmatch (Python) | 0.4.0 | ISC | github.com/whtsky/pixelmatch-py, a port of mapbox/pixelmatch (ISC) | on PyPI since 2019-10-31; latest 0.4.0 on 2026-03-07; one maintainer | the perceptual pixel diff and its diff image | small pure-Python package (`core.py`, 108 lines, and `utils.py`, 170); the algorithm is the one Playwright ships; both files were read: the original's constants and helpers are there as the JavaScript has them (`maxDelta = 35215 * threshold^2`, the YIQ `color_delta`, `antialiased` with `has_many_siblings`, the alpha-blended diff image) |
| scipy | 1.18.1 | BSD-3-Clause (bundles OpenBLAS/LAPACK, BSD; the GCC runtime under its exception) | github.com/scipy/scipy (scipy.org) | on PyPI since 2010; latest 1.18.1 on 2026-12-20 | `ndimage.label`, `binary_dilation`, `gaussian_filter` | a project of the scientific Python stack |
| zxing-cpp | 3.2.2 | Apache-2.0 | github.com/zxing-cpp/zxing-cpp | on PyPI since 2021-05-28; latest 3.2.2 on 2026-12-10 | decoding the QR codes on the panel | already named in `requirements.txt` for the gate's QR evidence (`rust/board/tools/test_qr_evidence.py`) |
| numpy, Pillow | 2.5.5, 13.0.0 | BSD-3-Clause, MIT-CMU | already in `requirements.txt` | | images as arrays | already the gate's |

Licensing fit: all permissive (BSD, ISC, Apache-2.0, MIT); nothing copyleft enters the
tree, and nothing is linked into the firmware: these run on the host, on PNGs.

Alignment with the mission rule: *research a new dependency before using it, and record
license, maintenance status, alignment, licensing fit and trustworthiness*. Done above.
The rule of the house for Go toolchains (one version, decided by the OpenWrt SDK) does
not apply; the Python rule that does apply is `rust/board/tools/test_requirements.py`:
every third-party import of `tools/*.py`, `python/specter_harness/**` and
`rust/board/tools/*.py` must be named in `requirements.txt`. The visual tooling keeps its
imports inside `tools/visual/` (a package the test does not scan) and names its extra in
its own file, so that the gate's virtual environment is not made heavier by a tool the
gate does not run. *Decision for the owner:* either keep the extra apart (as now), or move
the three lines into `requirements.txt`, which also needs `NAME_IN_THE_FILE["skimage"] =
"scikit-image"` in `test_requirements.py` (the import name differs from the package name).

## 4. How far each dependency is trusted, and what checks it

- `tools/visual/test_visual.py` (37 unittest cases, no capture needed) holds the
  measures against known answers on synthetic screens: the same screen twice is the
  same (0 pixels differ, SSIM 1.0), a moved button is `moved`, a taller line `font_size`,
  CIEDE2000 of (5,165,199) against (0,202,241) is above 5, phase correlation finds a
  whole-pixel shift, a synthetic photograph of a screen is rectified to within a pixel.
- `tools/visual.py self-check` holds the whole pipeline against defects put into real
  captures on purpose (`tools/visual/mutate.py`): 12 mutations and one control.

## 5. What was not verified

- The pixelmatch port was read, not audited against the JavaScript original case by case
  (no differential run of the two implementations on the same images); the self-check's
  `control` (an unchanged screen must be `EXACT_MATCH`) and the measured repeatability
  (each side's run against its own repeat) are the evidence that it behaves as expected
  on these panels.
- No camera was on the bench: the optical path (`tools/visual/photo.py`) is calibrated on
  synthetic photographs and says so in its policy file.
