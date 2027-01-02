# The photo of 2026-12-09 through the board package's camera bench (2026-12-26)

**What this is.** No board was touched. The one real photograph of the panel that the tree
holds, `2026-12-09-touch-on-the-panel/01-panel-before-960.jpg` (the main menu), with what the
firmware drew beside it, `menu-frame.png`, was put through the camera tools of the board
package (`embassy-stm32f469i-disco`, `tools/panel-cam/`, pull request #85), to see what they
say of a photo of this jig before #546 takes them to the board. The numbers are in
`2026-12-26-the-photo-of-2026-12-09-through-the-camera-bench/bench.json`; the pictures beside each other
in `2026-12-26-the-photo-of-2026-12-09-through-the-camera-bench/side-by-side.jpg`; and
`2026-12-26-the-photo-of-2026-12-09-through-the-camera-bench/01-rectified-by-hand.jpg` is the
photograph as rectified (`panelmeasure.rectify`, with the quad of `bench.json`), black where the
photograph ends.

**Where it was read.** The record's commit sits on `e072cd14`, `main` of 2026-12-26; the
photograph's folder is the one `653c63d` added on 2026-12-09, untouched since, and the firmware
in the photograph was `main` at `1e76e9e`, as that day's record says. The tools are those of the
package's `panel-cam/optical-hil`, the branch of its #85, as of `e0768e3`, its head when the
record was committed: `panelmeasure.py` and `opticalhil.py` are the same at the branch's head
`da234ce`, where every number was taken again on 2027-01-01.

The tools were made on a dark bench, a phone above the panel and the panel the only light, and
they look for the panel's lit rectangle first. This jig is another thing: the room is lit, the
board lies on its side under a wrap that throws highlights, and the camera sees the panel from
aside.

## What was seen

**The panel is not found by its light.** `panelmeasure.find_panel` takes, at its default
threshold, the wrap's highlight: 0.7 per cent of the frame, a patch 87 by 70 px across its
corners at the top right. Its threshold is a level on the brightest channel of a pixel, 0 to 255
in this photograph, and the default is 0.92 of the frame's top brightness, the 99.9th percentile
of that channel (`panelmeasure.py:76-85`): 234.6 where the top is 255. Lowered to 0.9 or 0.8 of
the top brightness, it still takes the highlight, 0.9 and 1.6 per cent of the frame. Only the
levels 0.9 and 0.8 themselves, which the CLI's `--threshold` takes (`panelmeasure.py:374`), take
the whole frame, the room being lit. That is the same wall `bench_camera.py`'s `corners` hit on
this photo (#543): a rig from the lit region is for the dark bench, not for this one.

**With the panel's rims read by hand, the photo is the framebuffer's picture.** Four corners
read on a grid by eye (the two ends of the network's strip and the far rim; the corner at
(635, -25), the framebuffer's bottom right, lies outside the photograph), and the photo laid on
the 480 by 800 of the framebuffer:

| | |
|---|---|
| the photograph against `menu-frame.png`, the package's coarse agreement (its `same` is 0.80) | **0.88**, `same` |
| the render moved onto the photograph (phase correlation) | 2 and 9 px, the quad's own error: read by eye, it is bound to no fraction of a pixel |
| the channels' order (`panelmeasure.channel_order`) | RGB, by 0.0008 over RBG (0.5918 against 0.5910): not told apart |
| the two photographs after the tap (`04-panel-after-tap-960.jpg`, `05-panel-final-960.jpg`), rectified with the same quad, against the menu | 0.05 and 0.097, not `same`: other screens, as the console says |

The agreement is a correlation: the two as pictures of 6 px cells, softened, compared over the
panel's middle with the photograph allowed one cell either way (`opticalhil.py:559-591`); 0.80 is
the package's `AGREE`. The shift is in integer pixels of the rectified picture, where a cell is 6.

So on 2026-12-09 the panel showed what the firmware had drawn, as far as a picture of 6 px
cells can say: nothing of it blank, and nothing moved but the quad's 2 and 9 px. A still of one
screen says nothing of tearing.

**And the menu is a mirror to the camera.** The render held up to a mirror agrees with the
photograph 0.86, as drawn 0.88; upside down, 0.22. The main menu is the same from left to right
as from right to left (buttons across the width, a centred question), and at 0.74 of a camera
pixel to one of the panel's, soft by two, the letters are what is left to tell the two apart,
and they do not. #546's second look asks for *nothing mirrored*: **the first screen as it is
cannot answer that**, by this measure. Two things can: the phase correlation's peak, 4.2
against the render as drawn and 1.95 against the mirror; or a mark that is in one corner and no
other, by design.

## What it does not show

- Not #546. Nothing was flashed, no console opened, no photograph taken: every step there is
  Tier D and takes the owner's word (`docs/verification.md`), and the camera of the jig points
  down (#541); a photo of the bench today would be `SKIP`.
- Not whether the image of `main` on BSP `v0.3.0` shows its panel. The firmware of 2026-12-09
  was another build, `main` at `1e76e9e`.
- Nothing at the panel's pixel pitch, and no colour: the numbers are as this camera sees them.

## What it proposes for #546 and #541

1. **A card with markers, shown on demand.** The board package's `hil-screens` draws the
   calibration card: four ArUco markers in the corners and one in the middle that names the run
   (`hil-screens/src/calib.rs`; `panelrig.py`'s docstring). The crate is in `v0.3.0`, the pin of
   #544; the card is not: it came with `cd96d84` on `panel-cam/optical-hil`, the branch of the
   package's #85, and is not in the package's `main` (`ab37be5`, 2026-12-30). A console command
   that shows it for a few seconds gives the camera a rig solved to a quarter of a pixel
   (`panelrig.py calibrate`; `panelaudit.py`'s docstring), with the roll and the mirror bound by
   the markers, and the "nothing mirrored" of #546 becomes a line of the solver's, not of a
   person's eye.
2. **Photograph against photograph.** With a rig, the package's `panelaudit.py` compares each
   screen of #546 with the same screen of the run of 2026-12-10, and `opticalhil.py check`
   refuses what may not be judged: the frame's account, the camera against the rig, a lit edge
   on all four sides.
3. **A screen made for the camera where the camera must read.** The hold's blocks were made so
   (#540); a corner mark on the first screen would be the same rule applied once more, if the
   owner wants the first screen itself to answer "mirrored" without a console command.

## To run it again

From the root of this tree, because the block reads `docs/research/` of this tree, and with the
package's `tools/panel-cam` on the path, because it imports `panelmeasure` and `opticalhil` from
there (`opticalhil.py` finds its own neighbours, `opticalhil.py:36-40`). The package has no
`requirements.txt` and pins no versions; its CI installs `numpy pillow
opencv-python-headless scikit-image` on Python 3.12 (`.github/workflows/ci.yml:111-115`), and
`opticalhil.py` imports scipy as well (`opticalhil.py:34`). This tree's `requirements.txt` has
numpy and Pillow only. The numbers were taken again on 2027-01-01 with Python 3.12.14, numpy
2.6.0, Pillow 13.0.0, opencv-python-headless 5.1.0, scikit-image 0.26.0 and scipy 1.18.1, and
on 2026-12-28 by the review with the package's own `.venv` (Python 3.12.3): the same numbers.

```sh
PYTHONPATH=<the package>/tools/panel-cam python3 - <<'EOF'
import numpy as np, panelmeasure as pm, opticalhil as oh
from PIL import Image
d = "docs/research/experiments/2026-12-09-touch-on-the-panel/"
img, ref = Image.open(d + "01-panel-before-960.jpg").convert("RGB"), Image.open(d + "menu-frame.png").convert("RGB")
print(pm.find_panel(img))                                   # the wrap's highlight, not the panel
quad = [(108, 500), (33, 150), (635, -25), (710, 400)]      # TL, TR, BR, BL: read by eye on a grid
t, _ = pm.rectify(img, quad)
T, R = np.asarray(t), np.asarray(ref)
M, U = np.asarray(ref.transpose(Image.FLIP_LEFT_RIGHT)), np.asarray(ref.transpose(Image.ROTATE_180))
print(oh.agrees(T, R), oh.agrees(T, M), oh.agrees(T, U))            # reach 1: as drawn, mirrored, upside down
print(oh.agrees(T, R, 0), oh.agrees(T, M, 0), oh.agrees(T, U, 0))   # reach 0: no cell either way
print(pm.shift(t, ref), pm.shift(t, ref.transpose(Image.FLIP_LEFT_RIGHT)))  # (dx, dy, the peak)
print(pm.channel_order(t, ref))                                     # (the order, its correlation, its margin)
for n in ("04-panel-after-tap-960.jpg", "05-panel-final-960.jpg"):
    print(n, oh.agrees(np.asarray(pm.rectify(Image.open(d + n).convert("RGB"), quad)[0]), R))
top = np.percentile(np.asarray(img).max(axis=2), 99.9)
print(top, pm.find_panel(img, 0.9 * top), pm.find_panel(img, 0.8 * top))  # of the top brightness: the highlight still
print(pm.find_panel(img, 0.9), pm.find_panel(img, 0.8))                  # the levels themselves: the whole frame
EOF
```

Refs #546, #541, #543, #544. The package's bench: `embassy-stm32f469i-disco`, `docs/panel-cam.md`
(as of `da234ce` of `panel-cam/optical-hil`).
