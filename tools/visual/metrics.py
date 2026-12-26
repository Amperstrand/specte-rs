"""The measures of two images of one screen: pixels, structure, colour, legibility, codes.

Everything here is a function of two arrays of pixels (RGB, 8 bit) and says nothing about what
is allowed: that is the policy's (policy.py). Three libraries do what they are established
for: `pixelmatch` (the perceptual pixel comparison Playwright uses, with its detection of
anti-aliasing), `scikit-image` (the structural similarity of Wang et al., and the colour
difference CIEDE2000), `scipy` (connected regions). Nothing measures colour as a distance in
RGB: a difference of colours is ΔE2000 in CIE Lab.

The structure is read as *elements*: what stands out from the background, joined into the
things a person sees (a button with its label, a line of text, a bar, a code). Where the
elements are is compared, not how their letters are drawn, because the fonts are free
(docs/parity.md): the legacy draws Roboto Condensed anti-aliased, the port a pixel font.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
def _dependency(name: str):
    try:
        return __import__(name)
    except ImportError:
        raise SystemExit(f"visual: {name} is not installed (requirements.txt names zxing-cpp; "
                         "tools/visual/requirements.txt the rest)") from None


try:
    from scipy import ndimage
    from skimage.color import deltaE_ciede2000, rgb2lab
    from skimage.metrics import structural_similarity
except ImportError as e:      # the extra of the visual tooling, tools/visual/requirements.txt
    raise SystemExit(f"visual: {e.name} is not installed; the visual tooling needs what "
                     "tools/visual/requirements.txt names: uv pip install --python .venv/bin/python "
                     "-r tools/visual/requirements.txt") from None

PANEL = (480, 800)          # width, height, the panel both firmwares drive
INK_DISTANCE = 28           # a channel this far from the background is ink
JOIN = (5, 9)               # how far ink is joined: a line of text is one thing, two lines are two
BLOCK_FILL = 0.70           # an element this full of ink is a block (a button, a bar), not a line


# ------------------------------------------------------------------ loading
def load(path) -> np.ndarray:
    """The image as RGB, whatever its file says (the grabs of the legacy simulator are palettes)."""
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def soften(img: np.ndarray, sigma: float) -> np.ndarray:
    """The image as through a lens that blurs by `sigma` pixels: what a photograph and the
    render it is held against are both made into, so that the softness of the one is the
    softness of the other and what is left to differ is what is drawn, not how sharp."""
    if not sigma:
        return img
    from scipy.ndimage import gaussian_filter

    soft = gaussian_filter(img.astype(np.float64), (sigma, sigma, 0))
    return np.clip(soft + 0.5, 0, 255).astype(np.uint8)


def flatten(img: np.ndarray, sigma: float = 40.0) -> np.ndarray:
    """The image with its lighting evened out: every pixel scaled by how light the background
    around it is against the whole background (a spot of glare on a photograph is a slope of
    brightness over the background, and would be taken for ink; a render is even already, and
    is left as it is, to within a rounding). The light is estimated on the background alone:
    what is drawn on it (a white card, a button) is not the light of the room, and is left
    out of the estimate, or the room would look brighter around every bright thing."""
    from scipy.ndimage import binary_dilation, gaussian_filter

    data = img.astype(np.float64)
    lum = data.mean(axis=2)
    bg = np.median(np.concatenate([lum[8:-6, :6].ravel(), lum[8:-6, -6:].ravel(), lum[-6:, :].ravel()]))
    content = binary_dilation(np.abs(lum - bg) > 20, iterations=3)
    weight = (~content).astype(np.float64)
    light = gaussian_filter(lum * weight, sigma) / np.maximum(gaussian_filter(weight, sigma), 1e-3)
    light = np.where(gaussian_filter(weight, sigma) > 0.05, light, bg)
    scale = np.clip(bg / np.maximum(light, 1.0), 0.5, 2.0)
    return np.clip(data * scale[..., None] + 0.5, 0, 255).astype(np.uint8)


def qr_mask(img: np.ndarray) -> np.ndarray | None:
    """Where the codes are on the screen: the pixels of a code are not what is judged (what
    it decodes to is), and in a photograph they are the least faithful pixels of all."""
    boxes = [c["bbox"] for c in qr_payloads(img) if c.get("bbox")]
    if not boxes:
        return None
    mask = np.zeros(img.shape[:2], dtype=bool)
    for x0, y0, x1, y1 in boxes:
        mask[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = True
    return mask


def capture_problems(img: np.ndarray, panel: tuple[int, int] = PANEL) -> list[str]:
    """Why an image cannot be compared as the panel it says it is (an empty list: it can)."""
    h, w = img.shape[:2]
    problems = []
    if (w, h) != tuple(panel):
        problems.append(f"resolution {w}x{h} is not the panel's {panel[0]}x{panel[1]}")
    if w * h > 0 and bool((img == img[0, 0]).all()):
        problems.append("one colour only: nothing is drawn")
    return problems


# ------------------------------------------------------------------- pixels
def perceptual_diff(a: np.ndarray, b: np.ndarray, threshold: float = 0.1, include_aa: bool = True):
    """The pixels that differ perceptually (`pixelmatch`): their mask, their count, and the
    image pixelmatch draws (red where they differ, yellow where only anti-aliasing does)."""
    _dependency("pixelmatch")
    from pixelmatch import pixelmatch

    h, w = a.shape[:2]
    ra = np.dstack([a, np.full((h, w), 255, np.uint8)])
    rb = np.dstack([b, np.full((h, w), 255, np.uint8)])
    out = [0] * (w * h * 4)
    count = pixelmatch(ra.flatten().tolist(), rb.flatten().tolist(), w, h, out,
                       threshold=threshold, includeAA=include_aa)
    drawn = np.asarray(out, dtype=np.uint8).reshape(h, w, 4)
    changed = (drawn[..., 0] == 255) & (drawn[..., 1] == 0)
    return changed, count, drawn[..., :3].copy()


def changed_mask(a: np.ndarray, b: np.ndarray, channel_threshold: int = 32) -> np.ndarray:
    """The pixels where a channel differs by more than `channel_threshold` (what the harness's
    screenshot keyword measures). No perceptual colour model: for repeatability, where the two
    images are of one implementation and any difference at all is the finding."""
    return np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > channel_threshold


def ssim(a: np.ndarray, b: np.ndarray) -> tuple[float, np.ndarray]:
    """The mean structural similarity of the two images and its map (skimage, RGB channels)."""
    score, full = structural_similarity(a, b, channel_axis=2, data_range=255, full=True)
    return float(score), full.mean(axis=2)


def max_channel_diff(a: np.ndarray, b: np.ndarray) -> int:
    return int(np.abs(a.astype(np.int16) - b.astype(np.int16)).max())


# ------------------------------------------------------------------- colour
def palette(img: np.ndarray, min_fraction: float = 0.0, min_pixels: int = 0) -> list[dict]:
    """The colours that cover something of the image, most of it first. A colour is kept when
    it covers `min_fraction` of the image or at least `min_pixels` of it: the text of a font
    without anti-aliasing covers few pixels, and is a colour of the screen all the same."""
    flat = img.reshape(-1, 3)
    colours, counts = np.unique(flat, axis=0, return_counts=True)
    order = np.argsort(-counts)
    total = flat.shape[0]
    return [{"rgb": [int(c) for c in colours[i]], "fraction": float(counts[i] / total), "pixels": int(counts[i])}
            for i in order if counts[i] / total >= min_fraction or counts[i] >= min_pixels]


def background(img: np.ndarray) -> np.ndarray:
    """The colour the screen is where nothing is drawn: the median of its margins (the left,
    the right and the bottom ones; the top carries the bar of state). The colour most of the
    pixels have would do on a render and fails on a photograph, where noise and glare spread
    one colour over many and a saturated white stays one."""
    h, w = img.shape[:2]
    ring = np.concatenate([img[8:-6, :6].reshape(-1, 3), img[8:-6, -6:].reshape(-1, 3), img[-6:, :].reshape(-1, 3)])
    return np.rint(np.median(ring, axis=0)).astype(np.int16)


def delta_e(rgb_a, rgb_b) -> float:
    """CIEDE2000 between two RGB colours (0: the same; 1: the just noticeable difference)."""
    lab = rgb2lab(np.asarray([[rgb_a, rgb_b]], dtype=np.float64) / 255.0)
    return float(deltaE_ciede2000(lab[:, 0], lab[:, 1])[0])


def palette_compare(pal_a: list[dict], pal_b: list[dict]) -> list[dict]:
    """Every colour of `pal_a` with its nearest of `pal_b` and how far it is (ΔE2000)."""
    if not pal_a or not pal_b:
        return []
    lab_b = rgb2lab(np.asarray([e["rgb"] for e in pal_b], dtype=np.float64) / 255.0)
    lab_a = rgb2lab(np.asarray([e["rgb"] for e in pal_a], dtype=np.float64) / 255.0)
    out = []
    for n, entry in enumerate(pal_a):
        distances = deltaE_ciede2000(np.repeat(lab_a[n][None, :], len(lab_b), axis=0), lab_b)
        best = int(np.argmin(distances))
        out.append({**entry, "nearest": pal_b[best]["rgb"], "nearest_fraction": pal_b[best]["fraction"],
                    "de": round(float(distances[best]), 3)})
    return out


def luminance(rgb) -> float:
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2])


def contrast_ratio(rgb_a, rgb_b) -> float:
    la, lb = luminance(rgb_a), luminance(rgb_b)
    hi, lo = max(la, lb), min(la, lb)
    return float((hi + 0.05) / (lo + 0.05))


def legibility(img: np.ndarray, bg, elements: list[dict], min_h: int = 9) -> dict:
    """Is what is drawn readable? Of the lines of text (elements that are not blocks): the
    colour most of their ink has, its contrast against the background as a WCAG contrast
    ratio, and how tall they stand (the height of a line's letters, roughly).

    Said of one image: both implementations are asked this separately, and a screen whose
    text does not stand out from its background is a finding on its own, whoever draws it."""
    lines = [e for e in elements if e["kind"] == "ink" and e["w"] >= 12 and e["h"] >= min_h]
    if not lines:
        return {"text_contrast": None, "text_color": None, "bg": [int(c) for c in bg], "line_height": None}
    contrasts = [(round(contrast_ratio(e["color"], [int(c) for c in bg]), 2), e["color"], e["area"])
                 for e in lines if e["area"] >= 30]
    if not contrasts:
        contrasts = [(round(contrast_ratio(e["color"], [int(c) for c in bg]), 2), e["color"], e["area"]) for e in lines]
    worst = min(contrasts, key=lambda c: c[0])          # the text that stands out least is what is judged
    return {"text_contrast": worst[0], "text_color": [int(c) for c in worst[1]], "bg": [int(c) for c in bg],
            "line_height": int(np.median([e["h"] for e in lines]))}


# ----------------------------------------------------------------- structure
def ink_mask(img: np.ndarray, bg, distance: int = INK_DISTANCE) -> np.ndarray:
    return np.abs(img.astype(np.int16) - bg).max(axis=2) > distance


def _is_block(w: int, h: int, fill: float) -> bool:
    return fill >= BLOCK_FILL and w >= 24 and h >= 12


def _lines(words: list[dict], gap: int) -> list[dict]:
    """The words on one line, as one thing: words whose heights overlap and that lie within
    `gap` of each other horizontally."""
    parent = list(range(len(words)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, p in enumerate(words):
        for j in range(i + 1, len(words)):
            q = words[j]
            if q["bbox"][0] - p["bbox"][2] > gap and p["bbox"][0] - q["bbox"][2] > gap:
                continue
            overlap = min(p["bbox"][3], q["bbox"][3]) - max(p["bbox"][1], q["bbox"][1])
            if overlap >= 0.5 * min(p["h"], q["h"]):
                parent[root(j)] = root(i)
    groups: dict[int, list[dict]] = {}
    for i, p in enumerate(words):
        groups.setdefault(root(i), []).append(p)
    out = []
    for members in groups.values():
        x0 = min(m["bbox"][0] for m in members)
        y0 = min(m["bbox"][1] for m in members)
        x1 = max(m["bbox"][2] for m in members)
        y1 = max(m["bbox"][3] for m in members)
        area = sum(m["area"] for m in members)
        w, h = x1 - x0, y1 - y0
        colour = np.average([m["color"] for m in members], axis=0, weights=[m["area"] for m in members])
        out.append({"bbox": [x0, y0, x1, y1], "w": w, "h": h, "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                    "fill": round(area / max(1, w * h), 3), "area": area, "kind": "ink",
                    "color": [int(round(c)) for c in colour], "words": len(members)})
    return out


def elements(img: np.ndarray, bg, exclude: np.ndarray | None = None, distance: int = INK_DISTANCE,
             word_gap: int = 24) -> list[dict]:
    """What stands out from the background, as things a person sees: a block (a button with its
    label, a bar, a panel) or a line of text (a label, a title, a row of figures). Each one its
    box, how full of ink the box is, and its colour, top to bottom.

    `exclude` is not looked at: what moves between two captures of one implementation (the
    digits of a shuffled keypad, words drawn at random) is nobody's difference."""
    ink = ink_mask(img, bg, distance)
    if exclude is not None:
        ink &= ~exclude
    labels, _ = ndimage.label(ndimage.binary_dilation(ink, structure=np.ones((3, 3), bool)))
    words, blocks = [], []
    for k, box in enumerate(ndimage.find_objects(labels), 1):
        if box is None:
            continue
        part = ink[box] & (labels[box] == k)
        ys, xs = np.nonzero(part)
        if ys.size == 0:
            continue
        y0, x0 = box[0].start + int(ys.min()), box[1].start + int(xs.min())
        y1, x1 = box[0].start + int(ys.max()) + 1, box[1].start + int(xs.max()) + 1
        w, h = x1 - x0, y1 - y0
        area = int(ys.size)
        entry = {"bbox": [x0, y0, x1, y1], "w": w, "h": h, "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                 "fill": round(area / max(1, w * h), 3), "area": area,
                 "color": [int(round(c)) for c in img[box][part].mean(axis=0)]}
        (blocks if _is_block(w, h, entry["fill"]) else words).append(entry)
    for b in blocks:
        b["kind"], b["words"] = "block", 1
    return sorted(blocks + _lines(words, word_gap), key=lambda e: (e["bbox"][1], e["bbox"][0]))


def match_elements(ea: list[dict], eb: list[dict], position_px: float, dimension: float,
                   font_size: float, judge_text_width: bool = False) -> dict:
    """The elements of `ea` against those of `eb`: each one with the one of its kind nearest
    to it. Within the tolerances they are the same thing drawn twice (how wide a line of text
    came out is the font's, and is not judged: the fonts are free); apart in the middle they
    moved; a line of text apart in height is in another size of font (the height of its
    letters is what a font size is; said before a move, which follows from it), a block
    apart in size was resized; so is a line of text apart in width where the fonts are not
    free to differ (`judge_text_width`: a candidate of the port against the port, two
    captures of one implementation, a photograph: there a line that is not as long as it was
    has lost its end). What has no counterpart is missing on the one side and extra on the
    other."""
    pairs = []
    used_b: set[int] = set()
    for ia, a in enumerate(ea):
        best, cost = None, None
        for ib, b in enumerate(eb):
            if ib in used_b or b["kind"] != a["kind"]:
                continue
            dx, dy = b["cx"] - a["cx"], b["cy"] - a["cy"]
            if abs(dx) > 4 * position_px or abs(dy) > 4 * position_px:
                continue
            c = ((dx / position_px) ** 2 + (dy / position_px) ** 2
                 + abs(b["h"] - a["h"]) / max(a["h"], 1))
            if cost is None or c < cost:
                best, cost = ib, c
        if best is None:
            pairs.append({"a": ia, "b": None, "status": "a_only", "dx": None, "dy": None,
                          "dw": None, "dh": None, "dw_rel": None, "dh_rel": None})
            continue
        used_b.add(best)
        b = eb[best]
        dx, dy = b["cx"] - a["cx"], b["cy"] - a["cy"]
        dw, dh = b["w"] - a["w"], b["h"] - a["h"]
        if a["kind"] == "ink" and abs(dh) > max(2.0, font_size * a["h"]):
            status = "font_size"        # said first: where the line is follows from its size
        elif abs(dx) > position_px or abs(dy) > position_px:
            status = "moved"
        elif (a["kind"] == "block" and (abs(dw) > max(4.0, dimension * a["w"])
                                        or abs(dh) > max(2.0, dimension * a["h"]))) \
                or (a["kind"] == "ink" and judge_text_width and abs(dw) > max(8.0, dimension * a["w"])):
            status = "resized"
        else:
            status = "same"
        pairs.append({"a": ia, "b": best, "status": status, "dx": round(dx, 1), "dy": round(dy, 1),
                      "dw": int(dw), "dh": int(dh),
                      "dw_rel": round(dw / max(a["w"], 1), 3), "dh_rel": round(dh / max(a["h"], 1), 3)})
    extra = [{"a": None, "b": ib, "status": "b_only", "dx": None, "dy": None, "dw": None, "dh": None,
              "dw_rel": None, "dh_rel": None} for ib in range(len(eb)) if ib not in used_b]
    return {"pairs": pairs + extra}


def regions(mask: np.ndarray, min_area: int = 12) -> list[dict]:
    """The connected regions of a mask, largest first: their boxes and areas."""
    labels, count = ndimage.label(ndimage.binary_dilation(mask, structure=np.ones((3, 3), bool)))
    out = []
    for k, box in enumerate(ndimage.find_objects(labels), 1):
        if box is None:
            continue
        area = int(((labels[box] == k) & mask[box]).sum())
        if area < min_area:
            continue
        out.append({"bbox": [box[1].start, box[0].start, box[1].stop, box[0].stop], "area": area})
    return sorted(out, key=lambda r: -r["area"])


def union_mask(masks: list[np.ndarray], dilate: int = 3) -> np.ndarray:
    """What differs between captures of one implementation, grown to cover the things that
    differ whole (a digit, a word), not only the pixels that happened to change."""
    if not masks:
        return np.zeros((0, 0), bool)
    total = np.zeros(masks[0].shape, bool)
    for m in masks:
        total |= m
    if dilate:
        total = ndimage.binary_dilation(total, structure=np.ones((dilate, dilate), bool), iterations=2)
    return total


def mask_fraction(mask: np.ndarray) -> float:
    return float(mask.mean()) if mask is not None and mask.size else 0.0


# ---------------------------------------------------------------------- codes
def qr_payloads(img: np.ndarray) -> list[dict]:
    """What the codes on the screen say (zxing-cpp): the text and where the code is."""
    zxingcpp = _dependency('zxingcpp')

    out = []
    for result in zxingcpp.read_barcodes(Image.fromarray(img)):
        out.append({"text": str(result.text), "format": str(result.format),
                    "bbox": [int(v) for v in (result.position.top_left.x, result.position.top_left.y,
                                              result.position.bottom_right.x, result.position.bottom_right.y)]})
    return out


# ----------------------------------------------------------------- composite
def triplet(a: np.ndarray, b: np.ndarray, changed: np.ndarray | None = None,
            aa: np.ndarray | None = None, excluded: np.ndarray | None = None,
            boxes: list[list[int]] | None = None, labels: tuple[str, str] = ("A", "B"),
            marks: list[dict] | None = None) -> Image.Image:
    """One image to look at: A, B, and B under the differences (red where the pixels differ
    perceptually, yellow where only anti-aliasing does, blue where nothing is judged because it
    moves between two captures of one implementation)."""
    h, w = a.shape[:2]
    gap = 6
    header = 18
    canvas = Image.new("RGB", (3 * w + 2 * gap, h + header), (24, 24, 24))
    for k, img in enumerate((a, b)):
        canvas.paste(Image.fromarray(img), (k * (w + gap), header))
    overlay = (b.astype(np.float64) * 0.6).astype(np.uint8)      # B, darkened: what is marked stands out
    if changed is not None:
        overlay[changed] = (255, 48, 48)
    if aa is not None:
        overlay[aa] = (255, 224, 32)
    if excluded is not None:
        overlay[excluded] = (48, 112, 255)
    canvas.paste(Image.fromarray(overlay), (2 * (w + gap), header))
    draw = ImageDraw.Draw(canvas)
    for k, text in enumerate((labels[0], labels[1], "differences")):
        draw.text((k * (w + gap) + 4, 3), text, fill=(230, 230, 230))
    for box in boxes or []:
        x0, y0, x1, y1 = box
        for k in (0, 1, 2):
            draw.rectangle([k * (w + gap) + x0, header + y0, k * (w + gap) + x1, header + y1],
                           outline=(0, 200, 255))
    for mark in marks or []:
        """An element that is not the same thing drawn twice (compare._items): its box on the
        side it is on, in the colour of what was found of it."""
        colour = {"a_only": (255, 80, 80), "b_only": (80, 160, 255), "moved": (255, 160, 0),
                  "font_size": (255, 0, 255), "resized": (255, 230, 0)}.get(mark["status"], (0, 220, 120))
        for side, k in (("a", 0), ("b", 1)):
            if mark.get(side):
                x0, y0, x1, y1 = mark[side]["bbox"]
                draw.rectangle([k * (w + gap) + x0, header + y0, k * (w + gap) + x1, header + y1], outline=colour)
    return canvas


def contact_sheet(triplets: list[tuple[str, Image.Image]], columns: int = 2, scale: float = 0.25) -> Image.Image:
    """Triplets small, side by side, each with its name: a page of the atlas in one image."""
    if not triplets:
        return Image.new("RGB", (8, 8))
    w, h = int(triplets[0][1].width * scale), int(triplets[0][1].height * scale)
    rows = (len(triplets) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * w, rows * h), (24, 24, 24))
    for k, (_, image) in enumerate(triplets):
        sheet.paste(image.resize((w, h), Image.LANCZOS), ((k % columns) * w, (k // columns) * h))
    return sheet


def shift_between(a: np.ndarray, b: np.ndarray) -> tuple[int, int]:
    """By how many whole pixels (x, y) `b` has to be moved to lie on `a`: phase correlation of
    their brightness, which is what rectifying a photograph leaves, found without knowing the
    photograph. `shifted(b, dy, dx)` puts it there."""
    ga, gb = a.astype(np.float64).mean(axis=2), b.astype(np.float64).mean(axis=2)
    ga -= ga.mean()
    gb -= gb.mean()
    fa, fb = np.fft.fft2(ga), np.fft.fft2(gb)
    cross = fa * np.conj(fb)
    cross /= np.abs(cross) + 1e-9
    corr = np.fft.ifft2(cross).real
    dy, dx = np.unravel_index(int(np.argmax(corr)), corr.shape)
    if dy > a.shape[0] // 2:
        dy -= a.shape[0]
    if dx > a.shape[1] // 2:
        dx -= a.shape[1]
    return int(dx), int(dy)


def shifted(img: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """The image moved by whole pixels, what the move uncovers at an edge being the background."""
    out = np.empty_like(img)
    h, w = img.shape[:2]
    out[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)] = \
        img[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)]
    bg = background(img)
    if dy > 0:
        out[:dy] = bg
    elif dy < 0:
        out[dy:] = bg
    if dx > 0:
        out[:, :dx] = bg
    elif dx < 0:
        out[:, dx:] = bg
    return out
