#!/usr/bin/env python3
"""The report of a user story, end to end, from what a run left in its directory (#273).

    .venv/bin/python rust/board/tools/story_report.py <dir of a run> [--title "..."] [--rebot]

Supported run directories (read-only; nothing in the run directory is modified):
  - `journey.py` runs (`journey.json`, `console.log`, PNG frames, optional `image.json` and
    card folders such as `card/` or `sd-host/`), on loopback or on a board.
  - `sparrow_card.py` runs (`result.json`, `device/`, `sparrow/`, `card/`, `core/judge.txt`).
  - Plain console runs (`console.log` with optional PNG frames).

Outputs written to `<dir>/report/` (or `--out`):
  - `index.html`     Self-contained Robot-log-style report with inline scaled images and
                     relative links to original frames and files.
  - `output.xml`     Robot Framework result XML (renderable with `rebot`).
  - `story.mp4`      Slideshow video of the frames with a caption band above each frame
                     (skipped cleanly if `ffmpeg` is absent or there are no frames).
  - `timeline.json`  Machine-readable timeline of chapters, steps, frames, files, and checks.
                     Every frame says where it was taken (`device` of the frame: the panel of
                     the device is `the device`, a picture the wallet's side drew is `the wallet`,
                      is `the wire`, read from the name `usb_sign.py` gives it).
                     read from the name `qr_sign.py` gives it, #304).
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import html
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TOOL = "story_report.py"
MAX_INLINE_WIDTH = 480
VIDEO_BAND = 56
DEFAULT_HOLD = 1.5
MIN_HOLD = 0.4
MAX_HOLD = 4.0
MIN_QUOTED_TEXT = 8
SCREEN_KEYS = ("event", "screen", "template", "title", "message", "note", "popup", "seq", "buttons", "labels")
LEAVING = ("confirm", "cancel", "close", "done", "back", "ok", "next", "yes", "no")
GLYPHS = re.compile("[\ue000-\uf8ff]")
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
PASS, FAIL, SKIP, NO_VERDICT = "PASS", "FAIL", "SKIP", "NO VERDICT"
NO_VERDICT_MSG = "NO VERDICT: directory has console.log and no journey.json or result.json"


def status_class(status: str) -> str:
    return re.sub(r"\s+", "-", status)


def robot_status(status: str) -> str:
    return SKIP if status == NO_VERDICT else status


class UnreadableRunError(ValueError):
    pass

# Palette copied from tools/ab_report.py for house consistency.
PALETTE = {
    "bg": "#0d1117",
    "surface": "#161b22",
    "border": "#21262d",
    "fg": "#e6edf3",
    "muted": "#8b949e",
    "link": "#58a6ff",
    "code": "#9cb8d6",
    "pass": "#3fb950",
    "fail": "#ff5b8f",
    "warn": "#ffb347",
}

SPARROW_STEP_TITLES = {
    1: "Step 1: Device makes key and exports wallet to SD card",
    2: "Step 2: Sparrow Desktop imports wallet from SD card",
    3: "Step 3: Bitcoin Core funds address; Sparrow builds PSBT on SD card",
    4: "Step 4: Device reviews and signs PSBT on SD card",
    5: "Step 5: Sparrow Desktop loads signed PSBT and broadcasts",
    6: "Step 6: Bitcoin Core judges finalized and mined transaction",
}

RULE_LEAVING_TAP = (
    "placed by a rule of the report: the step before the first tap that leaves a screen "
    "(the log has no line for a frame)"
)
RULE_DISPLAY_ORDER = (
    "placed by a rule of the report: paired in order with the display-changing steps of the journey "
    "(the log has no line for a frame)"
)
RULE_RECORDED_SCREEN = "placed by journey.json: records the screen it shows"
RULE_SPARROW_STEP = "placed by result.json and screen text of sparrow_card.py"
RULE_LOOSE_FRAME = "placed by a rule of the report: frame present in run directory, not named in metadata"
DEVICE = "the device"
WALLET = "the wallet"
# the name the side of the wallet gives a picture it draws (qr_sign.py, `_wallet_code`): the
# number of the picture of the device the code goes with, `wallet`, and what it shows. Where a
# frame was taken is read there, so that a run made before is read as one made after
WALLET_PICTURE = re.compile(r"\d+-wallet-[a-z0-9]+-code-\d+\.png$")
# the name the side of the wallet gives a picture it draws of the wire (usb_sign.py, `_frame_of`)
WIRE = "the wire"
WIRE_PICTURE = re.compile(r"\d+-wire-[a-z]+\.png$")


def origin_of(frame: Path) -> str:
    """Where a frame was taken: the panel of the device, a picture the wallet's side drew of a
    code, or a picture it drew of the wire."""
    if WALLET_PICTURE.search(frame.name):
        return WALLET
    return WIRE if WIRE_PICTURE.search(frame.name) else DEVICE


@dataclass
class Step:
    n: int = 0
    chapter: str = ""
    device: str = "the device"
    action: str = ""
    sent: str | None = None
    log: list[str] = field(default_factory=list)
    screen: dict | None = None
    notes: list[str] = field(default_factory=list)
    error: str | None = None
    status: str = PASS
    frame: Path | None = None
    placed: str | None = None
    more_frames: list[tuple[Path, str]] = field(default_factory=list)
    host_screens: list[Path] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)
    checks: list[tuple[str, bool]] = field(default_factory=list)
    seconds: float | None = None
    timing: str = "not recorded in the run directory"
    offset: float = 0.0

    @property
    def frames(self) -> list[tuple[Path, str]]:
        out: list[tuple[Path, str]] = []
        if self.frame is not None:
            out.append((self.frame, self.placed or ""))
        out.extend(self.more_frames)
        return out

    def add_frame(self, path: Path, how: str) -> None:
        if self.frame is None:
            self.frame = path
            self.placed = how
        else:
            self.more_frames.append((path, how))

    def to_dict(self, run: Path) -> dict:
        return {
            "n": self.n,
            "chapter": self.chapter,
            "device": self.device,
            "offset": round(self.offset, 3),
            "seconds": round(self.seconds, 3) if self.seconds is not None else None,
            "timing": self.timing,
            "action": self.action,
            "sent": self.sent,
            "log": self.log,
            "screen": self.screen,
            "frame": rel_to_run(self.frame, run) if self.frame is not None else None,
            "placed": self.placed,
            "frames": [
                {"file": rel_to_run(p, run), "placed": how, "device": origin_of(p)} for p, how in self.frames
            ],
            "host_screens": [rel_to_run(p, run) for p in self.host_screens],
            "files": [rel_to_run(p, run) for p in self.files],
            "checks": [{"name": name, "pass": ok} for name, ok in self.checks],
            "status": self.status,
            "error": self.error,
            "notes": self.notes,
        }


@dataclass
class Chapter:
    name: str
    kind: str
    status: str = PASS
    message: str | None = None
    error: str | None = None
    doc: str = ""
    checks: list[tuple[str, bool]] = field(default_factory=list)
    said: list[tuple[str, str]] = field(default_factory=list)
    seconds: float | None = None
    steps: list[Step] = field(default_factory=list)

    def to_dict(self, run: Path) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "status": self.status,
            "message": self.message,
            "doc": self.doc,
            "seconds": round(self.seconds, 3) if self.seconds is not None else None,
            "checks": [{"name": name, "pass": ok} for name, ok in self.checks],
            "steps": [step.to_dict(run) for step in self.steps],
        }


@dataclass
class Story:
    title: str
    source: Path
    executor: str = "unknown"
    began: datetime | None = None
    ran: list[tuple[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)
    status: str = PASS
    error: str | None = None
    video: dict = field(default_factory=dict)

    @property
    def steps(self) -> list[Step]:
        return [step for chapter in self.chapters for step in chapter.steps]


def rel_to_run(path: Path, run: Path) -> str:
    try:
        return path.resolve().relative_to(run.resolve()).as_posix()
    except ValueError:
        return path.name


def rel_href(path: Path, out_dir: Path) -> str:
    return Path(os.path.relpath(path.resolve(), out_dir.resolve())).as_posix()


def say(value) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{key}={say(item)}" for key, item in value.items())
    if isinstance(value, list):
        return ", ".join(say(item) for item in value)
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return str(value)


def sanitize_value(value: str, run: Path) -> str | None:
    low = value.lower()
    if "rfc2217://" in low or "://" in low:
        return None
    if value.startswith("/"):
        p = Path(value)
        if (run / p.name).exists():
            return p.name
        return None
    return value


def json_event(text: str) -> dict | None:
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def clean(text) -> str:
    return re.sub(r"\s+", " ", GLYPHS.sub("", str(text))).strip()


def one_line(text: str, limit: int = 120) -> str:
    lines = [ln.strip() for ln in str(text).splitlines() if ln.strip()]
    if not lines:
        return ""
    first = re.sub(r"\s+", " ", lines[0])
    truncated = len(lines) > 1
    if len(first) > limit:
        first = first[: max(1, limit - 1)].rstrip()
        truncated = True
    return (first + "…") if truncated and not first.endswith("…") else first


def button_texts(buttons) -> list[str]:
    out = []
    for button in buttons or []:
        out.append(clean(button.get("text") if isinstance(button, dict) else button))
    return out


def leading_number(name: str) -> int:
    match = re.match(r"(\d+)", name)
    return int(match.group(1)) if match else 10**9


def parse_utc(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        if text.endswith("Z"):
            return datetime.fromisoformat(text[:-1]).replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json_object(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UnreadableRunError(f"could not read {path.name}: {exc}") from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise UnreadableRunError(f"could not parse {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise UnreadableRunError(f"could not parse {path.name}: expected a JSON object")
    return data


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UnreadableRunError(f"could not read {path.name}: {exc}") from exc


def run_cmd(cmd: list[str], timeout: int = 180) -> bool:
    ab_path = ROOT / "tools" / "ab_report.py"
    if ab_path.is_file():
        try:
            spec = importlib.util.spec_from_file_location("_specte_ab_report", ab_path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return bool(mod.run(cmd, timeout=timeout))
        except Exception:
            pass
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout).returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------- console log


def cut_console(text: str) -> list[dict]:
    steps: list[dict] = []
    current: dict | None = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        sent = line[2:] if line.startswith("> ") else line[3:] if line.startswith("=> ") else None
        if sent is not None:
            current = {"sent": sent.strip(), "log": [], "notes": []}
            steps.append(current)
            continue
        if current is None:
            if not line.strip():
                continue
            current = {"sent": None, "log": [], "notes": []}
            steps.append(current)
        if line.startswith("! "):
            current["notes"].append(line[2:])
        elif line.startswith("< "):
            current["log"].append(line[2:])
        elif line.startswith("<= "):
            current["log"].append(line[3:])
        elif line.strip():
            current["log"].append(line)
    for piece in steps:
        piece["events"] = [e for e in (json_event(line) for line in piece["log"]) if e is not None]
        piece["screen"] = next((e for e in reversed(piece["events"]) if e.get("event") == "screen"), None)
        piece["ack"] = next((e for e in reversed(piece["events"]) if e.get("event") == "ack"), None)
    return steps


def tap_of(sent: str | None) -> str | None:
    event = json_event(sent) if sent else None
    if not event or event.get("cmd") != "click":
        return None
    return clean(event.get("text"))


def leaves_screen(step: Step) -> bool:
    tap = (tap_of(step.sent) or "").casefold()
    return bool(tap) and any(tap == word or tap.startswith(word) for word in LEAVING)


def action_of(sent: str | None) -> str:
    if sent is None:
        return "boot: the device comes up"
    word = sent.split(" ", 1)[0]
    if sent.startswith("!") or word == "quit":
        return {
            "!identity": "query device identity (!identity)",
            "!status": "query device status (!status)",
            "!reset": "reset device (!reset)",
            "!fb": "read framebuffer (!fb)",
            "quit": "close console (quit)",
        }.get(word, word)
    event = json_event(sent)
    if event is None:
        return f"send {sent[:60]}"
    cmd = str(event.get("cmd", ""))
    if cmd == "click":
        return f"tap {clean(event.get('text'))}"
    if cmd == "pin":
        return "enter PIN"
    if cmd == "mnemonic":
        words = len(str(event.get("value", "")).split())
        return f"enter recovery phrase ({words} words)"
    if cmd == "host":
        request = str(event.get("request", ""))
        head, _, tail = request.partition(" ")
        return f"host request: {head}" + (f" ({len(tail)} chars)" if tail else "")
    if cmd == "screen":
        return "query current screen"
    if cmd == "slide":
        return f"slide {event.get('rows')} rows"
    if cmd == "key":
        val = str(event.get("value", ""))
        named = {"\uf00c": "Done", "\uf053": "Back"}.get(val, clean(val) or repr(val))
        return f"key {named}"
    rest = {k: v for k, v in event.items() if k != "cmd"}
    return f"{cmd} {json.dumps(rest, ensure_ascii=False)[:60]}".strip()


def device_step(piece: dict) -> Step:
    ack = piece["ack"]
    step = Step(
        device="the device",
        action=action_of(piece["sent"]),
        sent=piece["sent"],
        log=list(piece["log"]),
        screen=piece["screen"],
    )
    step.notes = [f"tool note: {note}" for note in piece["notes"]]
    for event in piece["events"]:
        if event.get("event") == "host" and str(event.get("result", "")).startswith("error"):
            step.notes.append(f"host error answer: {event.get('result')}")
    if ack is not None and ack.get("ok") is not True:
        step.status = FAIL
        step.error = f"device refused command: {ack.get('error')}"
    return step


def file_step(path: Path, device: str, label: str | None = None) -> Step:
    data = path.read_bytes()
    step = Step(
        device=device,
        action=label or f"{device} file: {path.name} ({len(data)} bytes)",
        files=[path],
        sent=f"sha256 {sha256_bytes(data)}",
    )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = ""
    if text:
        lines = text.splitlines()
        step.log = [line if len(line) <= 240 else line[:240] + " ..." for line in lines[:80]]
        if len(lines) > 80:
            step.log.append(f"... ({len(lines) - 80} more lines)")
    else:
        step.log = [f"<binary file, {len(data)} bytes>"]
    if path.name == "judge.txt" and text:
        parsed = {}
        for line in text.splitlines():
            if "=" in line and not line.startswith("raw_hex"):
                k, v = line.split("=", 1)
                parsed[k.strip()] = v.strip()
        if parsed:
            confs = 0
            try:
                confs = int(parsed.get("confirmations", "0"))
            except ValueError:
                confs = 0
            step.checks = [
                ("finalizepsbt_complete", parsed.get("finalizepsbt_complete") == "True"),
                ("exact_byte_match", parsed.get("exact_byte_match") == "True"),
                ("confirmations >= 1", confs >= 1),
            ]
            if not all(ok for _, ok in step.checks):
                step.status = FAIL
                failed = [k for k, ok in step.checks if not ok]
                step.error = "Core judge failed: " + ", ".join(failed)
    return step


# ----------------------------------------------------------- witness matching


def walk_dicts(value, path=()):
    if isinstance(value, dict):
        yield path, value
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                yield from walk_dicts(item, (*path, str(key)))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            if isinstance(item, (dict, list)):
                yield from walk_dicts(item, (*path, str(i)))


def walk_leaves(value, path=()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from walk_leaves(item, (*path, str(key)))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from walk_leaves(item, (*path, str(i)))
    else:
        yield path, value


def extract_witnesses(value, path=()):
    if isinstance(value, dict):
        if "event" in value:
            yield ("event", dict(value), path)
            return
        if "title" in value or ("template" in value and "buttons" in value):
            screen_part = {k: v for k, v in value.items() if k in SCREEN_KEYS}
            if screen_part:
                yield ("screen", screen_part, path)
                return
        for key, item in value.items():
            yield from extract_witnesses(item, (*path, str(key)))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from extract_witnesses(item, (*path, str(i)))
    elif isinstance(value, str) and len(value) >= MIN_QUOTED_TEXT and not value.endswith(".png"):
        yield ("text", value, path)


def same_screen(quoted: dict, screen: dict) -> bool:
    for key, want in quoted.items():
        have = screen.get(key)
        if key in ("buttons", "labels"):
            if button_texts(want) != button_texts(have):
                return False
        elif have != want:
            return False
    return True


def matches_witness(events: list[dict], witness: tuple) -> bool:
    kind, want, _ = witness
    for event in events:
        if kind == "event":
            ok = True
            for key, item in want.items():
                if key in ("buttons", "labels"):
                    if button_texts(item) != button_texts(event.get(key)):
                        ok = False
                        break
                elif event.get(key) != item:
                    ok = False
                    break
            if ok:
                return True
        elif kind == "screen":
            if event.get("event") == "screen" and same_screen(want, event):
                return True
        else:
            if event.get("event") == "host" and event.get("result") == want:
                return True
            if event.get("event") == "screen" and want in (event.get("title"), event.get("message")):
                return True
    return False


def display_changing_step(piece: dict, step: Step) -> bool:
    if leaves_screen(step):
        return False
    sent_obj = json_event(step.sent) if step.sent else None
    if sent_obj and sent_obj.get("cmd") == "screen":
        return False
    if piece["screen"] is not None:
        return True
    ack = piece["ack"]
    if ack is not None and ack.get("ok") is True and "moved" in ack:
        return True
    return False


def qualifying_leaving_tap(steps: list[Step], idx: int) -> bool:
    return (
        idx > 0
        and leaves_screen(steps[idx])
        and steps[idx - 1].screen is not None
        and not leaves_screen(steps[idx - 1])
    )


# ----------------------------------------------------------- journey.py reader


def between_chapter(previous: str | None, following: str | None, slice_steps: list[Step]) -> Chapter:
    if previous is None and following is not None:
        name = f"before {following}"
    elif previous is not None and following is None:
        name = f"after {previous}"
    elif previous is not None and following is not None:
        name = f"between {previous} and {following}"
    else:
        name = "console"
    chapter = Chapter(
        name=name,
        kind="between",
        doc="the log does not say which journey these steps belong to",
        steps=list(slice_steps),
    )
    refused = [s for s in chapter.steps if s.status == FAIL]
    if refused:
        chapter.status = FAIL
        chapter.message = "; ".join(s.error or "step failed" for s in refused)
        chapter.error = chapter.message
    return chapter


def read_journey_run(run: Path, title: str | None) -> Story:
    report = read_json_object(run / "journey.json")
    raw_journeys = report.get("journeys")
    raw_probes = report.get("probes")
    if raw_journeys is not None and not isinstance(raw_journeys, list):
        raise UnreadableRunError("could not parse journey.json: 'journeys' must be a list")
    if raw_probes is not None and not isinstance(raw_probes, list):
        raise UnreadableRunError("could not parse journey.json: 'probes' must be a list")
    log_path = run / "console.log"
    pieces = cut_console(read_text_file(log_path) if log_path.is_file() else "")
    steps = [device_step(piece) for piece in pieces]

    records = [
        rec
        for rec in [*(raw_journeys or []), *(raw_probes or [])]
        if isinstance(rec, dict)
    ]
    names = [str(rec.get("name") or f"journey-{i + 1}") for i, rec in enumerate(records)]
    on_board = report.get("target") not in (None, "", "loopback")
    executor = "board" if on_board else "loopback"
    if len(names) <= 4:
        summary_names = ", ".join(names) if names else "journey"
    else:
        summary_names = f"{len(names)} journeys ({names[0]} .. {names[-1]})"
    story = Story(
        title=title or f"{summary_names} on {executor}",
        source=run,
        executor=executor,
        began=parse_utc(report.get("began")),
    )
    story.ran.append(("executor", "board over console" if on_board else "loopback device crate"))
    if report.get("began"):
        story.ran.append(("began", str(report["began"])))
    if on_board:
        story.ran.append(("target", "redacted (non-loopback console)"))

    identity = (
        next(
            (e for piece in reversed(pieces) for e in reversed(piece["events"]) if e.get("event") == "identity"),
            None,
        )
        or report.get("identity")
        or {}
    )
    for key in sorted(identity):
        if key != "event":
            story.ran.append((f"identity.{key}", say(identity[key])))

    image_path = run / "image.json"
    if image_path.is_file():
        built = read_json_object(image_path)
        for key in ("commit", "built", "toolchain", "target"):
            if built.get(key):
                story.ran.append((f"image.{key}", str(built[key])))
        img_meta = built.get("image") or {}
        for key in ("sha256", "bytes", "crc32"):
            if img_meta.get(key) is not None:
                story.ran.append((f"image.{key}", str(img_meta[key])))

    cursor = -1
    cuts: list[tuple[int | None, int | None]] = []
    placements: dict[int, list[tuple[Path, str]]] = {}
    missing_pics: list[str] = []
    used_inferred_rule = False

    for record in records:
        found: list[tuple[int, str, dict | str, tuple]] = []
        used_text_steps: dict[str, list[tuple[int, tuple]]] = {}
        for kind, want, path in extract_witnesses(record):
            matches = [
                i for i in range(cursor + 1, len(steps)) if matches_witness(pieces[i]["events"], (kind, want, path))
            ]
            if not matches:
                continue
            if kind == "text" and isinstance(want, str):
                scope = path[:2] if len(path) >= 2 and path[1].isdigit() else path[:1]
                prev_entries = used_text_steps.setdefault(want, [])
                same_scope = [idx for idx, sc in prev_entries if sc == scope]
                if same_scope:
                    at = same_scope[0]
                else:
                    used_indices = {idx for idx, _ in prev_entries}
                    fresh = [i for i in matches if i not in used_indices]
                    if fresh and prev_entries:
                        last_idx = max(used_indices)
                        cand = next((i for i in fresh if i > last_idx), None)
                        crossed_reset = cand is not None and any(
                            (steps[j].screen or {}).get("title") == "Choose your PIN code"
                            for j in range(last_idx + 1, cand + 1)
                        )
                        at = cand if (cand is not None and not crossed_reset and cand - last_idx <= 12) else matches[0]
                    else:
                        at = matches[0]
                prev_entries.append((at, scope))
            else:
                at = matches[0]
            found.append((at, kind, want, path))

        if record.get("ok") is True:
            expected_refusal_steps = {
                at
                for at, kind, want, _ in found
                if kind == "event"
                and isinstance(want, dict)
                and want.get("event") == "ack"
                and want.get("ok") is False
            }
            for at in expected_refusal_steps:
                if steps[at].status == FAIL:
                    ack = pieces[at]["ack"] or {}
                    steps[at].notes.append(f"expected refusal tested by journey: {ack.get('error')}")
                    steps[at].error = None
                    steps[at].status = PASS

        pictures: list[tuple[tuple, Path]] = []
        for holder_path, holder in walk_dicts(record):
            for key, item in holder.items():
                if not isinstance(item, str) or not item.endswith(".png"):
                    continue
                fname = Path(item).name
                candidate = run / fname
                if candidate.is_file():
                    pictures.append(((*holder_path, str(key)), candidate))
                else:
                    missing_pics.append(fname)

        pictures.sort(key=lambda pair: leading_number(pair[1].name))
        at_frames: list[int] = []
        unplaced: list[tuple[tuple, Path]] = []

        placed_numbered: list[tuple[int, int]] = []
        for path, picture in pictures:
            if not steps:
                break
            holder_path, key = path[:-1], path[-1]
            at: int | None = None
            how = ""

            if key.endswith("_picture"):
                beside = (*holder_path, key[: -len("_picture")])
                at = next((a for a, _, _, p in found if p == beside), None)
                if at is not None:
                    how = RULE_RECORDED_SCREEN

            if at is None and key == "picture":
                at = next((a for a, kind, _, p in found if p == holder_path and kind in ("screen", "event")), None)
                if at is not None:
                    how = RULE_RECORDED_SCREEN

            if at is None:
                sibling_screens = sorted(
                    {
                        a
                        for a, kind, want, p in found
                        if p[: len(holder_path)] == holder_path
                        and (kind == "screen" or (kind == "event" and isinstance(want, dict) and want.get("event") == "screen"))
                    }
                )
                sibling_pics = [pic.name for p, pic in pictures if p[:-1] == holder_path]
                if len(sibling_screens) == len(sibling_pics) and picture.name in sibling_pics:
                    at = sibling_screens[sibling_pics.index(picture.name)]
                    how = RULE_RECORDED_SCREEN

            if at is not None:
                at_frames.append(at)
                placed_numbered.append((leading_number(picture.name), at))
                placements.setdefault(at, []).append((picture, how))
            else:
                unplaced.append((path, picture))

        if unplaced and steps:
            used_inferred_rule = True
            win_lo = cursor + 1
            win_hi = max((a for a, *_ in found), default=len(steps) - 1)
            if win_hi < win_lo:
                win_hi = len(steps) - 1

            list_groups: dict[tuple, list[tuple[tuple, Path]]] = {}
            for path, pic in unplaced:
                parent_key = path[:-2] if len(path) >= 2 and path[-2].isdigit() else ("__single__", path)
                list_groups.setdefault(parent_key, []).append((path, pic))

            unplaced_low = cursor
            for group_key, group in list_groups.items():
                if len(group) > 1 and group_key[0] != "__single__":
                    display_steps = [
                        i for i in range(win_lo, min(win_hi + 1, len(steps))) if display_changing_step(pieces[i], steps[i])
                    ]
                    if len(display_steps) == len(group):
                        for (_, pic), idx in zip(group, display_steps):
                            at_frames.append(idx)
                            unplaced_low = max(unplaced_low, idx)
                            placements.setdefault(idx, []).append((pic, RULE_DISPLAY_ORDER))
                        continue

                for path, pic in group:
                    holder_path = path[:-1]
                    pic_num = leading_number(pic.name)
                    earlier_placed = [a for num, a in placed_numbered if num < pic_num]
                    later_placed = [a for num, a in placed_numbered if num > pic_num]
                    low = max([cursor, unplaced_low, *earlier_placed])
                    bound_hi = min([win_hi, *later_placed]) if later_placed else win_hi
                    holder_witnesses = [
                        a for a, _, _, p in found if holder_path and p[: len(holder_path)] == holder_path
                    ]
                    if holder_witnesses:
                        upper = min(max(holder_witnesses) + 1, bound_hi + 1, len(steps))
                        leaving = [
                            i for i in range(max(low + 1, 1), upper) if qualifying_leaving_tap(steps, i)
                        ]
                        if leaving:
                            at = leaving[-1] - 1
                        else:
                            search_end = min(bound_hi + 1, len(steps))
                            later_leaving = [
                                i for i in range(max(low + 1, 1), search_end) if qualifying_leaving_tap(steps, i)
                            ]
                            at = later_leaving[0] - 1 if later_leaving else max(min(holder_witnesses), 0)
                    else:
                        search_end = min(bound_hi + 1, len(steps))
                        leaving = [
                            i for i in range(max(low + 1, 1), search_end) if qualifying_leaving_tap(steps, i)
                        ]
                        if leaving:
                            at = leaving[0] - 1
                        else:
                            at = max(min(bound_hi, len(steps) - 1), 0)
                    at_frames.append(at)
                    unplaced_low = max(unplaced_low, at + 1)
                    placed_numbered.append((pic_num, at))
                    placements.setdefault(at, []).append((pic, RULE_LEAVING_TAP))

        line_indices = sorted({a for a, *_ in found} | set(at_frames))
        if line_indices:
            cuts.append((line_indices[0], line_indices[-1]))
            cursor = max(cursor, line_indices[-1])
        else:
            cuts.append((None, None))

    for at, frame_list in placements.items():
        if 0 <= at < len(steps):
            for pic, how in frame_list:
                steps[at].add_frame(pic, how)

    chapters: list[Chapter] = []
    pos = 0
    previous: str | None = None
    between_steps = 0

    for record, name, (lo, hi) in zip(records, names, cuts):
        if lo is not None and hi is not None:
            lo = max(lo, pos)
            if lo > hi:
                lo = hi = None
        if lo is not None and lo > pos:
            bch = between_chapter(previous, name, steps[pos:lo])
            between_steps += len(bch.steps)
            chapters.append(bch)
            pos = lo

        chapter = Chapter(name=name, kind="journey")
        if lo is not None and hi is not None:
            chapter.steps = list(steps[lo : hi + 1])
            pos = hi + 1

        checks_map = record.get("checks") if isinstance(record.get("checks"), dict) else {}
        chapter.checks = [(str(k), bool(v)) for k, v in checks_map.items()]
        failed_checks = [k for k, ok in chapter.checks if not ok]

        secs = record.get("seconds")
        if isinstance(secs, (int, float)) and not isinstance(secs, bool):
            chapter.seconds = float(secs)
            if chapter.steps:
                share = chapter.seconds / len(chapter.steps)
                for st in chapter.steps:
                    st.seconds = share
                    st.timing = (
                        f"journey.json recorded {chapter.seconds:.3f} s for {name}, "
                        f"shared evenly across {len(chapter.steps)} steps ({share:.3f} s each)"
                    )

        for lpath, lval in walk_leaves(record):
            if not lpath or lpath[0] in ("ok", "name", "checks", "seconds"):
                continue
            if isinstance(lval, str):
                if lval.endswith(".png"):
                    continue
                safe = sanitize_value(lval, run)
                if safe is None:
                    continue
                chapter.said.append((".".join(lpath), safe))
            else:
                chapter.said.append((".".join(lpath), say(lval)))

        folder = run / name
        if folder.is_dir():
            for fpath in sorted(p for p in folder.iterdir() if p.is_file()):
                chapter.steps.append(file_step(fpath, f"card ({name})"))

        refused = [s for s in chapter.steps if s.status == FAIL]
        rec_ok = record.get("ok")
        if rec_ok is False or failed_checks or refused or record.get("error"):
            chapter.status = FAIL
            parts = []
            if record.get("error"):
                parts.append(str(record["error"]))
            if failed_checks:
                parts.append(f"failed checks: {', '.join(failed_checks)}")
            if refused:
                parts.append("; ".join(s.error or "step failed" for s in refused))
            base_msg = "; ".join(parts) or "journey.json marked this journey as failed"
            chapter.error = base_msg
            chapter.message = base_msg
            if record.get("where"):
                chapter.message += f" ({record['where']})"
        elif rec_ok is None and not chapter.checks and not chapter.steps:
            chapter.status = SKIP
            chapter.message = "no verdict or steps recorded"

        passed_checks = len(chapter.checks) - len(failed_checks)
        chapter.doc = (
            f"journey `{name}`: {chapter.status} "
            f"({passed_checks}/{len(chapter.checks)} checks passed)"
        )
        chapters.append(chapter)
        previous = name

    if pos < len(steps):
        bch = between_chapter(previous, None, steps[pos:])
        between_steps += len(bch.steps)
        chapters.append(bch)

    used_pics = {pic for flist in placements.values() for pic, _ in flist}
    loose_pics = sorted(
        (p for p in run.glob("*.png") if p not in used_pics),
        key=lambda p: leading_number(p.name),
    )
    if loose_pics:
        extra = Chapter(
            name="unreferenced frames",
            kind="between",
            doc="PNG frames present in the run directory that no journey record named",
        )
        for pic in loose_pics:
            st = Step(device="the device", action=f"unreferenced frame: {pic.name}")
            st.add_frame(pic, RULE_LOOSE_FRAME)
            extra.steps.append(st)
        chapters.append(extra)

    story.chapters = chapters
    if report.get("ok") is False or any(ch.status == FAIL for ch in chapters):
        story.status = FAIL
    else:
        story.status = PASS

    story.notes.append(
        "Steps are cut from console.log: each `>` line begins a step and collects all `<` answers until the next `>` line."
    )
    if between_steps:
        story.notes.append(
            f"Journeys are cut from console.log by witnesses quoted in journey.json; {between_steps} steps fall between "
            "journeys because console.log has no `! journey <name>` boundary markers."
        )
    if used_inferred_rule:
        story.notes.append(
            "Some frames had no screen record beside them in journey.json and were placed by rule because "
            "journey.py does not log `! picture <name>` lines in console.log."
        )
    if missing_pics:
        story.notes.append("Pictures named in journey.json but missing on disk: " + ", ".join(sorted(set(missing_pics))))
    if report.get("error"):
        story.error = str(report["error"])
        story.notes.append(f"journey.json run error: {report['error']}")

    finalize_story(story)
    return story


# ------------------------------------------------------- sparrow_card.py reader


def parse_sparrow_shots(sparrow_dir: Path) -> tuple[dict[int, list[Path]], dict[int, list[Path]], list[Path]]:
    by_step: dict[int, list[Path]] = {k: [] for k in range(1, 7)}
    failures: dict[int, list[Path]] = {k: [] for k in range(1, 7)}
    other: list[Path] = []
    if not sparrow_dir.is_dir():
        return by_step, failures, other
    for path in sorted(sparrow_dir.glob("*.png")):
        m = re.match(r"step(\d+)-(\d+)-(.+)\.png$", path.name)
        if m:
            step_no = int(m.group(1))
            by_step.setdefault(step_no, []).append(path)
            continue
        mf = re.match(r"failure-step(\d+).*\.png$", path.name)
        if mf:
            step_no = int(mf.group(1))
            failures.setdefault(step_no, []).append(path)
            continue
        other.append(path)
    return by_step, failures, other


def sparrow_shot_label(path: Path) -> str:
    m = re.match(r"step\d+-\d+-(.+)\.png$", path.name)
    if m:
        return "Sparrow Desktop: " + m.group(1).replace("-", " ")
    return f"Sparrow Desktop: {path.stem.replace('-', ' ')}"


def read_sparrow_run(run: Path, title: str | None) -> Story:
    res = read_json_object(run / "result.json")
    raw_completed = res.get("steps_completed")
    if raw_completed is not None and not isinstance(raw_completed, list):
        raise UnreadableRunError("could not parse result.json: 'steps_completed' must be a list")
    story = Story(
        title=title or "Sparrow Desktop + Rust device over SD card",
        source=run,
        executor="loopback + Sparrow Desktop + Bitcoin Core",
    )
    story.ran.append(("executor", "loopback device crate + Sparrow Desktop (Xvfb) + Bitcoin Core regtest"))
    story.ran.append(("result.ok", say(res.get("ok"))))
    story.ran.append(("steps_completed", say(res.get("steps_completed", []))))
    if res.get("stopped_at") is not None:
        story.ran.append(("stopped_at", str(res["stopped_at"])))

    dev_dir = run / "device"
    log_path = dev_dir / "console.log"
    pieces = cut_console(read_text_file(log_path) if log_path.is_file() else "")
    dev_steps = [device_step(piece) for piece in pieces]

    identity = next(
        (e for piece in reversed(pieces) for e in reversed(piece["events"]) if e.get("event") == "identity"),
        None,
    )
    if identity:
        for key in sorted(identity):
            if key != "event":
                story.ran.append((f"identity.{key}", say(identity[key])))
    else:
        story.ran.append(("firmware identity", "not recorded in this run (sparrow_card.py does not send !identity)"))

    step4_info = res.get("step4") or {}
    list_buttons = [clean(b) for b in (step4_info.get("list_buttons") or [])]

    split = len(dev_steps)
    for i, st in enumerate(dev_steps):
        if tap_of(st.sent) == "Open SD card file":
            scr_buttons = button_texts((st.screen or {}).get("buttons"))
            if not list_buttons or scr_buttons == list_buttons:
                split = i
                break

    step1_dev = dev_steps[:split]
    step4_dev = dev_steps[split:]

    dev_frames = sorted(dev_dir.glob("*.png"), key=lambda p: leading_number(p.name)) if dev_dir.is_dir() else []
    placed_dev_frames: set[Path] = set()

    for frame in dev_frames:
        lname = frame.name.lower()
        if "step1" in lname or leading_number(frame.name) == 1:
            target = next(
                (st for st in reversed(step1_dev) if (st.screen or {}).get("title") == "Saved!"),
                step1_dev[-1] if step1_dev else None,
            )
            if target is not None:
                target.add_frame(frame, RULE_SPARROW_STEP)
                placed_dev_frames.add(frame)
        elif "sd-list" in lname or (list_buttons and leading_number(frame.name) == 2):
            target = next(
                (
                    st
                    for st in step4_dev
                    if (list_buttons and button_texts((st.screen or {}).get("buttons")) == list_buttons)
                    or (st.screen or {}).get("title") == "Select a file"
                ),
                None,
            )
            if target is not None:
                target.add_frame(frame, RULE_SPARROW_STEP)
                placed_dev_frames.add(frame)
        elif "tx-review" in lname or "review" in lname:
            review_title = step4_info.get("review_title")
            target = next(
                (
                    st
                    for st in step4_dev
                    if (review_title and (st.screen or {}).get("title") == review_title)
                    or (st.screen or {}).get("template") == "transaction"
                ),
                None,
            )
            if target is not None:
                target.add_frame(frame, RULE_SPARROW_STEP)
                placed_dev_frames.add(frame)
        elif "signed-saved" in lname or "saved" in lname:
            saved_title = step4_info.get("saved_title")
            saved_msg = step4_info.get("saved_message")
            target = next(
                (
                    st
                    for st in step4_dev
                    if (saved_title and (st.screen or {}).get("title") == saved_title)
                    and (not saved_msg or saved_msg in str((st.screen or {}).get("message", "")))
                ),
                None,
            )
            if target is not None:
                target.add_frame(frame, RULE_SPARROW_STEP)
                placed_dev_frames.add(frame)

    for frame in dev_frames:
        if frame in placed_dev_frames:
            continue
        if "step4" in frame.name.lower() and step4_dev:
            step4_dev[-1].add_frame(frame, RULE_LEAVING_TAP)
        elif step1_dev:
            step1_dev[-1].add_frame(frame, RULE_LEAVING_TAP)
        placed_dev_frames.add(frame)

    card_dir = run / "card"
    card_files = sorted(p for p in card_dir.iterdir() if p.is_file()) if card_dir.is_dir() else []
    export_files = [p for p in card_files if p.suffix.lower() == ".txt"]
    unsigned_psbt = [p for p in card_files if p.name == "sparrow.psbt"]
    signed_psbt = [p for p in card_files if p.suffix.lower() == ".psbt" and p.name != "sparrow.psbt"]
    other_card = [p for p in card_files if p not in export_files + unsigned_psbt + signed_psbt]

    sparrow_shots, failure_shots, other_sparrow = parse_sparrow_shots(run / "sparrow")
    completed = set(res.get("steps_completed") or [])
    stopped_at = res.get("stopped_at")
    err_text = res.get("error")

    for step_no in range(1, 7):
        chapter = Chapter(
            name=SPARROW_STEP_TITLES[step_no],
            kind="run step",
            doc=f"sparrow_card.py step {step_no}",
        )
        if step_no == 1:
            chapter.steps.extend(step1_dev)
            for fpath in export_files:
                chapter.steps.append(file_step(fpath, "the SD card", f"card holds exported wallet: {fpath.name}"))
        elif step_no == 2:
            for shot in sparrow_shots.get(2, []):
                chapter.steps.append(Step(device="Sparrow Desktop", action=sparrow_shot_label(shot), host_screens=[shot]))
        elif step_no == 3:
            for shot in sparrow_shots.get(3, []):
                chapter.steps.append(Step(device="Sparrow Desktop", action=sparrow_shot_label(shot), host_screens=[shot]))
            for fpath in unsigned_psbt:
                chapter.steps.append(file_step(fpath, "the SD card", f"card holds unsigned PSBT: {fpath.name}"))
        elif step_no == 4:
            chapter.steps.extend(step4_dev)
            for fpath in signed_psbt + other_card:
                chapter.steps.append(file_step(fpath, "the SD card", f"card holds signed PSBT: {fpath.name}"))
            if step4_info:
                for k, v in step4_info.items():
                    chapter.said.append((f"step4.{k}", say(v)))
        elif step_no == 5:
            for shot in sparrow_shots.get(5, []):
                chapter.steps.append(Step(device="Sparrow Desktop", action=sparrow_shot_label(shot), host_screens=[shot]))
        elif step_no == 6:
            judge_path = run / "core" / "judge.txt"
            if judge_path.is_file():
                jst = file_step(judge_path, "Bitcoin Core", "Bitcoin Core judges transaction (core/judge.txt)")
                chapter.steps.append(jst)
                chapter.checks.extend(jst.checks)
            verdict = res.get("verdict") or {}
            if verdict:
                for k, v in verdict.items():
                    chapter.said.append((f"verdict.{k}", say(v)))
                if not chapter.checks:
                    chapter.checks = [
                        ("finalizepsbt_complete", bool(verdict.get("finalizepsbt_complete"))),
                        ("exact_byte_match", bool(verdict.get("exact_byte_match"))),
                        ("confirmations >= 1", int(verdict.get("confirmations") or 0) >= 1),
                    ]
            for shot in sparrow_shots.get(6, []):
                chapter.steps.append(Step(device="Sparrow Desktop", action=sparrow_shot_label(shot), host_screens=[shot]))

        for fshot in failure_shots.get(step_no, []):
            chapter.steps.append(
                Step(
                    device="Sparrow Desktop",
                    action=f"failure screenshot: {fshot.name}",
                    host_screens=[fshot],
                    status=FAIL,
                    error=err_text or f"stopped at step {step_no}",
                )
            )

        if step_no in completed:
            failed_steps = [s for s in chapter.steps if s.status == FAIL]
            failed_checks = [k for k, ok in chapter.checks if not ok]
            if failed_steps or failed_checks:
                chapter.status = FAIL
                chapter.message = "; ".join(
                    [*(s.error or "step failed" for s in failed_steps), *(f"check failed: {k}" for k in failed_checks)]
                )
                chapter.error = chapter.message
            else:
                chapter.status = PASS
        elif stopped_at == step_no:
            chapter.status = FAIL
            chapter.message = err_text or f"stopped at step {step_no}"
            chapter.error = chapter.message
            if not any(s.status == FAIL for s in chapter.steps):
                chapter.steps.append(
                    Step(
                        device="runner",
                        action=f"step {step_no} failed",
                        status=FAIL,
                        error=chapter.message,
                    )
                )
        else:
            chapter.status = SKIP
            chapter.message = "not run"
            if not chapter.steps:
                chapter.steps.append(
                    Step(
                        device="runner",
                        action="not run",
                        status=SKIP,
                        notes=[f"skipped because run stopped at step {stopped_at}" if stopped_at else "not run"],
                    )
                )

        story.chapters.append(chapter)

    if other_sparrow:
        extra = Chapter(name="other Sparrow screenshots", kind="between", doc="unmatched Sparrow screenshots")
        for shot in other_sparrow:
            extra.steps.append(Step(device="Sparrow Desktop", action=sparrow_shot_label(shot), host_screens=[shot]))
        story.chapters.append(extra)

    story.status = PASS if res.get("ok") is True and not any(ch.status == FAIL for ch in story.chapters) else FAIL
    story.notes.append(
        "Steps span the device console, SD card artifacts, Sparrow Desktop screenshots, and Bitcoin Core verdict in execution order."
    )
    story.notes.append(
        "sparrow_card.py does not record per-step timestamps; duration is marked as not in the run directory and video frames are held 1.5 s each."
    )
    if err_text:
        story.error = str(err_text)
        story.notes.append(f"result.json error (stopped at step {stopped_at}): {err_text}")

    finalize_story(story)
    return story


# ----------------------------------------------------------- plain console run


def read_console_run(run: Path, title: str | None) -> Story:
    log_path = run / "console.log"
    if not log_path.is_file():
        raise FileNotFoundError(f"no journey.json, result.json, or console.log in {run}")
    pieces = cut_console(read_text_file(log_path))
    steps = [device_step(piece) for piece in pieces]
    frames = sorted(run.glob("*.png"), key=lambda p: leading_number(p.name))

    cursor = -1
    for frame in frames:
        if not steps:
            break
        leaving = [i for i in range(cursor + 1, len(steps)) if leaves_screen(steps[i])]
        at = max(leaving[0] - 1, 0) if leaving else len(steps) - 1
        steps[at].add_frame(frame, RULE_LEAVING_TAP)
        cursor = max(cursor, at)

    story = Story(
        title=title or f"console run: {run.name}",
        source=run,
        executor="console",
    )
    story.ran.append(("executor", "console.log (no journey.json or result.json)"))
    identity = next(
        (e for piece in reversed(pieces) for e in reversed(piece["events"]) if e.get("event") == "identity"),
        None,
    )
    if identity:
        for key in sorted(identity):
            if key != "event":
                story.ran.append((f"identity.{key}", say(identity[key])))

    for step in steps:
        if step.status != FAIL:
            step.status = NO_VERDICT

    chapter = Chapter(
        name="console",
        kind="console",
        doc="steps read directly from console.log (no verdict recorded)",
        steps=steps,
    )
    refused = [s for s in steps if s.status == FAIL]
    if refused:
        chapter.status = FAIL
        chapter.message = "; ".join(s.error or "step failed" for s in refused)
        chapter.error = chapter.message
    else:
        chapter.status = NO_VERDICT
        chapter.message = NO_VERDICT_MSG
    story.chapters = [chapter]
    story.status = chapter.status
    story.notes.append(
        "No journey.json or result.json was present; steps were cut directly from console.log and carry NO VERDICT."
    )
    if frames:
        story.notes.append("Frames were placed by rule before leaving taps because console.log has no picture lines.")
    finalize_story(story)
    return story


def load_story(run: Path, title: str | None = None) -> Story:
    if not run.exists():
        raise FileNotFoundError(f"run directory does not exist: {run}")
    if not run.is_dir():
        raise UnreadableRunError(f"not a directory: {run}")
    if (run / "journey.json").is_file():
        return read_journey_run(run, title)
    if (run / "result.json").is_file():
        return read_sparrow_run(run, title)
    return read_console_run(run, title)


def finalize_story(story: Story) -> None:
    n = 0
    elapsed = 0.0
    for chapter in story.chapters:
        for step in chapter.steps:
            n += 1
            step.n = n
            step.chapter = chapter.name
            step.offset = elapsed
            if step.seconds is not None:
                elapsed += step.seconds


def compute_stats(story: Story) -> dict:
    steps = story.steps
    all_checks: list[tuple[str, bool]] = []
    for ch in story.chapters:
        if ch.checks:
            all_checks.extend(ch.checks)
        else:
            for st in ch.steps:
                all_checks.extend(st.checks)

    journeys = [c for c in story.chapters if c.kind == "journey"]
    run_steps = [c for c in story.chapters if c.kind == "run step"]
    known_secs = [ch.seconds for ch in story.chapters if ch.seconds is not None]
    duration = round(sum(known_secs), 3) if known_secs else None
    return {
        "steps_total": len(steps),
        "steps_pass": sum(1 for s in steps if s.status == PASS),
        "steps_fail": sum(1 for s in steps if s.status == FAIL),
        "steps_skip": sum(1 for s in steps if s.status == SKIP),
        "steps_no_verdict": sum(1 for s in steps if s.status == NO_VERDICT),
        "chapters_total": len(story.chapters),
        "chapters_pass": sum(1 for c in story.chapters if c.status == PASS),
        "chapters_fail": sum(1 for c in story.chapters if c.status == FAIL),
        "chapters_skip": sum(1 for c in story.chapters if c.status == SKIP),
        "chapters_no_verdict": sum(1 for c in story.chapters if c.status == NO_VERDICT),
        "journeys_total": len(journeys),
        "journeys_pass": sum(1 for c in journeys if c.status == PASS),
        "journeys_fail": sum(1 for c in journeys if c.status == FAIL),
        "journeys_skip": sum(1 for c in journeys if c.status == SKIP),
        "run_steps_total": len(run_steps),
        "run_steps_pass": sum(1 for c in run_steps if c.status == PASS),
        "run_steps_fail": sum(1 for c in run_steps if c.status == FAIL),
        "run_steps_skip": sum(1 for c in run_steps if c.status == SKIP),
        "checks_total": len(all_checks),
        "checks_pass": sum(1 for _, ok in all_checks if ok),
        "checks_fail": sum(1 for _, ok in all_checks if not ok),
        "device_frames": sum(1 for s in steps for p, _ in s.frames if origin_of(p) == DEVICE),
        "wallet_frames": sum(1 for s in steps for p, _ in s.frames if origin_of(p) == WALLET),
        "wire_frames": sum(1 for s in steps for p, _ in s.frames if origin_of(p) == WIRE),
        "host_screens": sum(len(s.host_screens) for s in steps),
        "duration_seconds": duration,
    }


def failed_summaries(story: Story) -> list[str]:
    out: list[str] = []
    for ch in story.chapters:
        if ch.status == FAIL:
            reason = one_line(ch.error or ch.message or "failed")
            out.append(f"{ch.name}: {reason}")
    if not out and story.status == FAIL:
        reason = one_line(story.error or "marked as failed")
        out.append(f"run: {reason}")
    return out


def format_summary_line(story: Story, stats: dict) -> str:
    if stats["steps_no_verdict"]:
        if stats["steps_pass"] == 0:
            step_counts = f"{stats['steps_no_verdict']} NO VERDICT, {stats['steps_fail']} FAIL, {stats['steps_skip']} SKIP"
        else:
            step_counts = (
                f"{stats['steps_pass']} PASS, {stats['steps_fail']} FAIL, "
                f"{stats['steps_skip']} SKIP, {stats['steps_no_verdict']} NO VERDICT"
            )
    else:
        step_counts = f"{stats['steps_pass']} PASS, {stats['steps_fail']} FAIL, {stats['steps_skip']} SKIP"
    line = (
        f"{story.status}: {story.title} — "
        f"{stats['steps_total']} steps ({step_counts}), "
        f"{stats['checks_pass']}/{stats['checks_total']} checks, "
        f"{stats['device_frames']} device frames, {stats['wallet_frames']} wallet frames, "
        + (f"{stats['wire_frames']} wire frames, " if stats["wire_frames"] else "")
        + f"{stats['host_screens']} host screens"
    )
    if story.status == FAIL:
        reasons = failed_summaries(story)
        if reasons:
            line += "; failed: " + "; ".join(reasons)
    return line


# --------------------------------------------------------------- inline images


def inline_image(path: Path, cache: dict[Path, tuple[str, int, int]]) -> tuple[str, int, int]:
    if path in cache:
        return cache[path]
    from PIL import Image

    raw = path.read_bytes()
    with Image.open(io.BytesIO(raw)) as opened:
        orig_w, orig_h = opened.size
        mime = Image.MIME.get(opened.format or "PNG", "image/png")
        if orig_w > MAX_INLINE_WIDTH:
            scaled = opened.convert("RGB")
            scaled.thumbnail((MAX_INLINE_WIDTH, MAX_INLINE_WIDTH * 4), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            scaled.save(buf, "JPEG", quality=82, optimize=True)
            data = buf.getvalue()
            mime = "image/jpeg"
            out_w, out_h = scaled.size
        else:
            data = raw
            out_w, out_h = orig_w, orig_h
    uri = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    cache[path] = (uri, out_w, out_h)
    return cache[path]


# ----------------------------------------------------------------------- video


def build_video(story: Story, out_dir: Path, ffmpeg_bin: str | None = None) -> dict:
    ffmpeg = ffmpeg_bin if ffmpeg_bin is not None else shutil.which("ffmpeg")
    if not ffmpeg:
        note = "story.mp4 was not written: ffmpeg is not available"
        story.notes.append(note)
        return {"file": None, "reason": "ffmpeg is not available"}

    slides: list[tuple[Step, Path, str, float]] = []
    has_landscape = False
    from PIL import Image, ImageDraw, ImageFont

    for step in story.steps:
        # the band says `device` for a frame of the panel, as it always did
        band = {DEVICE: "device", WALLET: WALLET, WIRE: WIRE}
        visuals: list[tuple[Path, str]] = [(p, band[origin_of(p)]) for p, _ in step.frames] + [
            (p, step.device) for p in step.host_screens
        ]
        if not visuals:
            continue
        if step.seconds is not None and step.seconds > 0:
            per = max(MIN_HOLD, min(step.seconds / len(visuals), MAX_HOLD))
        else:
            per = DEFAULT_HOLD
        for img_path, kind in visuals:
            with Image.open(img_path) as im:
                if im.width > im.height:
                    has_landscape = True
            slides.append((step, img_path, kind, per))

    if not slides:
        note = "story.mp4 was not written: the run contains no frames"
        story.notes.append(note)
        return {"file": None, "reason": "no frames"}

    body_w, body_h = (960, 800) if has_landscape else (480, 800)
    canvas_w, canvas_h = body_w, body_h + VIDEO_BAND

    try:
        font_main = ImageFont.truetype(FONT_PATH, 16)
        font_sub = ImageFont.truetype(FONT_PATH, 13)
    except OSError:
        font_main = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    mp4_path = out_dir / "story.mp4"
    with tempfile.TemporaryDirectory(prefix="story-report-video-") as td:
        tmp = Path(td)
        concat_lines: list[str] = []
        last_png: Path | None = None
        for idx, (step, img_path, kind, dur) in enumerate(slides):
            canvas = Image.new("RGB", (canvas_w, canvas_h), (13, 17, 23))
            draw = ImageDraw.Draw(canvas)
            draw.rectangle((0, 0, canvas_w, VIDEO_BAND), fill=(22, 27, 34))
            draw.line((0, VIDEO_BAND - 1, canvas_w, VIDEO_BAND - 1), fill=(48, 54, 61))
            badge_color = (
                (63, 185, 80)
                if step.status == PASS
                else (255, 91, 143)
                if step.status == FAIL
                else (156, 184, 214)
                if step.status == NO_VERDICT
                else (255, 179, 71)
            )
            line1 = f"#{step.n:03d} [{step.status}] {step.action}"
            if len(line1) > (canvas_w // 9):
                line1 = line1[: max(10, canvas_w // 9 - 3)] + "..."
            line2 = f"{step.chapter} | {kind} | {img_path.name} | {dur:.2f}s"
            if len(line2) > (canvas_w // 7):
                line2 = line2[: max(10, canvas_w // 7 - 3)] + "..."
            draw.text((10, 7), line1, fill=badge_color, font=font_main)
            draw.text((10, 31), line2, fill=(139, 148, 158), font=font_sub)

            with Image.open(img_path) as src:
                frame_rgb = src.convert("RGB")
                if frame_rgb.width > body_w or frame_rgb.height > body_h:
                    frame_rgb.thumbnail((body_w, body_h), Image.Resampling.LANCZOS)
                ox = (body_w - frame_rgb.width) // 2
                oy = VIDEO_BAND + (body_h - frame_rgb.height) // 2
                canvas.paste(frame_rgb, (ox, oy))

            slide_png = tmp / f"slide_{idx:04d}.png"
            canvas.save(slide_png, "PNG")
            concat_lines.append(f"file '{slide_png.resolve()}'")
            concat_lines.append(f"duration {dur:.2f}")
            last_png = slide_png

        if last_png is not None:
            concat_lines.append(f"file '{last_png.resolve()}'")

        concat_file = tmp / "slides.txt"
        concat_file.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        cmd = [
            ffmpeg,
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-vf",
            "fps=8,format=yuv420p",
            "-c:v",
            "libx264",
            "-crf",
            "26",
            "-movflags",
            "+faststart",
            str(mp4_path),
        ]
        ok = run_cmd(cmd, timeout=180)
        if not ok or not mp4_path.is_file():
            mp4_path.unlink(missing_ok=True)
            note = "story.mp4 was not written: ffmpeg failed to encode slides"
            story.notes.append(note)
            return {"file": None, "reason": "ffmpeg failed"}

    data = mp4_path.read_bytes()
    total_dur = round(sum(dur for _, _, _, dur in slides), 2)
    story.notes.append(
        f"story.mp4 is a slideshow of {len(slides)} captured frames ({total_dur:.2f} s, {canvas_w}x{canvas_h}); "
        "not a real-time capture."
    )
    return {
        "file": "story.mp4",
        "slides": len(slides),
        "duration_seconds": total_dur,
        "width": canvas_w,
        "height": canvas_h,
        "bytes": len(data),
        "sha256": sha256_bytes(data),
        "timing": "recorded step share clamped to 0.4..4.0 s, else 1.5 s per frame",
    }


# ------------------------------------------------------------ Robot output.xml


def write_robot_xml(story: Story, out_dir: Path, img_cache: dict[Path, tuple[str, int, int]]) -> Path:
    from robot.result import Result, TestSuite

    meta = {k: v for k, v in story.ran}
    meta["source"] = story.source.name
    meta["verdict"] = story.status
    root = TestSuite(
        name=story.title,
        doc="\n".join(story.notes),
        metadata=meta,
        message=NO_VERDICT_MSG if story.status == NO_VERDICT else "",
        start_time=story.began,
    )

    for chapter in story.chapters:
        suite = root.suites.create(
            name=chapter.name,
            doc=chapter.doc,
            message=chapter.message or "",
        )
        for step in chapter.steps:
            st_start = (story.began + timedelta(seconds=step.offset)) if story.began is not None else None
            st_elapsed = timedelta(seconds=step.seconds) if step.seconds is not None else None
            rstatus = robot_status(step.status)
            tc_msg = step.error or (
                NO_VERDICT_MSG
                if step.status == NO_VERDICT
                else ("not run" if step.status == SKIP else "")
            )
            tc = suite.tests.create(
                name=f"{step.n:03d} [{step.device}] {step.action}",
                doc=step.timing,
                status=rstatus,
                message=tc_msg,
                start_time=st_start,
                elapsed_time=st_elapsed,
            )
            kw_args = (step.sent,) if step.sent else ()
            kw = tc.body.create_keyword(
                name=step.action,
                args=kw_args,
                status=rstatus,
                start_time=st_start,
                elapsed_time=st_elapsed,
            )
            for note in step.notes:
                kw.body.create_message(note, level="INFO")
            if step.error:
                kw.body.create_message(step.error, level="FAIL")
            for line in step.log:
                kw.body.create_message(line, level="INFO")
            for fpath in step.files:
                href = html.escape(rel_href(fpath, out_dir))
                kw.body.create_message(
                    f'File: <a href="{href}">{html.escape(fpath.name)}</a> ({fpath.stat().st_size} bytes)',
                    level="INFO",
                    html=True,
                )
            for frame_path, how in step.frames:
                uri, w, _ = inline_image(frame_path, img_cache)
                href = html.escape(rel_href(frame_path, out_dir))
                origin = "" if origin_of(frame_path) == DEVICE else f"{origin_of(frame_path)}: "
                cap = html.escape(f"{origin}{frame_path.name} — {how}")
                kw.body.create_message(
                    f'<p>{cap} (<a href="{href}">original</a>)</p>'
                    f'<img src="{uri}" width="{min(w, MAX_INLINE_WIDTH)}" style="max-width:480px;height:auto">',
                    level="INFO",
                    html=True,
                )
            for shot_path in step.host_screens:
                uri, w, _ = inline_image(shot_path, img_cache)
                href = html.escape(rel_href(shot_path, out_dir))
                cap = html.escape(f"{step.device}: {shot_path.name}")
                kw.body.create_message(
                    f'<p>{cap} (<a href="{href}">original</a>)</p>'
                    f'<img src="{uri}" width="{min(w, MAX_INLINE_WIDTH)}" style="max-width:480px;height:auto">',
                    level="INFO",
                    html=True,
                )
            for check_name, ok in step.checks:
                ckw = tc.body.create_keyword(
                    name=f"check: {check_name}",
                    status=PASS if ok else FAIL,
                )
                ckw.body.create_message(f"{check_name}: {PASS if ok else FAIL}", level="INFO" if ok else "FAIL")

        if chapter.checks:
            all_ok = all(ok for _, ok in chapter.checks)
            failed = [k for k, ok in chapter.checks if not ok]
            check_tc = suite.tests.create(
                name=f"checks of {chapter.name}",
                doc=f"{len(chapter.checks) - len(failed)} of {len(chapter.checks)} checks passed",
                status=PASS if all_ok else FAIL,
                message=("failed checks: " + ", ".join(failed)) if failed else "",
            )
            for check_name, ok in chapter.checks:
                ckw = check_tc.body.create_keyword(
                    name=check_name,
                    status=PASS if ok else FAIL,
                )
                ckw.body.create_message(f"{check_name}: {PASS if ok else FAIL}", level="INFO" if ok else "FAIL")

        if not suite.tests or (chapter.status == FAIL and not any(t.status == FAIL for t in suite.tests)):
            suite.tests.create(
                name=f"verdict of {chapter.name}",
                doc=chapter.doc,
                status=robot_status(chapter.status),
                message=chapter.message or "",
            )

    if story.status == FAIL and root.status != FAIL:
        root.tests.create(
            name="verdict of run",
            doc="top-level run verdict",
            status=FAIL,
            message=story.error or "run marked as failed",
        )

    xml_path = out_dir / "output.xml"
    Result(suite=root).save(xml_path)
    return xml_path


def run_rebot(xml_path: Path, robot_dir: Path) -> tuple[int, str]:
    import robot

    robot_dir.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    rc = robot.rebot(str(xml_path), outputdir=str(robot_dir), stdout=buf, stderr=buf)
    return int(rc), buf.getvalue()


# ----------------------------------------------------------- self-contained HTML


HTML_CSS = f"""
*{{box-sizing:border-box}}
body{{margin:0;background:{PALETTE["bg"]};color:{PALETTE["fg"]};font:14px/1.45 system-ui,-apple-system,sans-serif}}
a{{color:{PALETTE["link"]};text-decoration:none}} a:hover{{text-decoration:underline}}
code,pre{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:{PALETTE["code"]}}}
pre{{background:#0a0e14;border:1px solid {PALETTE["border"]};border-radius:6px;padding:10px;overflow-x:auto;white-space:pre-wrap;word-break:break-word;margin:6px 0}}
.top{{background:{PALETTE["surface"]};border-bottom:1px solid {PALETTE["border"]};padding:14px 18px}}
.top-row{{display:flex;align-items:center;gap:12px;flex-wrap:wrap}}
h1{{margin:0;font-size:19px}}
.badge{{display:inline-block;padding:2px 8px;border-radius:12px;font-size:12px;font-weight:700;letter-spacing:.03em}}
.PASS{{background:rgba(63,185,80,.18);color:{PALETTE["pass"]};border:1px solid rgba(63,185,80,.45)}}
.FAIL{{background:rgba(255,91,143,.18);color:{PALETTE["fail"]};border:1px solid rgba(255,91,143,.45)}}
.SKIP{{background:rgba(255,179,71,.18);color:{PALETTE["warn"]};border:1px solid rgba(255,179,71,.45)}}
.NO-VERDICT{{background:rgba(156,184,214,.18);color:{PALETTE["code"]};border:1px solid rgba(156,184,214,.45)}}
.stats{{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px}}
.stat{{background:{PALETTE["bg"]};border:1px solid {PALETTE["border"]};border-radius:6px;padding:6px 12px;font-size:13px}}
.stat b{{display:block;font-size:11px;color:{PALETTE["muted"]};text-transform:uppercase;letter-spacing:.04em}}
.meta-bar{{margin-top:10px;font-size:12px;color:{PALETTE["muted"]}}}
.meta-bar details{{margin-top:6px}}
.meta-grid{{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;margin-top:6px;font-size:12px}}
.meta-grid dt{{color:{PALETTE["muted"]}}} .meta-grid dd{{margin:0;word-break:break-word}}
.notes{{margin:8px 0 0;padding-left:18px;font-size:12px;color:{PALETTE["muted"]}}}
.layout{{display:grid;grid-template-columns:360px 1fr;min-height:calc(100vh - 180px)}}
@media(max-width:900px){{.layout{{grid-template-columns:1fr}}}}
.tree{{border-right:1px solid {PALETTE["border"]};background:{PALETTE["surface"]};overflow-y:auto;max-height:calc(100vh - 140px);position:sticky;top:0}}
.filters{{display:flex;gap:6px;padding:10px;border-bottom:1px solid {PALETTE["border"]};position:sticky;top:0;background:{PALETTE["surface"]};z-index:2}}
.filters button{{background:{PALETTE["bg"]};color:{PALETTE["fg"]};border:1px solid {PALETTE["border"]};border-radius:5px;padding:4px 9px;cursor:pointer;font-size:12px}}
.filters button.active{{border-color:{PALETTE["link"]};color:{PALETTE["link"]}}}
.chapter{{border-bottom:1px solid {PALETTE["border"]}}}
.chapter-head{{display:flex;align-items:center;gap:8px;padding:8px 10px;cursor:pointer;background:#131820;font-weight:600;font-size:13px}}
.chapter-head:hover{{background:#1b2230}}
.chapter-head .cname{{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.chapter-head .ckind{{font-size:11px;color:{PALETTE["muted"]};font-weight:400}}
.chapter.collapsed .chapter-steps{{display:none}}
.step-item{{display:flex;align-items:center;gap:6px;padding:6px 10px 6px 20px;cursor:pointer;border-top:1px solid #1b2028;font-size:12.5px}}
.step-item:hover{{background:#1c2330}}
.step-item.selected{{background:#1d2b3e;border-left:3px solid {PALETTE["link"]};padding-left:17px}}
.step-item .snum{{color:{PALETTE["muted"]};font-family:monospace;min-width:28px}}
.step-item .sact{{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.step-item .sdev{{font-size:11px;color:{PALETTE["muted"]};white-space:nowrap}}
.step-item .sdot{{font-size:11px;color:{PALETTE["link"]}}}
.detail{{padding:18px 22px;overflow-y:auto}}
.nav-row{{display:flex;gap:8px;align-items:center;margin-bottom:14px}}
.nav-row button{{background:{PALETTE["surface"]};color:{PALETTE["fg"]};border:1px solid {PALETTE["border"]};border-radius:5px;padding:5px 11px;cursor:pointer;font-size:12px}}
.nav-row button:hover{{border-color:{PALETTE["link"]}}}
.card{{background:{PALETTE["surface"]};border:1px solid {PALETTE["border"]};border-radius:8px;padding:14px 16px;margin-bottom:14px}}
.card h2{{margin:0 0 8px;font-size:15px}}
.card h3{{margin:12px 0 6px;font-size:13px;color:{PALETTE["muted"]};text-transform:uppercase;letter-spacing:.04em}}
.err-box{{background:rgba(255,91,143,.12);border:1px solid rgba(255,91,143,.45);border-radius:6px;padding:10px 12px;color:{PALETTE["fail"]};margin:8px 0}}
.note-box{{background:rgba(255,179,71,.10);border:1px solid rgba(255,179,71,.35);border-radius:6px;padding:8px 12px;color:{PALETTE["warn"]};margin:6px 0;font-size:13px}}
.media-grid{{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}}
.media-box{{background:#0a0e14;border:1px solid {PALETTE["border"]};border-radius:6px;padding:8px;max-width:500px}}
.media-box img{{display:block;max-width:480px;width:100%;height:auto;border-radius:4px}}
.media-cap{{margin-top:6px;font-size:12px;color:{PALETTE["muted"]}}}
table.checks{{border-collapse:collapse;width:100%;font-size:13px}}
table.checks td,table.checks th{{padding:6px 8px;border-bottom:1px solid {PALETTE["border"]};text-align:left}}
.screen-meta{{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;font-size:13px}}
.screen-meta dt{{color:{PALETTE["muted"]}}} .screen-meta dd{{margin:0;white-space:pre-wrap}}
.video-wrap video{{max-width:480px;width:100%;border:1px solid {PALETTE["border"]};border-radius:6px;background:#000}}
"""


HTML_JS = """
const DATA = JSON.parse(document.getElementById('story-data').textContent);
const detailEl = document.getElementById('detail');
let currentKind = 'step';
let currentId = DATA.steps.length ? DATA.steps[0].n : 0;
let activeFilter = 'all';

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function statusClass(s) {
  return String(s ?? '').replace(/\\s+/g, '-');
}

function renderScreen(scr) {
  if (!scr) return '';
  const btns = (scr.buttons || []).map(b => typeof b === 'object' ? (b.text || '') : String(b)).filter(Boolean);
  let h = '<h3>Device screen event</h3><dl class="screen-meta">';
  if (scr.screen) h += `<dt>screen</dt><dd><code>${esc(scr.screen)}</code> (template <code>${esc(scr.template || '')}</code>, seq ${esc(scr.seq ?? '')})</dd>`;
  if (scr.title) h += `<dt>title</dt><dd>${esc(scr.title)}</dd>`;
  if (scr.message) h += `<dt>message</dt><dd>${esc(scr.message)}</dd>`;
  if (scr.note) h += `<dt>note</dt><dd>${esc(scr.note)}</dd>`;
  if (btns.length) h += `<dt>buttons</dt><dd>${btns.map(b => '<code>' + esc(b) + '</code>').join(' ')}</dd>`;
  h += '</dl>';
  return h;
}

function renderMedia(items, heading) {
  if (!items || !items.length) return '';
  let h = `<h3>${esc(heading)}</h3><div class="media-grid">`;
  for (const m of items) {
    h += `<div class="media-box"><img src="${m.uri}" alt="${esc(m.name)}">`;
    h += `<div class="media-cap"><b>${esc(m.caption)}</b>`;
    if (m.placed) h += ` &mdash; ${esc(m.placed)}`;
    h += ` (<a href="${esc(m.href)}" target="_blank">open original</a>)</div></div>`;
  }
  h += '</div>';
  return h;
}

function renderChecks(checks) {
  if (!checks || !checks.length) return '';
  let h = '<h3>Checks</h3><table class="checks"><thead><tr><th>Check</th><th>Verdict</th></tr></thead><tbody>';
  for (const c of checks) {
    const cls = c.pass ? 'PASS' : 'FAIL';
    h += `<tr><td><code>${esc(c.name)}</code></td><td><span class="badge ${cls}">${cls}</span></td></tr>`;
  }
  h += '</tbody></table>';
  return h;
}

function renderStep(n) {
  const st = DATA.steps.find(s => s.n === n);
  if (!st) { detailEl.innerHTML = '<div class="card">No steps in this run.</div>'; return; }
  currentKind = 'step';
  currentId = n;
  document.querySelectorAll('.step-item').forEach(el => el.classList.toggle('selected', Number(el.dataset.step) === n));
  const idx = DATA.steps.indexOf(st);
  let h = `<div class="nav-row">
    <button onclick="goStep(${idx > 0 ? DATA.steps[idx - 1].n : st.n})">&larr; Prev</button>
    <button onclick="goStep(${idx + 1 < DATA.steps.length ? DATA.steps[idx + 1].n : st.n})">Next &rarr;</button>
    <span style="color:#8b949e;font-size:12px">Step ${st.n} of ${DATA.steps.length} &middot; chapter: ${esc(st.chapter)}</span>
  </div>`;
  h += `<div class="card">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
      <span class="badge ${esc(statusClass(st.status))}">${esc(st.status)}</span>
      <h2 style="margin:0">#${st.n} &middot; ${esc(st.action)}</h2>
    </div>
    <div style="margin-top:6px;font-size:12px;color:#8b949e">
      Device: <b>${esc(st.device)}</b> &middot; Offset: ${esc(st.offset)} s &middot; Timing: ${esc(st.timing)}
    </div>`;
  if (st.error) h += `<div class="err-box"><b>Error:</b> ${esc(st.error)}</div>`;
  for (const note of st.notes || []) {
    h += `<div class="note-box">${esc(note)}</div>`;
  }
  if (st.sent !== null && st.sent !== undefined) {
    h += `<h3>Sent</h3><pre>${esc(st.sent)}</pre>`;
  }
  const frames = st.frames || [];
  h += renderMedia(frames.filter(f => f.device === st.device), 'Device screen frames');
  for (const who of [...new Set(frames.filter(f => f.device !== st.device).map(f => f.device))]) {
    h += renderMedia(frames.filter(f => f.device === who), `Frames of ${who}`);
  }
  h += renderMedia(st.host_screens, 'Host screenshots');
  h += renderScreen(st.screen);
  if (st.files && st.files.length) {
    h += '<h3>Files</h3><ul>';
    for (const f of st.files) {
      h += `<li><a href="${esc(f.href)}" target="_blank">${esc(f.name)}</a> (${esc(f.bytes)} bytes)</li>`;
    }
    h += '</ul>';
  }
  h += renderChecks(st.checks);
  if (st.log && st.log.length) {
    h += `<h3>Log (${st.log.length} lines)</h3><pre>${esc(st.log.join('\\n'))}</pre>`;
  }
  h += '</div>';
  detailEl.innerHTML = h;
}

function renderChapter(ci) {
  const ch = DATA.chapters[ci];
  if (!ch) return;
  currentKind = 'chapter';
  currentId = ci;
  document.querySelectorAll('.step-item').forEach(el => el.classList.remove('selected'));
  let h = `<div class="card">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
      <span class="badge ${esc(statusClass(ch.status))}">${esc(ch.status)}</span>
      <h2 style="margin:0">${esc(ch.name)}</h2>
      <span style="font-size:12px;color:#8b949e">${esc(ch.kind)}${ch.seconds !== null ? ' &middot; ' + esc(ch.seconds) + ' s' : ''}</span>
    </div>
    <p style="color:#8b949e;margin:8px 0">${esc(ch.doc)}</p>`;
  if (ch.message) h += `<div class="${ch.status === 'FAIL' ? 'err-box' : 'note-box'}">${esc(ch.message)}</div>`;
  h += renderChecks(ch.checks);
  if (ch.said && ch.said.length) {
    h += '<details style="margin-top:10px"><summary style="cursor:pointer;color:#8b949e">Recorded fields (' + ch.said.length + ')</summary><dl class="meta-grid">';
    for (const [k, v] of ch.said) {
      h += `<dt>${esc(k)}</dt><dd><code>${esc(v)}</code></dd>`;
    }
    h += '</dl></details>';
  }
  h += '</div>';
  detailEl.innerHTML = h;
}

function goStep(n) {
  renderStep(n);
  const el = document.querySelector(`.step-item[data-step="${n}"]`);
  if (el) el.scrollIntoView({block: 'nearest'});
}

function setFilter(mode) {
  activeFilter = mode;
  document.querySelectorAll('.filters button').forEach(b => b.classList.toggle('active', b.dataset.filter === mode));
  document.querySelectorAll('.step-item').forEach(el => {
    const status = el.dataset.status;
    const hasMedia = el.dataset.media === '1';
    let show = true;
    if (mode === 'fail') show = (status === 'FAIL');
    else if (mode === 'media') show = hasMedia;
    el.style.display = show ? '' : 'none';
  });
  document.querySelectorAll('.chapter').forEach(chEl => {
    if (mode === 'all') { chEl.style.display = ''; return; }
    const hasVisibleStep = Array.from(chEl.querySelectorAll('.step-item')).some(s => s.style.display !== 'none');
    if (mode === 'fail') chEl.style.display = (chEl.dataset.status === 'FAIL' || hasVisibleStep) ? '' : 'none';
    else chEl.style.display = hasVisibleStep ? '' : 'none';
  });
}

document.addEventListener('keydown', e => {
  if (currentKind !== 'step' || !DATA.steps.length) return;
  const idx = DATA.steps.findIndex(s => s.n === currentId);
  if ((e.key === 'ArrowDown' || e.key === 'j') && idx + 1 < DATA.steps.length) {
    e.preventDefault(); goStep(DATA.steps[idx + 1].n);
  } else if ((e.key === 'ArrowUp' || e.key === 'k') && idx > 0) {
    e.preventDefault(); goStep(DATA.steps[idx - 1].n);
  }
});

const firstFailStep = DATA.steps.find(s => s.status === 'FAIL');
const firstFailChap = DATA.chapters.findIndex(c => c.status === 'FAIL');
if (firstFailStep) {
  renderStep(firstFailStep.n);
} else if (firstFailChap >= 0) {
  renderChapter(firstFailChap);
} else if (DATA.steps.length) {
  renderStep(DATA.steps[0].n);
} else if (DATA.chapters.length) {
  renderChapter(0);
}
"""


def write_html(story: Story, out_dir: Path, img_cache: dict[Path, tuple[str, int, int]]) -> Path:
    stats = compute_stats(story)

    js_steps = []
    for st in story.steps:
        frames_payload = []
        for fpath, how in st.frames:
            uri, _, _ = inline_image(fpath, img_cache)
            origin = origin_of(fpath)
            caption = fpath.name if origin == st.device else f"{origin}: {fpath.name}"
            frames_payload.append(
                {"name": fpath.name, "caption": caption, "device": origin, "placed": how,
                 "href": rel_href(fpath, out_dir), "uri": uri}
            )
        host_payload = []
        for spath in st.host_screens:
            uri, _, _ = inline_image(spath, img_cache)
            host_payload.append(
                {"name": spath.name, "caption": spath.name, "placed": "", "href": rel_href(spath, out_dir), "uri": uri}
            )
        files_payload = [
            {"name": fp.name, "href": rel_href(fp, out_dir), "bytes": fp.stat().st_size if fp.is_file() else 0}
            for fp in st.files
        ]
        js_steps.append(
            {
                "n": st.n,
                "chapter": st.chapter,
                "device": st.device,
                "action": st.action,
                "status": st.status,
                "offset": round(st.offset, 3),
                "timing": st.timing,
                "sent": st.sent,
                "error": st.error,
                "notes": st.notes,
                "screen": st.screen,
                "frames": frames_payload,
                "host_screens": host_payload,
                "files": files_payload,
                "checks": [{"name": k, "pass": ok} for k, ok in st.checks],
                "log": st.log,
            }
        )

    js_chapters = [
        {
            "name": ch.name,
            "kind": ch.kind,
            "status": ch.status,
            "message": ch.message,
            "doc": ch.doc,
            "seconds": round(ch.seconds, 3) if ch.seconds is not None else None,
            "checks": [{"name": k, "pass": ok} for k, ok in ch.checks],
            "said": ch.said,
        }
        for ch in story.chapters
    ]

    payload_json = json.dumps({"chapters": js_chapters, "steps": js_steps}, ensure_ascii=False).replace("</", "<\\/")

    dur_text = f"{stats['duration_seconds']:.2f} s" if stats["duration_seconds"] is not None else "not in the run directory"

    tree_parts: list[str] = []
    for ci, ch in enumerate(story.chapters):
        step_rows = []
        for st in ch.steps:
            has_media = "1" if (st.frames or st.host_screens) else "0"
            media_tag = '<span class="sdot" title="has frame">[img]</span>' if has_media == "1" else ""
            step_rows.append(
                f'<div class="step-item" data-step="{st.n}" data-status="{html.escape(st.status)}" data-media="{has_media}" '
                f'onclick="goStep({st.n})">'
                f'<span class="snum">#{st.n}</span>'
                f'<span class="sact" title="{html.escape(st.action)}">{html.escape(st.action)}</span>'
                f'{media_tag}'
                f'<span class="sdev">{html.escape(st.device)}</span>'
                f'<span class="badge {html.escape(status_class(st.status))}">{html.escape(st.status)}</span>'
                f"</div>"
            )
        tree_parts.append(
            f'<div class="chapter" data-status="{html.escape(ch.status)}">'
            f'<div class="chapter-head" onclick="renderChapter({ci})">'
            f'<span class="badge {html.escape(status_class(ch.status))}">{html.escape(ch.status)}</span>'
            f'<span class="cname" title="{html.escape(ch.name)}">{html.escape(ch.name)}</span>'
            f'<span class="ckind">{len(ch.steps)} steps</span>'
            f"</div>"
            f'<div class="chapter-steps">{"".join(step_rows)}</div>'
            f"</div>"
        )

    meta_rows = "".join(f"<dt>{html.escape(k)}</dt><dd><code>{html.escape(v)}</code></dd>" for k, v in story.ran)
    notes_html = "".join(f"<li>{html.escape(n)}</li>" for n in story.notes)

    video_block = ""
    if story.video.get("file"):
        video_block = (
            f'<details class="video-wrap"><summary style="cursor:pointer;margin-top:6px">Video slideshow '
            f'(<a href="{html.escape(story.video["file"])}">story.mp4</a>, {story.video.get("slides", 0)} frames, '
            f'{story.video.get("duration_seconds", 0)} s)</summary>'
            f'<video controls preload="metadata" src="{html.escape(story.video["file"])}"></video></details>'
        )
    else:
        reason = story.video.get("reason", "not generated")
        video_block = f'<div style="margin-top:4px">Video: not written ({html.escape(str(reason))})</div>'

    chapters_stat = ""
    if stats["journeys_total"]:
        chapters_stat = (
            f'<div class="stat"><b>Journeys</b>'
            f'{stats["journeys_pass"]} PASS / {stats["journeys_fail"]} FAIL / {stats["journeys_skip"]} SKIP '
            f'({stats["journeys_total"]} total)</div>'
        )
    elif stats["run_steps_total"]:
        chapters_stat = (
            f'<div class="stat"><b>Run steps</b>'
            f'{stats["run_steps_pass"]} PASS / {stats["run_steps_fail"]} FAIL / {stats["run_steps_skip"]} SKIP '
            f'({stats["run_steps_total"]} total)</div>'
        )
    elif story.status == NO_VERDICT:
        chapters_stat = '<div class="stat"><b>Verdict</b>NO VERDICT (console.log only)</div>'

    if stats["steps_no_verdict"]:
        if stats["steps_pass"] == 0:
            steps_stat = (
                f'{stats["steps_no_verdict"]} NO VERDICT / {stats["steps_fail"]} FAIL / '
                f'{stats["steps_skip"]} SKIP ({stats["steps_total"]} total)'
            )
        else:
            steps_stat = (
                f'{stats["steps_pass"]} PASS / {stats["steps_fail"]} FAIL / '
                f'{stats["steps_skip"]} SKIP / {stats["steps_no_verdict"]} NO VERDICT ({stats["steps_total"]} total)'
            )
    else:
        steps_stat = (
            f'{stats["steps_pass"]} PASS / {stats["steps_fail"]} FAIL / '
            f'{stats["steps_skip"]} SKIP ({stats["steps_total"]} total)'
        )

    top_banner = ""
    if story.status == FAIL:
        reasons = failed_summaries(story)
        if reasons:
            top_banner = f'<div class="err-box"><b>Failed:</b> {html.escape("; ".join(reasons))}</div>'
    elif story.status == NO_VERDICT:
        top_banner = (
            '<div class="note-box"><b>NO VERDICT:</b> this directory has console.log and no journey.json '
            'or result.json. Steps and log lines are shown as recorded; this is not a PASS.</div>'
        )

    fail_filter_count = max(stats["steps_fail"], stats["chapters_fail"])

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(story.title)}</title>
<style>{HTML_CSS}</style>
</head>
<body>
<div class="top">
  <div class="top-row">
    <span class="badge {html.escape(status_class(story.status))}">{html.escape(story.status)}</span>
    <h1>{html.escape(story.title)}</h1>
  </div>
  {top_banner}
  <div class="stats">
    {chapters_stat}
    <div class="stat"><b>Steps</b>{steps_stat}</div>
    <div class="stat"><b>Checks</b>{stats["checks_pass"]} PASS / {stats["checks_fail"]} FAIL ({stats["checks_total"]} total)</div>
    <div class="stat"><b>Frames</b>{stats["device_frames"]} device, {stats["wallet_frames"]} wallet,{f" {stats['wire_frames']} wire," if stats["wire_frames"] else ""} {stats["host_screens"]} host</div>
    <div class="stat"><b>Duration</b>{html.escape(dur_text)}</div>
    <div class="stat"><b>Executor</b>{html.escape(story.executor)}</div>
    <div class="stat"><b>Artifacts</b><a href="output.xml">output.xml</a> &middot; <a href="timeline.json">timeline.json</a></div>
  </div>
  <div class="meta-bar">
    {video_block}
    <details>
      <summary style="cursor:pointer">Run &amp; firmware identity ({len(story.ran)} fields)</summary>
      <dl class="meta-grid">{meta_rows}</dl>
    </details>
    <details open>
      <summary style="cursor:pointer">How this report was built ({len(story.notes)} notes)</summary>
      <ul class="notes">{notes_html}</ul>
    </details>
  </div>
</div>
<div class="layout">
  <aside class="tree">
    <div class="filters">
      <button class="active" data-filter="all" onclick="setFilter('all')">All ({stats["steps_total"]})</button>
      <button data-filter="fail" onclick="setFilter('fail')">Failed ({fail_filter_count})</button>
      <button data-filter="media" onclick="setFilter('media')">With frames</button>
    </div>
    {"".join(tree_parts)}
  </aside>
  <main class="detail" id="detail"></main>
</div>
<script id="story-data" type="application/json">{payload_json}</script>
<script>{HTML_JS}</script>
</body>
</html>
"""
    html_path = out_dir / "index.html"
    html_path.write_text(page, encoding="utf-8")
    return html_path


# --------------------------------------------------------------- timeline.json


def write_timeline(story: Story, out_dir: Path) -> Path:
    data = {
        "tool": TOOL,
        "title": story.title,
        "source": story.source.name,
        "executor": story.executor,
        "status": story.status,
        "ran": dict(story.ran),
        "notes": story.notes,
        "video": story.video,
        "statistics": compute_stats(story),
        "chapters": [ch.to_dict(story.source) for ch in story.chapters],
        "steps": [st.to_dict(story.source) for st in story.steps],
    }
    path = out_dir / "timeline.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ entrypoint


def build_report(
    run_dir: Path,
    out_dir: Path | None = None,
    title: str | None = None,
    video: bool = True,
    rebot: bool = False,
    ffmpeg_bin: str | None = None,
) -> dict:
    run = run_dir.resolve()
    story = load_story(run, title=title)
    out = (out_dir or (run / "report")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if video:
        story.video = build_video(story, out, ffmpeg_bin=ffmpeg_bin)
    else:
        story.video = {"file": None, "reason": "disabled by --no-video"}
        story.notes.append("story.mp4 was not written: disabled by --no-video")

    img_cache: dict[Path, tuple[str, int, int]] = {}
    xml_path = write_robot_xml(story, out, img_cache)
    html_path = write_html(story, out, img_cache)
    timeline_path = write_timeline(story, out)

    rebot_info = None
    if rebot:
        robot_dir = out / "robot"
        rc, output = run_rebot(xml_path, robot_dir)
        rebot_info = {"rc": rc, "dir": str(robot_dir), "output": output.strip()}

    return {
        "story": story,
        "stats": compute_stats(story),
        "out": out,
        "index_html": html_path,
        "output_xml": xml_path,
        "timeline_json": timeline_path,
        "video": story.video,
        "rebot": rebot_info,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build an end-to-end story report from a run directory.")
    parser.add_argument("run_dir", type=Path, help="Run directory written by journey.py or sparrow_card.py")
    parser.add_argument("--out", type=Path, default=None, help="Output report directory (default: <run_dir>/report)")
    parser.add_argument("--title", default=None, help="Override story title")
    parser.add_argument("--no-video", action="store_true", help="Skip generating story.mp4")
    parser.add_argument("--rebot", action="store_true", help="Also run rebot on output.xml into <out>/robot/")
    args = parser.parse_args(argv)

    try:
        result = build_report(
            args.run_dir,
            out_dir=args.out,
            title=args.title,
            video=not args.no_video,
            rebot=args.rebot,
        )
    except (FileNotFoundError, UnreadableRunError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    stats = result["stats"]
    story = result["story"]
    print(format_summary_line(story, stats))
    print(f"wrote: {result['out']}")
    if result["rebot"] is not None:
        print(f"rebot rc={result['rebot']['rc']}: {result['rebot']['output']}")
    return 0 if story.status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
