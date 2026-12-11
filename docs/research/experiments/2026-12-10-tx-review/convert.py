"""The pictures of `rust/board/device/tests/review.rs` as this folder keeps them.

The renderer test writes its screens with the encoder of `specte-render` (feature `png`),
which stores every pixel as it comes: about 1.15 MB a screen. This reads each file, writes
it again as a PNG of 8 bits a channel in truecolour, and fails if one pixel differs between
the two. It also lays the screens of one case side by side (`<case>.png`) and prints the
table of the note: file, bytes, sha256.

    python3 convert.py <directory the test wrote> [directory to write into]
"""

import hashlib
import sys
from pathlib import Path

from PIL import Image

WIDTH, HEIGHT, GAP = 480, 800, 12
ORDER = {"summary": 0, "prompt": 1, "details": 2}


def main() -> None:
    source = Path(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent
    files = sorted(p for p in source.iterdir() if p.suffix == ".png")
    if not files:
        sys.exit(f"no PNG under {source}")
    cases: dict[str, list[Path]] = {}
    for path in files:
        with Image.open(path) as stored:
            if stored.size != (WIDTH, HEIGHT):
                sys.exit(f"{path.name}: {stored.size}, not {WIDTH} by {HEIGHT}")
            image = stored.convert("RGB")
        image.save(target / path.name, optimize=True)
        with Image.open(target / path.name) as again:
            if again.convert("RGB").tobytes() != image.tobytes():
                sys.exit(f"{path.name}: the file written is not the picture stored")
        (case, _, rest) = path.stem.partition("-summary-")
        for part in ("-prompt", "-details-"):
            if case == path.stem:
                (case, _, rest) = path.stem.partition(part)
        cases.setdefault(case, []).append(target / path.name)
        data = (target / path.name).read_bytes()
        print(f"| `{path.name}` | {len(data)} | `{hashlib.sha256(data).hexdigest()}` |")
    for case, screens in sorted(cases.items()):
        screens.sort(key=lambda p: (ORDER.get(p.stem[len(case) + 1 :].rsplit("-", 1)[0], 9), p.stem))
        sheet = Image.new("RGB", (len(screens) * WIDTH + (len(screens) - 1) * GAP, HEIGHT), (255, 255, 255))
        for at, screen in enumerate(screens):
            with Image.open(screen) as image:
                sheet.paste(image, (at * (WIDTH + GAP), 0))
        sheet.save(target / f"{case}.png", optimize=True)
        data = (target / f"{case}.png").read_bytes()
        print(f"| `{case}.png` | {len(data)} | `{hashlib.sha256(data).hexdigest()}` |")


if __name__ == "__main__":
    main()
