# The photo of 2026-12-09 through the board package's camera bench (2026-12-26)

**What this is.** No board was touched. The one real photograph of the panel that the tree
holds — `../2026-12-09-touch-on-the-panel/01-panel-before-960.jpg`, the main menu, with what
the firmware drew beside it, `menu-frame.png` — was put through the camera tools of the board
package (`embassy-stm32f469i-disco`, `tools/panel-cam/`, pull request #85), to see what they
say of a photo of this jig before #546 takes them to the board. The numbers are in
`2026-12-26-the-photo-of-2026-12-09-through-the-camera-bench/bench.json`; the pictures beside each other
in `2026-12-26-the-photo-of-2026-12-09-through-the-camera-bench/side-by-side.jpg`.

**Where it was read.** The record's commit sits on `e072cd14`, `main` of 2026-12-26; the
photograph's folder is the one `653c63d` added on 2026-12-09, untouched since, and the firmware
in the photograph was `main` at `1e76e9e`, as that day's record says. The tools are those of the
package's `panel-cam/optical-hil`, the branch of its #85, as of `e0768e3`, its head when the
record was committed: `panelmeasure.py` and `opticalhil.py` are the same at the branch's head
`da234ce`, where every number was taken again on 2027-01-01.

The tools were made on a dark bench — a phone above the panel, the panel the only light — and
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
read on a grid by eye — the two ends of the network's strip and the far rim, the top right
corner lying outside the photograph — and the photo laid on the 480 by 800 of the framebuffer:

| | |
|---|---|
| the photograph against `menu-frame.png`, the package's coarse agreement (its `same` is 0.80) | **0.88**, `same` |
| the render moved onto the photograph (phase correlation) | 2 and 9 px — the quad's own error: nothing bound it to a tenth of a pixel |
| the channels' order | RGB |
| the two photographs after the tap, against the menu | 0.05 and 0.10: other screens, as the console says |

So on 2026-12-09 the panel showed what the firmware had drawn, as far as a picture of 6 px
cells can say, and nothing of it was shifted, blank or torn by more than those cells.

**And the menu is a mirror to the camera.** The render held up to a mirror agrees with the
photograph 0.86, as drawn 0.88; upside down, 0.22. The main menu is the same from left to right
as from right to left — buttons across the width, a centred question — and at 0.74 of a camera
pixel to one of the panel's, soft by two, the letters are what is left to tell the two apart,
and they do not. #546's second look asks for *nothing mirrored*: **the first screen as it is
cannot answer that**, by this measure. Two things can: the phase correlation's peak, 4.2
against the render as drawn and 1.9 against the mirror; or a mark that is in one corner and no
other, by design.

## What it does not show

- Not #546. Nothing was flashed, no console opened, no photograph taken: every step there is
  Tier D and takes the owner's word (`docs/verification.md`), and the camera of the jig points
  down (#541) — a photo of the bench today would be `SKIP`.
- Not whether the image of `main` on BSP `v0.3.0` shows its panel. The firmware of 2026-12-09
  was another build.
- Nothing at the panel's pixel pitch, and no colour: the numbers are as this camera sees them.

## What it proposes for #546 and #541

1. **A card with markers, shown on demand.** The board package's `hil-screens` — in the package
   since `v0.3.0`, the pin of #544 — draws the calibration card: ArUco markers at the corners and a
   run marker in one corner. A console command that shows it for a few seconds gives the
   camera a rig solved to a tenth of a pixel (`panelrig.py calibrate`), with the roll and the
   mirror bound by the markers — and the "nothing mirrored" of #546 becomes a line of the
   solver's, not of a person's eye.
2. **Photograph against photograph.** With a rig, the package's `panelaudit.py` compares each
   screen of #546 with the same screen of the run of 2026-12-10, and `opticalhil.py check`
   refuses what may not be judged: the frame's account, the camera against the rig, a lit edge
   on all four sides.
3. **A screen made for the camera where the camera must read.** The hold's blocks were made so
   (#540); a corner mark on the first screen would be the same rule applied once more, if the
   owner wants the first screen itself to answer "mirrored" without a console command.

## To run it again

In the board package's `tools/panel-cam`, with its `requirements.txt`:

```sh
python3 - <<'EOF'
import numpy as np, panelmeasure as pm, opticalhil as oh
from PIL import Image
d = "docs/research/experiments/2026-12-09-touch-on-the-panel/"
img, ref = Image.open(d + "01-panel-before-960.jpg").convert("RGB"), Image.open(d + "menu-frame.png").convert("RGB")
print(pm.find_panel(img))                                   # the wrap's highlight, not the panel
quad = [(108, 500), (33, 150), (635, -25), (710, 400)]      # TL, TR, BR, BL: read by eye on a grid
t, _ = pm.rectify(img, quad)
print(oh.agrees(np.asarray(t), np.asarray(ref)), oh.agrees(np.asarray(t), np.asarray(ref.transpose(Image.FLIP_LEFT_RIGHT))))
EOF
```

Refs #546, #541, #543, #544. The package's bench: `embassy-stm32f469i-disco`, `docs/panel-cam.md`
(as of `da234ce` of `panel-cam/optical-hil`).
