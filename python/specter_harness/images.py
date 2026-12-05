"""Pixel comparison with Pillow only (no numpy): deterministic and dependency-light."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

from PIL import Image, ImageChops


@dataclass
class ImageDiff:
    width: int
    height: int
    pixels: int
    differing: int
    percent: float
    max_channel_delta: int
    bbox: list[int] | None

    def to_dict(self) -> dict:
        return asdict(self)


def compare_images(a_path: Path | str, b_path: Path | str, channel_threshold: int = 32,
                   diff_path: Path | str | None = None) -> ImageDiff:
    """Count pixels whose max channel delta exceeds channel_threshold.

    diff_path (optional): write an overlay where differing pixels are red.
    """
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size)  # size mismatch is itself a failure the caller sees in .percent
    diff = ImageChops.difference(a, b)
    r, g, bl = diff.split()
    mx = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    mask = mx.point(lambda v: 255 if v > channel_threshold else 0)
    hist = mask.histogram()
    differing = hist[255]
    total = a.size[0] * a.size[1]
    ext = mx.getextrema()
    bbox = mask.getbbox()
    res = ImageDiff(width=a.size[0], height=a.size[1], pixels=total, differing=differing,
                    percent=100.0 * differing / max(total, 1), max_channel_delta=ext[1],
                    bbox=list(bbox) if bbox else None)
    if diff_path is not None:
        overlay = a.copy()
        red = Image.new("RGB", a.size, (255, 0, 0))
        overlay.paste(red, mask=mask)
        Path(diff_path).parent.mkdir(parents=True, exist_ok=True)
        overlay.save(diff_path)
    return res


def crop(path: Path | str, box: tuple[int, int, int, int], out: Path | str) -> Path:
    img = Image.open(path)
    img.crop(box).save(out)
    return Path(out)
