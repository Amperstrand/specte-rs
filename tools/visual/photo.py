"""A camera, as far as this spike has one: the framebuffer of a capture, photographed.

No camera is on this bench for this work, and a photograph of a panel is not the panel: the
panel is seen at a zoom, a little tilted, out of focus by a pixel or two, with noise, with the
exposure and the white balance of the room and a spot of glare, in a frame of dark case around
it. `synthetic_photo` does that to a capture, with the figures the embassy's panel camera was
measured at (zoom 1.3 and 3.4, a blur near 1.2 px). It is a model, and says so: a threshold
calibrated on it is calibrated on the model, to be confirmed on photographs of the panel
before it decides anything on a real device.

`rectify` finds the panel in the photograph (the bright rectangle in the dark frame) and maps
it back to its own size; what it leaves (a pixel or two of misalignment) is for `align`, which
finds the whole-pixel shift between two screens by phase correlation. The photo runs are made
by `tools/visual.py photo` from captures, and compared with `compare --kind optical` under the
optical policy."""

from __future__ import annotations

import json
import shutil
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

from visual import metrics as M  # noqa: E402
from visual.capture import pixel_digest, sha256_file  # noqa: E402

SCHEMA = "specte-visual-photo/1"
FRAME = (12, 12, 14)
PROFILES = {
    "near": {"zoom": 1.3, "shear": 0.002, "blur": 1.2, "noise": 6.0, "gain": 1.10, "wb": (1.02, 1.0, 0.97), "glare": 0.10},
    "far": {"zoom": 3.4, "shear": -0.002, "blur": 1.4, "noise": 9.0, "gain": 0.94, "wb": (0.96, 1.0, 1.04), "glare": 0.0},
}


def synthetic_photo(screen: np.ndarray, seed: int = 0, zoom: float = 1.3, shear: float = 0.002,
                    blur: float = 1.2, noise: float = 6.0, gain: float = 1.1, wb=(1.0, 1.0, 1.0),
                    glare: float = 0.1, dx: int = 0, dy: int = 0) -> np.ndarray:
    """The screen in a dark frame at `zoom`, off centre by (dx, dy), sheared a little, blurred,
    noised, with its exposure and white balance moved, and a spot of glare on one corner."""
    rng = np.random.default_rng(seed)
    h, w = screen.shape[:2]
    W, H = int(w * zoom * 1.5), int(h * zoom * 1.5)
    frame = np.full((H, W, 3), FRAME, dtype=np.float64)
    big = np.asarray(Image.fromarray(screen).resize((int(w * zoom), int(h * zoom)), Image.BICUBIC), dtype=np.float64)
    x0, y0 = (W - big.shape[1]) // 2 + dx, (H - big.shape[0]) // 2 + dy
    frame[y0:y0 + big.shape[0], x0:x0 + big.shape[1]] = big
    cx, cy = W / 2, H / 2
    photo = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8)).transform(
        (W, H), Image.AFFINE, (1, shear, -shear * cy, shear / 2, 1, -shear * cx / 2), resample=Image.BILINEAR,
        fillcolor=FRAME)
    arr = gaussian_filter(np.asarray(photo, dtype=np.float64), sigma=(blur, blur, 0))
    arr = arr * gain * np.asarray(wb)
    if glare:
        gy, gx = int(H * 0.22), int(W * 0.78)
        yy, xx = np.mgrid[0:H, 0:W]
        spot = np.exp(-((yy - gy) ** 2 + (xx - gx) ** 2) / (2 * (0.16 * H) ** 2)) * 255 * glare
        arr = arr + spot[..., None]
    arr += rng.normal(0, noise, arr.shape)
    return np.clip(arr, 0, 255).astype(np.uint8)


def _from_frame(line: np.ndarray, from_start: bool, run: int = 20) -> float | None:
    """Where, along a row or a column that crosses the photograph, the frame of dark case
    ends: the first place where `run` pixels in a row are lighter than the frame by more than
    the noise (a single bright pixel is noise, a spot of glare is a slope: neither is a run
    from the edge on). Searched from the outer third only, where the case is."""
    line = line.astype(np.float64).mean(axis=1) if line.ndim == 2 else line.astype(np.float64)
    if not from_start:
        line = line[::-1]
    frame = float(np.median(line[:8]))
    above = np.convolve((line > frame + 12).astype(np.float64), np.ones(run), mode="valid")
    hits = np.nonzero(above >= run)[0]
    return None if not len(hits) or hits[0] > len(line) // 3 else float(hits[0])


def find_panel(photo: np.ndarray) -> tuple[float, float, float, float] | None:
    """Where the panel is in the photograph: on rows that cross it, where the case ends on
    the left and on the right; on columns that cross it, where it ends at the top and at the
    bottom; the median of three of each (a row can meet something dark drawn at the edge of
    the panel, and then it says the panel begins later than it does). These lines cross the
    panel, and only the case is around it there. (Looking for the strongest step of
    brightness instead finds the edge of a white code on a dark screen before it finds the
    edge of a dark screen on a dark case.)"""
    h, w = photo.shape[:2]
    xs, ys = [], []
    for frac in (0.3, 0.5, 0.7):
        row, col = photo[int(h * frac)], photo[:, int(w * frac)]
        left, right, top, bottom = (_from_frame(row, True), _from_frame(row, False),
                                    _from_frame(col, True), _from_frame(col, False))
        if None not in (left, right):
            xs += [left, w - right]
        if None not in (top, bottom):
            ys += [top, h - bottom]
    if not xs or not ys:
        return None
    return float(np.median(xs[0::2])), float(np.median(ys[0::2])), float(np.median(xs[1::2])), float(np.median(ys[1::2]))


def rectify(photo: np.ndarray, size: tuple[int, int] = M.PANEL) -> np.ndarray | None:
    """The panel of a photograph, back at its own size (an affine sampling of where its four
    edges were found)."""
    box = find_panel(photo)
    if box is None:
        return None
    x0, y0, x1, y1 = box
    w, h = size
    if x1 - x0 < w / 2 or y1 - y0 < h / 2:
        return None
    sx, sy = (x1 - x0) / w, (y1 - y0) / h
    with Image.fromarray(np.ascontiguousarray(photo)) as image:
        fixed = image.transform((w, h), Image.AFFINE, (sx, 0, x0, 0, sy, y0), resample=Image.BICUBIC,
                                fillcolor=FRAME)
    return np.asarray(fixed)


def photo_run(out: Path, executor: str, run: str, name: str, profile: str, stories: list[str] | None = None,
              steps_of: dict | None = None, log=print) -> int:
    """A run of photographs of a run of captures: every image of the story, photographed and
    rectified, as a run of its own (`photo-near`, ...), so that compare sees it like any run."""
    params = PROFILES[profile]
    src_root = out / "captures" / executor / run
    dst_root = out / "captures" / executor / name
    count = 0
    for path in sorted(src_root.glob("*/manifest.json")):
        manifest = json.loads(path.read_text())
        story = manifest["story"]["id"]
        if stories and story not in stories:
            continue
        if dst_root.joinpath(story).exists():
            shutil.rmtree(dst_root / story)
        (dst_root / story / "steps").mkdir(parents=True)
        for st in manifest["steps"]:
            if steps_of and story in steps_of and st["i"] not in steps_of[story]:
                # a step not photographed names no photograph: an image that is not there is not compared
                for key in ("stable", "transition"):
                    st.pop(key, None)
                st["host_screens"] = []
                st["not_photographed"] = "outside the selection"
                continue
            for ref in [st.get("stable"), *st.get("host_screens", []), st.get("transition")]:
                if not ref:
                    continue
                screen = M.load(path.parent / ref["png"])
                photo = synthetic_photo(screen, seed=zlib.crc32(f"{story}:{st['i']}:{ref['png']}".encode()) & 0xFFFF, **params)
                fixed = rectify(photo)
                if fixed is None:
                    log(f"visual: {story} step {st['i']}: the panel was not found in its photograph")
                    continue
                target = dst_root / story / ref["png"]
                Image.fromarray(fixed).save(target)
                ref.update({"sha256_file": sha256_file(target), "pixels_sha256": pixel_digest(target)[0],
                            "colors": pixel_digest(target)[1]})
                count += 1
        manifest["run"] = name
        manifest["photo"] = {"synthetic": True, "profile": profile, **params, "of_run": run,
                             "note": "a model of the embassy's panel camera, not a photograph; thresholds "
                                     "calibrated on it are to be confirmed on photographs of the panel"}
        (dst_root / story / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    log(f"visual: {count} photographs ({profile}: zoom {params['zoom']}) under {dst_root}")
    return count
