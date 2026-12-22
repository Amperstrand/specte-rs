#!/usr/bin/env python3
"""The camera of the bench, as one photo shows it (#540): a frame of the renderer made to look
as that photo does, set upright again, and the blocks of a hold counted.

    python3 bench_camera.py <frames dir> <out dir>

`<frames dir>` holds `hold-confirm-{before,200,500,980}.png` as `rust/board/render/tests/screens.rs`
writes them (`SPECTE_RENDER_OUT`). Writes, for each frame, `<name>-bench-camera.jpg` (as the
camera would give it) and `<name>-rectified.png` (set upright by the corners of its lit panel),
the two sheets `sheet-bench-camera.png` and `sheet-rectified.png` (the four of each, in the
tree), and says per frame how many blocks it counted. Needs Pillow and numpy.

The model of the camera is fitted to one photo,
`docs/research/experiments/2026-12-09-touch-on-the-panel/01-panel-before-960.jpg`, and is not
the camera. **It counts on the made frames; on a photo of a board it does not, yet**: `corners`
is not right on the one real photo (see its docstring, and "What it does not show" in the
README), and `count` wants rows under the blocks that are empty.
"""
import sys

import numpy as np
from PIL import Image, ImageFilter

PANEL = (480, 800)                                   # the panel, upright
FRAMES = [("hold-confirm-before", 0), ("hold-confirm-200", 2), ("hold-confirm-500", 5), ("hold-confirm-980", 10)]

# The photo: 960 by 720, the board on its side with its top to the left, its 480 px about 330 px
# long (0.69) and tilted 12.8 degrees (the strip of the network, the one clean landmark), its
# 800 px about 650 (0.81), read off a grid over the photo. So a block, 40 by 12 on the panel, is
# about 28 by 10 px in the model's frames. Its response is `respond`, below.
SIDEWAYS = (0.81, 0.69)
TILT_DEG = 12.8
BLUR_PX = 1.6                                        # soft: a guess of about two pixels
NOISE_LEVELS = 4.0

# Its response, a straight piece per channel through what three surfaces of the panel are in
# the photo: the background of the theme, in the gaps between the buttons and under them; a
# button's face; and white, the brightest 2% of the text. On past the ends it runs straight.
PANEL_AT = np.array([[0, 25, 80, 238, 255], [0, 36, 96, 238, 255], [0, 50, 114, 238, 255]], dtype=float)
PHOTO_AT = np.array([[62, 87, 142, 227, 236], [39, 86, 164, 232, 240], [48, 113, 196, 238, 244]], dtype=float)

PANEL_ABOVE = 55.0                                   # of luminance: the made panel is at 96 and above
LEAST_LEVELS = 25.0                                  # under this, a block is not told from the rest


def respond(pixels):
    """The panel's pixels as the camera gives them, one channel at a time."""
    return np.stack([np.interp(pixels[..., c], PANEL_AT[c], PHOTO_AT[c]) for c in range(3)], axis=-1)


def bench_camera(frame, seed, blur=BLUR_PX, noise=NOISE_LEVELS, lift=0.0, gain=1.0):
    """A frame of the renderer, as the camera of the bench would give it. The four knobs are the
    model's, as `sweep.py` turns them: `blur` and `noise` in px and in levels, `lift` moves the
    response, `gain` spreads it about the photo's black. At their defaults the frame is the one
    the model gives."""
    pixels = np.asarray(Image.open(frame).convert("RGB")).astype(float)
    rng = np.random.default_rng(seed)
    shot = respond(pixels) if gain == 1.0 else PHOTO_AT[:, 0] + gain * (respond(pixels) - PHOTO_AT[:, 0])
    shot = shot + lift + rng.normal(0, noise, pixels.shape)
    im = Image.fromarray(np.clip(shot, 0, 255).astype(np.uint8))
    im = im.rotate(90, expand=True)                  # the board lies on its side
    im = im.rotate(-TILT_DEG, expand=True, fillcolor=(20, 16, 12), resample=Image.BICUBIC)
    w, h = im.size
    im = im.resize((int(w * SIDEWAYS[0]), int(h * SIDEWAYS[1])), Image.LANCZOS)
    im = im.filter(ImageFilter.GaussianBlur(blur))
    photo = Image.new("RGB", (960, 720), (12, 10, 8))
    photo.paste(im, (30, 120))
    return photo


def corners(photo):
    """The four corners of the lit panel in a photo: top left, top right, bottom right, bottom
    left, as the photo has them (the panel grey-blue, the rest dark or warm): the outermost
    points of the mask, by x + y and x - y.

    Right on the made frames, where nothing covers the panel. **Not right on a real photo**: on
    the photo of 2026-12-09 the wrap's white glare on the circuit board passes for the panel,
    and this gives (33, 150), (772, 211), (707, 392), (105, 501). Asking for blue beyond red by
    15 instead keeps the mask to the panel there (x from 33 to 705) and is no way out: the
    corners still fall inside the panel where the glare covers a rim ((624, 161) for the top
    right, where the panel's corner is at about (640, 6), on the top edge of the frame), and it
    costs the margin on contrast
    in the made frames, where the count then misses from a contrast of 0.35 (0.22 here). The
    panel's colour wants reading from the frame, as `count` reads its threshold; a rim under
    glare wants the outer edge of the mask, column by column, and a line fitted to it. Neither
    is written here (README, "What it does not show")."""
    a = np.asarray(photo.convert("RGB")).astype(float)
    lum = a.mean(2)
    ys, xs = np.nonzero((lum > PANEL_ABOVE) & (a[:, :, 2] > a[:, :, 0] - 12))
    if not len(xs):
        raise ValueError("the lit panel is not found: nothing in the photo is lit and not warm")
    s, d = xs + ys, xs - ys
    pick = lambda i: (int(xs[i]), int(ys[i]))
    return [pick(s.argmin()), pick(d.argmax()), pick(s.argmax()), pick(d.argmin())]


def rectified(photo):
    """The photo set upright, 480 by 800: the board's top left is the photo's bottom left."""
    tl, tr, br, bl = corners(photo)
    # Image.QUAD takes the source's upper left, lower left, lower right and upper right, of
    # the upright panel.
    data = [v for p in (bl, br, tr, tl) for v in p]
    return photo.transform(PANEL, Image.QUAD, data=data, resample=Image.BICUBIC)


def count(rect, least=LEAST_LEVELS):
    """How many of the ten blocks are lit, and what stands at their centres and between them.
    A block is 40 px wide and 12 tall (`HOLD_BLOCK`, `HOLD_LINE`), in rows 5..17 of the panel:
    the mean of rows 6..16 at its centre is compared to the middle between the empty rows under
    the blocks (20..26: so on the screen of a transaction) and the brightest centre, so that the
    threshold comes from the frame and not from the photo the model was fitted to (where the
    middle is about 175). Less than `least` levels between the two, and nothing is lit."""
    a = np.asarray(rect.convert("RGB")).astype(float).mean(2)
    band = a[6:16].mean(0)
    blocks = [float(band[24 + 48 * k]) for k in range(10)]
    gaps = [float(band[48 * k + 48]) for k in range(9)]
    empty = float(a[20:26].mean())
    top = max(blocks)
    if top - empty < least:
        return 0, blocks, gaps
    return sum(v > empty + (top - empty) / 2 for v in blocks), blocks, gaps


def main(frames, out):
    shot, upright = Image.new("RGB", (960, 720)), Image.new("RGB", (960, 400))
    for i, (name, expect) in enumerate(FRAMES):
        photo = bench_camera(f"{frames}/{name}.png", seed=7 + i)
        photo.save(f"{out}/{name}-bench-camera.jpg", quality=60)
        back = Image.open(f"{out}/{name}-bench-camera.jpg")
        rect = rectified(back)
        rect.save(f"{out}/{name}-rectified.png")
        got, blocks, gaps = count(rect)
        print(f"{name}: counted {got}, expected {expect}; at the block centres "
              + " ".join(f"{v:3.0f}" for v in blocks) + "; between them "
              + " ".join(f"{v:3.0f}" for v in gaps))
        shot.paste(back.resize((480, 360)), ((i % 2) * 480, (i // 2) * 360))
        upright.paste(rect.resize((240, 400)), (i * 240, 0))
    shot.save(f"{out}/sheet-bench-camera.png")
    upright.save(f"{out}/sheet-rectified.png")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
