#!/usr/bin/env python3
"""The panel's picture from a console: one `!fb` dump, decoded, a PNG.

The board is whatever answers `!fb` in the format of the legacy firmware's trace console: the
Rust port on the STM32F469I-DISCO over the console of the bench, or the loopback device of
this crate on the host. The dump is collected the way the harness's `SerialBoard.framebuffer`
collects it, and decoded by a decoder of this tool's own. A checkout whose
`python/specter_harness/serial_board.py` has the harness's own decoder and image writer
(`--harness`, by default this repository's) is read too, and the tool fails unless that
decoder gives the same framebuffer and the same picture.

    tools/fb.py --loopback --out host.png
    tools/fb.py --loopback --out host-menu.png '{"cmd":"digits","value":"1234"}' '{"cmd":"pin","value":"1234"}'
    tools/fb.py --port 'rfc2217://<host>:<port>?ign_set_control' --wait-boot 120 \\
        --out board.png --against host.png --side-by-side both.png

With `--against`, the picture is compared with another by the harness's `compare_images`, at
channel thresholds 32 and 0, and the differing pixels are written as a red overlay.
`--side-by-side` writes the two pictures next to each other: the other one on the left.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from console import ANSWER_OF, LoopbackPort, SerialPort, event_of, wait_for_boot  # noqa: E402


def harness(checkout: Path):
    """The harness's image comparison, and its decoder and PNG writer when the checkout has
    them (`decode_frame`, `frame_to_image`: not every branch of the repository has them)."""
    root = checkout / "python"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import specter_harness.serial_board

    from specter_harness.images import compare_images

    theirs = tuple(getattr(specter_harness.serial_board, name, None) for name in ("decode_frame", "frame_to_image"))
    return (theirs if all(callable(f) for f in theirs) else None), compare_images


def decode(header: dict, parts: dict[int, str]) -> bytes:
    """The framebuffer from its parts: the records as the legacy console writes them (a run of
    1 to 254 pixels as its length, or 255 followed by the length less one as two bytes, then
    the four bytes of a pixel), to exactly `pitch * lines` bytes."""
    import base64

    records = b"".join(base64.b64decode(parts[n]) for n in sorted(parts))
    bpp = int(header.get("bpp", 4))
    out = bytearray()
    i = 0
    while i < len(records):
        try:
            n = records[i]
            i += 1
            if n == 255:
                n = 1 + records[i] + (records[i + 1] << 8)
                i += 2
            if n == 0:
                raise SystemExit(f"a record says a run of 0 pixels at byte {i - 1}")
            out += records[i : i + bpp] * n
        except IndexError:
            raise SystemExit(f"the records end in the middle of a run at byte {i - 1}") from None
        i += bpp
    if len(out) != header["pitch"] * header["lines"]:
        raise SystemExit(f"{len(out)} bytes decoded; the header says {header['pitch'] * header['lines']}")
    return bytes(out)


def to_image(header: dict, frame: bytes) -> "object":
    """The framebuffer as a picture: B, G, R, A pixels over the background colour."""
    from PIL import Image

    width, lines, pitch = int(header["w"]), int(header["lines"]), int(header["pitch"])
    rows = frame if pitch == width * 4 else b"".join(
        frame[y * pitch : y * pitch + width * 4] for y in range(lines))
    b, g, r, a = Image.frombytes("RGBA", (width, lines), rows).split()  # PIL reads the bytes as R first
    rgba = Image.merge("RGBA", (r, g, b, a))
    bg = header.get("bg", 0)
    bg = bg if isinstance(bg, int) else int(str(bg), 16)
    base = Image.new("RGBA", rgba.size, ((bg >> 16) & 255, (bg >> 8) & 255, bg & 255, 255))
    return Image.alpha_composite(base, rgba).convert("RGB")


def framebuffer(port, timeout: float = 60.0) -> tuple[dict, dict[int, str], dict]:
    """Send `!fb` and collect the dump: the header, the parts by number, the board's ack."""
    port.send("!fb")
    header: dict | None = None
    parts: dict[int, str] = {}
    began = time.monotonic()
    while time.monotonic() - began < timeout:
        raw = port.readline()
        if raw is None:
            continue
        ev = event_of(raw)
        if ev is None:
            # what the board says outside the protocol (a panic, a plain line): keep it
            print(f"<= {raw.decode('utf-8', errors='replace')}", file=sys.stderr, flush=True)
            continue
        if ev.get("event") == "fb":
            if "part" in ev:
                parts[ev["part"]] = ev["data"]
            else:
                header = ev
            began = time.monotonic()
        elif ev.get("event") == "error":
            raise SystemExit(f"the board could not dump the framebuffer: {ev}")
        elif ev.get("event") == "ack" and str(ev.get("cmd", "")).lstrip("!") == "fb":
            if not ev.get("ok"):
                raise SystemExit(f"the board rejected !fb: {ev.get('error')}")
            return header, parts, ev
    raise SystemExit(f"the board stopped sending the framebuffer after {len(parts)} parts")


def send_first(port, lines: list[str], timeout: float) -> None:
    """Send the lines that come before the dump, one after the other, each once the one before
    has been answered; stop at the first line that is refused or not answered."""
    for line in lines:
        port.send(line)
        want = ANSWER_OF.get(line.split(" ", 1)[0], "ack")
        began = time.monotonic()
        while True:
            left = time.monotonic() - began
            if left >= timeout:
                raise SystemExit(f"no answer to {line!r} within {timeout:g} s")
            raw = port.readline()
            if raw is None:
                continue
            ev = event_of(raw)
            if ev is None:
                print(f"<= {raw.decode('utf-8', errors='replace')}", file=sys.stderr, flush=True)
            elif ev.get("event") == "error":
                raise SystemExit(f"refused, {line!r}: {ev.get('error')}")
            elif ev.get("event") == want:
                if want == "ack" and ev.get("ok") is not True:
                    raise SystemExit(f"refused, {line!r}: {ev.get('error')}")
                break


def side_by_side(left: Path, right: Path, out: Path, captions: tuple[str, str]) -> None:
    from PIL import Image, ImageDraw

    a, b = Image.open(left).convert("RGB"), Image.open(right).convert("RGB")
    gap, top = 16, 24
    sheet = Image.new("RGB", (a.width + gap + b.width, max(a.height, b.height) + top), "white")
    sheet.paste(a, (0, top))
    sheet.paste(b, (a.width + gap, top))
    draw = ImageDraw.Draw(sheet)
    draw.text((4, 4), captions[0], fill="black")
    draw.text((a.width + gap + 4, 4), captions[1], fill="black")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", help="the console: a COM port or a pyserial URL")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--loopback", action="store_true", help="the loopback device of this crate")
    parser.add_argument("--network", default="regtest", help="the loopback device's network")
    parser.add_argument(
        "--wait-boot",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="read the boot report and the first screen first (as console.py does)",
    )
    parser.add_argument("--out", required=True, type=Path, help="the PNG of the panel")
    parser.add_argument("lines", nargs="*", help="lines to send before the dump")
    parser.add_argument("--timeout", type=float, default=10.0, help="to wait for each answer")
    parser.add_argument("--against", type=Path, help="another PNG of the same screen")
    parser.add_argument("--side-by-side", type=Path, help="write both pictures next to each other")
    parser.add_argument(
        "--harness",
        type=Path,
        default=HERE.parents[2],
        help="a checkout of specte-rs whose python/ holds the decoder (default: this one)",
    )
    args = parser.parse_args()

    theirs, compare_images = harness(args.harness)
    if args.loopback:
        port = LoopbackPort(args.network)
    elif args.port:
        port = SerialPort(args.port, args.baud)
    else:
        parser.error("one of --port or --loopback")
    try:
        if args.wait_boot and not wait_for_boot(port, args.wait_boot):
            raise SystemExit("no boot report within the cap")
        send_first(port, args.lines, args.timeout)
        began = time.monotonic()
        header, parts, ack = framebuffer(port)
        host_ms = (time.monotonic() - began) * 1000
    finally:
        port.close()
    if header is None:
        raise SystemExit("the board sent no framebuffer header")
    missing = sorted(set(range(1, int(ack["parts"]) + 1)) - set(parts))
    if missing:
        raise SystemExit(f"framebuffer parts missing: {missing[:8]}")
    frame = decode(header, parts)
    image = to_image(header, frame)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.out)
    said = dict(ack, header=header, host_ms=round(host_ms), sha256=hashlib.sha256(frame).hexdigest(),
                png=str(args.out), size=list(image.size), mode=image.mode)
    same = None
    if theirs is not None:
        decode_frame, frame_to_image = theirs
        same_frame = decode_frame(header, parts) == frame
        same_picture = (
            frame_to_image(header, frame).convert("RGB").tobytes() == image.tobytes()
        )
        same = same_frame and same_picture
        said["harness_decoder_agrees"] = bool(same)
    print(json.dumps(said, sort_keys=True))
    if same is False:
        raise SystemExit("the harness's decoder gives another framebuffer or another picture than this tool's")
    if args.against:
        for threshold in (32, 0):
            overlay = args.out.with_name(f"{args.out.stem}.diff{threshold}.png")
            diff = compare_images(args.against, args.out, channel_threshold=threshold,
                                  diff_path=overlay)
            print(json.dumps({"threshold": threshold, "differing": diff.differing,
                              "percent": round(diff.percent, 4), "max_channel_delta": diff.max_channel_delta,
                              "bbox": diff.bbox, "overlay": str(overlay)}))
    if args.side_by_side and args.against:
        side_by_side(args.against, args.out, args.side_by_side,
                     ("the renderer, on the host", "the panel, from the framebuffer"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
