#!/usr/bin/env python3
"""The code on the panel, moment by moment: what the legacy draws and what the port draws.

The stories of a file say in their `code` at which steps a code is on the panel
(`spec/stories/qr_payloads_v1.json`: the thirteen moments of #198 and the eight screens of a
master public key of #199). On each executor the
story is walked from a fresh device, and at each of its moments the code is read.

`record` walks them on the legacy simulator, through the harness, with a picture of the
panel at each moment (`tools/netns-exec` on a host where the ports of the simulator are
taken). What the legacy's code says is taken three ways, and they have to agree: the
widget of the code in its own snapshot reports what it holds (`QRCode.get_text`,
src/gui/components/qrcode.py:298-299), the simulator prints `QR on screen:` for every code
it draws (:246-248), and the picture is read by two decoders in software, `zbarimg` and
`zxing-cpp`. For a code that is not text (the compact SeedQR) the bytes are kept as hex.
A moment is also a look at the same screen after "Toggle transcribe": the grid it draws is
read by no decoder on the legacy either, and the port is asked to be the same (`none on either`).
And a moment without a step of its own follows the moment before it on the same screen, after
the switches its `taps` name are flipped: on the legacy by a finger on the window of the
simulator (`xdotool`; a switch has no label the harness could click), on the port by the click
a tap on the switch sends. The two switches of the screen of a master public key give four
positions (#199).

`port` walks them on the port, on its loopback with the real wallet, and reads the code
from the picture of the panel with the same two decoders. Against a recording, each moment
is `equal` (a decoder of the port read the bytes of the legacy), `different` (it read
other bytes), `no code` (nothing was read from the panel where the legacy's was read), or
`none on either` (nothing was read from either panel). The key is recovered on each
device from the public vector of BIP-39: no key is made.

    python3 rust/board/tools/qr_payloads.py record --out DIR
    python3 rust/board/tools/qr_payloads.py port --recorded DIR --out DIR [--only qr.bip85_wif]

Needs `zbarimg`, `zxing-cpp` (in `requirements.txt`) and `xdotool` (taps on the simulator);
Xvfb and
ImageMagick's `import` for the pictures of the simulator; a loopback built beforehand
(`cargo build --target x86_64-unknown-linux-gnu -p specte-device --example loopback` in
`rust/board`), named by `SPECTE_LOOPBACK` or found in the cargo target directory.

The exit code of `port` is 0 when no moment is `different` or `no code`, 1 when one is.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from console import LoopbackPort  # noqa: E402
from journey import Device  # noqa: E402

STORIES = [ROOT / "spec" / "stories" / "qr_payloads_v1.json"]
QR_ON_SCREEN = "QR on screen: "


# ---------------------------------------------------------------- what a code says


def printed_payload(line: str) -> bytes | None:
    """The bytes of the code from the line the simulator prints for it (`QR on screen: <text>`
    for text, `QR on screen: b'\\x00\\x00'` for bytes, as MicroPython prints a bytes object);
    `None` for any other line."""
    if not line.startswith(QR_ON_SCREEN):
        return None
    shown = line[len(QR_ON_SCREEN):]
    if shown.startswith(("b'", 'b"')):
        try:
            value = ast.literal_eval(shown)
        except (SyntaxError, ValueError):
            return None
        return bytes(value) if isinstance(value, bytes) else None
    return shown.encode("utf-8")


def widget_payload(text) -> bytes | None:
    """The bytes of the code from what the widget of the code reports in the snapshot of the
    legacy (`get_text`): the tap carries a bytes object one character per byte, so a text whose
    characters are all of Latin-1 is read as those bytes (a text of the legacy with such a
    character in it reads the same in its snapshot: the print of the simulator, which quotes a
    bytes object and nothing else, says which of the two it is)."""
    if text is None:
        return None
    if isinstance(text, bytes):
        return text
    try:
        return text.encode("latin-1")
    except UnicodeEncodeError:
        return text.encode("utf-8")


def hex_of(data: bytes | None) -> str | None:
    return None if data is None else data.hex()


def zbar(picture: Path) -> bytes | None:
    """What `zbarimg` reads in a picture, as bytes; `None` when it reads no code."""
    read = subprocess.run(["zbarimg", "--raw", "-q", str(picture)], capture_output=True)
    if read.returncode != 0:
        return None
    return unescape(read.stdout.rstrip(b"\n"))


ESCAPED = re.compile(rb"\\x([0-9a-fA-F]{2})")


def unescape(raw: bytes) -> bytes:
    """The bytes `zbarimg --raw` writes: the data of the symbol as it is, a byte outside the
    printable ASCII as `\\xNN`, a backslash as `\\\\`."""
    out = bytearray()
    at = 0
    while at < len(raw):
        if raw[at] == 0x5c and at + 1 < len(raw) and raw[at + 1] == 0x5c:
            out.append(0x5c)
            at += 2
        elif raw[at] == 0x5c and (found := ESCAPED.match(raw, at)):
            out.append(int(found.group(1), 16))
            at = found.end()
        else:
            out.append(raw[at])
            at += 1
    return bytes(out)


def zxing(picture: Path) -> bytes | None:
    """What `zxing-cpp` reads in a picture, as bytes; `None` when it reads no code."""
    import zxingcpp  # the package zxing-cpp, as `requirements.txt` names it
    from PIL import Image

    with Image.open(picture) as image:
        read = zxingcpp.read_barcodes(image)
    return bytes(read[0].bytes) if read else None


def decode(picture: Path | None) -> dict:
    """What the two decoders read in a picture, as hex (`None`: nothing read, or no picture)."""
    if picture is None:
        return {"picture": None, "zbar": None, "zxing": None}
    return {"picture": picture.name, "zbar": hex_of(zbar(picture)), "zxing": hex_of(zxing(picture))}


def verdict(legacy: bytes | None, was: dict, read: dict) -> str:
    """`equal`, `different`, `no code` or `none on either`: what the port's panel says against
    the legacy's. `was` and `read` are what the two decoders made of the picture of each
    (`zbar`, `zxing`: hex, or nothing). The grid "Toggle transcribe" draws is read by no
    decoder on the legacy either: `none on either`, which is not a difference."""
    if legacy is None:
        return "no legacy"

    def said(decode: dict) -> list[bytes]:
        return [bytes.fromhex(text) for key in ("zbar", "zxing") if (text := decode.get(key))]

    theirs, mine = said(was), said(read)
    if not theirs and not mine:
        return "none on either"
    if not mine:
        return "no code"
    return "equal" if legacy in mine else "different"


def shown_text(screen: dict) -> dict:
    """What a screen carries that can be compared with another executor's: its class or template,
    its title, its note (nothing as an empty text), and its message: the legacy keeps the text
    under the code among its labels, where the port has it in `message`."""
    title, note = screen.get("title") or "", screen.get("note") or ""
    labels = [text for text in screen.get("labels", []) if isinstance(text, str)]
    message = screen.get("message") if "message" in screen else next(
        (text for text in reversed(labels) if text not in (title, note)), None)
    return {"screen": screen.get("screen"), "title": title, "note": note, "message": message}


def switch_captions() -> dict[str, str]:
    """{caption: role} of the switches the screens of the spec carry (the theme of the spec says
    which caption stands beside which switch of a template)."""
    theme = json.loads((ROOT / "spec" / "theme.json").read_text())
    return {meta.get("label"): role for screen in theme["layout"]["switches"].values() for role, meta in screen.items() if meta.get("label")}


def finger(display: str, x: int, y: int) -> None:
    """A finger on the window of the simulator, as `xdotool` sends it to its X display: the
    pointer goes to (`x`, `y`) of the panel, presses, and lets go. The simulator reads it as a
    touch, and the firmware of the legacy acts on it as it does on a finger's."""
    window = {**os.environ, "DISPLAY": display}
    xdotool = ["xdotool"]
    subprocess.run(xdotool + ["mousemove", str(x), str(y)], check=True, env=window)
    time.sleep(0.1)
    subprocess.run(xdotool + ["mousedown", "1"], check=True, env=window)
    time.sleep(0.25)
    subprocess.run(xdotool + ["mouseup", "1"], check=True, env=window)
    time.sleep(0.6)


def box_centre(screen: dict, role: str) -> tuple[int, int] | None:
    """Where the middle of the widget `role` of a snapshot of the legacy is, on its panel."""
    for widget in screen.get("widgets", []):
        if widget.get("role") == role and None not in (widget.get("x"), widget.get("y"), widget.get("w"), widget.get("h")):
            return widget["x"] + widget["w"] // 2, widget["y"] + widget["h"] // 2
    return None


def plan_of(story: dict) -> dict[int, list[dict]]:
    """{step: moments} of a story: a moment with `at` is the screen its step reaches; one
    without it follows the moment before it on the same screen, after tapping the switches its
    `taps` name, by their captions (a switch has no label a harness can click: on the legacy
    a finger does it, on the port the click a tap on it sends)."""
    plan: dict[int, list[dict]] = {}
    at = None
    for code in story["code"]:
        at = code.get("at", at)
        if at is None:
            raise SystemExit(f"{story['id']}: a moment without a step before any with one")
        plan.setdefault(at, []).append(code)
    return plan


# ------------------------------------------------------------------ the stories


def load(paths: list[Path], only: list[str] | None = None) -> list[dict]:
    """The stories of the files that name a code, in their order; `only` keeps story ids."""
    stories = [s for path in paths for s in json.loads(path.read_text())["stories"]]
    return [s for s in stories if s.get("code") and (not only or s["id"] in only)]


def line_of(step: dict) -> str | None:
    """The line of the console that makes the step of a story on the port; `None` for a look."""
    action = step.get("action")
    value = step.get("value")
    if action == "click":
        return json.dumps({"cmd": "click", "text": step["label"]})
    if action in ("pin", "mnemonic", "digits", "key"):
        return json.dumps({"cmd": action, "value": value})
    return None


# --------------------------------------------------------------- the legacy side


def record_legacy(stories: list[dict], out: Path) -> list[dict]:
    from specter_harness.device import DeviceSession
    import crawl_legacy as C
    import run_stories as R

    records = []
    captions = switch_captions()
    for story in stories:
        plan = plan_of(story)
        art = out / "artifacts" / story["id"]
        d = DeviceSession(target="legacy_sim", fresh=True, screenshots=True, artifacts=str(art))
        record = {"id": story["id"], "ok": None, "moments": [], "errors": []}
        log = art / "legacy-sim.log"
        try:
            cur = d.current_screen(timeout=60)
            record["ok"] = True
            entered = []
            for i, step in enumerate(story["steps"]):
                expect = step.get("expect") or {}
                if R.step_kind(step) == R.LOOK:
                    screens = [cur]
                    errs = R.failures(cur, expect, None)
                else:
                    C.perform(d, [{"do": step["action"], **{k: v for k, v in step.items() if k not in ("action", "expect")}}])
                    screens = R.observe(d, R.FIRST_WAIT)
                    cur = screens[-1]
                    errs = R.failures(cur, expect, None)
                if errs:
                    record["ok"] = False
                    record["errors"].append(f"step {i}: {errs[0][:200]}")
                    break
                for moment in plan.get(i, []):
                    # the switches tapped since the moment before: a finger on each of them, and the
                    # screen is asked for again (it changes in place, with no event of its own)
                    for caption in moment.get("taps", []):
                        where = box_centre(cur, captions[caption])
                        if where is None:
                            raise LookupError(f"no switch {captions[caption]!r} on {cur.get('screen')}")
                        finger(d._backend.xvfb.display, *where)
                        cur = d.current_screen(timeout=15)
                    entered.append(bool(moment.get("taps")) or R.step_kind(step) != R.LOOK)
                    name = moment["name"]
                    picture = d.capture(f"{story['id']}-{name}")
                    read = decode(picture)
                    code = next((w for s in [cur] for w in s.get("widgets", []) if w.get("t") == "QRCode"), {})
                    record["moments"].append({
                        "name": name, "step": i, "taps": moment.get("taps", []), **shown_text(cur),
                        "labels": cur.get("labels"), "buttons": [b.get("text") for b in cur.get("buttons", [])],
                        "switches": {w.get("role"): w.get("on") for w in cur.get("widgets", []) if w.get("t") == "sw"},
                        "box": [code.get("x"), code.get("y"), code.get("w"), code.get("h")],
                        "widget": hex_of(widget_payload(code.get("text"))),
                        "widget_text": code.get("text") if isinstance(code.get("text"), str) else None,
                        **read,
                    })
        except Exception as error:  # it goes on record whatever the simulator did
            record["ok"] = False
            record["errors"].append(f"{type(error).__name__}: {str(error)[:300]}")
        finally:
            d.close()
        # what the simulator said it drew, in order: a line for every code it showed on the
        # way, the code of the wallet's address before the one of its export. The line of a
        # moment is the next one that says what the widget of the moment reports; a look at
        # the same screen ("Toggle transcribe") is the same code
        printed = [payload for payload in (printed_payload(line) for line in log.read_text(errors="replace").splitlines() if QR_ON_SCREEN in line) if payload is not None]
        at = 0
        previous = None
        for moment, new_screen in zip(record["moments"], entered):
            if new_screen:
                widget = bytes.fromhex(moment["widget"]) if moment.get("widget") else None
                found = next((k for k in range(at, len(printed)) if widget is not None and printed[k] == widget), None)
                if found is None:
                    previous = hex_of(printed[at]) if at < len(printed) else None
                else:
                    previous = hex_of(printed[found])
                    at = found + 1
            moment["printed"] = previous
        for moment in record["moments"]:
            said = {moment.get("widget"), moment.get("printed"), moment.get("zbar"), moment.get("zxing")} - {None}
            moment["agrees"] = len(said) <= 1
            if not moment["agrees"]:
                record["ok"] = False
                record["errors"].append(f"{moment['name']}: the widget, the print and the decoders do not agree: {sorted(said)}")
        records.append(record)
        print(f"- {story['id']}: {'ok' if record['ok'] else 'FAILED'}: " + ", ".join(f"{m['name']} {m['printed']}" for m in record["moments"])[:300]
              + ("" if record["ok"] else " | " + "; ".join(record["errors"])[:400]), flush=True)
    return records


# ------------------------------------------------------------------- the port side


def loopback_built() -> str | None:
    """The loopback binary `SPECTE_LOOPBACK` names, else the one cargo built in its target
    directory; `None` when there is none."""
    named = os.environ.get("SPECTE_LOOPBACK")
    if named:
        return named
    import tempfile
    target = os.environ.get("CARGO_TARGET_DIR")
    if not target:
        return None
    built = Path(target) / "x86_64-unknown-linux-gnu" / "debug" / "examples" / "loopback"
    return str(built) if built.is_file() else None


def record_port(stories: list[dict], out: Path) -> list[dict]:
    built = loopback_built()
    if not built:
        sys.exit("no loopback: build it (cargo build --target x86_64-unknown-linux-gnu -p specte-device --example loopback in rust/board) or name it in SPECTE_LOOPBACK")
    os.environ["SPECTE_LOOPBACK"] = built
    (out / "port").mkdir(parents=True, exist_ok=True)
    records = []
    for story in stories:
        plan = plan_of(story)
        port = LoopbackPort("regtest", more=["--wallet=real"])
        device = Device(port, out / "port")
        record = {"id": story["id"], "ok": None, "moments": [], "errors": []}
        try:
            identity = device.control("!identity")
            record["identity"] = {k: identity.get(k) for k in ("wallet", "crypto", "renderer", "spec")}
            record["ok"] = identity.get("wallet") is True
            cur = None
            for i, step in enumerate(story["steps"]):
                line = line_of(step)
                cur = device.command(line) if line else (device.screen or {})
                for moment in plan.get(i, []):
                    # the switches tapped since the moment before: the click a tap on the switch sends
                    # (the session of the device turns a finger on a switch into it). One the port
                    # refuses goes on the moment, and the panel is read all the same
                    refused = []
                    for caption in moment.get("taps", []):
                        events, ack = device.ask(json.dumps({"cmd": "click", "text": caption}))
                        if ack is None or not ack.get("ok"):
                            refused.append(f"{caption}: {ack.get('error') if ack else 'no acknowledgement'}")
                            continue
                        cur = next((event for event in reversed(events) if event.get("event") == "screen"), cur)
                    name = moment["name"]
                    picture = device.picture(f"{story['id']}-{name}")
                    read = decode(picture)
                    record["moments"].append({
                        "name": name, "step": i, "taps": moment.get("taps", []), "refused": refused,
                        **shown_text({**cur, "screen": cur.get("template")}),
                        "buttons": [b.get("text") for b in cur.get("buttons", [])],
                        **read,
                    })
        except Exception as error:  # it goes on record whatever the device did
            record["ok"] = False
            record["errors"].append(f"{type(error).__name__}: {error}"[:400])
        finally:
            try:
                device.port.send("quit")
            except SystemExit:
                pass
            device.port.close()
            device.log.close()
        records.append(record)
        print(f"- {story['id']}: " + ", ".join(f"{m['name']} {m['zbar'] or m['zxing']}" for m in record["moments"])[:300]
              + ("" if not record["errors"] else " | " + "; ".join(record["errors"])[:400]), flush=True)
    return records


# ------------------------------------------------------------------------ judging


def judge(legacy: list[dict], port: list[dict]) -> list[dict]:
    """One row per moment of the port: what the legacy's code said, what the port's panel gave
    the two decoders, whether the title, the note, the message and the buttons are those of the
    legacy, and the verdict."""
    table = []
    records = {record["id"]: record for record in legacy}
    for record in port:
        other = records.get(record["id"], {"moments": []})
        said = {moment["name"]: moment for moment in other["moments"]}
        for moment in record["moments"]:
            was = said.get(moment["name"], {})
            payload = was.get("printed") or was.get("widget")
            shown = {key: was.get(key) for key in ("title", "note", "message", "buttons")}
            caption_from = "snapshot"
            if moment.get("taps"):
                # after a finger on a switch the snapshot of the legacy keeps the caption the
                # screen opened with (its labels are not read again; the widget of its code is),
                # and the legacy gives one text to the caption and to the code (`toggle_event`,
                # src/apps/xpubs/screens.py:66-73): so the caption of such a moment on the legacy
                # is what its code says
                shown["message"] = bytes.fromhex(payload).decode("utf-8", errors="replace") if payload else None
                caption_from = "the code"
            same = {key: shown[key] == moment.get(key) for key in ("title", "note", "message", "buttons")}
            table.append({
                "same": same, "caption_from": caption_from, "refused": moment.get("refused") or [],
                "story": record["id"], "moment": moment["name"], "legacy": payload,
                "legacy_text": was.get("widget_text"), "port_zbar": moment.get("zbar"), "port_zxing": moment.get("zxing"),
                "port_picture": moment.get("picture"), "legacy_picture": was.get("picture"),
                "screen": (was.get("screen"), moment.get("screen")), "title": (was.get("title"), moment.get("title")),
                "note": (was.get("note"), moment.get("note")), "message": (shown["message"], moment.get("message")),
                "buttons": (was.get("buttons"), moment.get("buttons")), "switches": (was.get("switches"), None),
                "verdict": verdict(bytes.fromhex(payload) if payload else None, was, moment),
            })
    return table


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=["record", "port"])
    ap.add_argument("--stories", type=Path, action="append",
                    help="a file of stories, as many as given (default: spec/stories/qr_payloads_v1.json)")
    ap.add_argument("--only", nargs="*", help="story ids (default: every story with a code)")
    ap.add_argument("--recorded", type=Path, help="with `port`: what `record` wrote")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    stories = load(args.stories or STORIES, args.only)
    if not stories:
        sys.exit("no story with a code")
    if args.what == "record":
        records = record_legacy(stories, args.out)
        (args.out / "legacy.json").write_text(json.dumps(records, indent=1, ensure_ascii=False) + "\n")
        return 0 if all(r["ok"] for r in records) else 1
    if not args.recorded:
        sys.exit("--recorded names what `record` wrote (its legacy.json)")
    records = record_port(stories, args.out)
    (args.out / "port.json").write_text(json.dumps(records, indent=1, ensure_ascii=False) + "\n")
    table = judge(json.loads((args.recorded / "legacy.json").read_text()), records)
    (args.out / "verdicts.json").write_text(json.dumps(table, indent=1, ensure_ascii=False) + "\n")
    counts: dict[str, int] = {}
    for row in table:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
        print(f"  {row['story']:<24} {row['moment']:<26} {row['verdict']}"
              + ("" if not row["refused"] else "   refused: " + "; ".join(row["refused"]))
              + ("" if all(row["same"].values()) else "   differs in: " + ", ".join(k for k, v in row["same"].items() if not v)))
    print(", ".join(f"{count} {name}" for name, count in sorted(counts.items())))
    print(", ".join(f"{count} with the title, the note, the message and the buttons of the legacy" if count else f"{count} texts differ"
                    for name, count in [("texts", sum(1 for row in table if all(row["same"].values())))]))
    return 0 if not counts.get("different") and not counts.get("no code") and counts.get("equal") else 1


if __name__ == "__main__":
    sys.exit(main())
