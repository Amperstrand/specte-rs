"""Capture what an implementation shows at every step of a story: the pixels, the snapshot, the provenance.

Two executors, both without a camera, both the pixels the panel of 480 by 800 shows:

``legacy_sim``
    Specter-DIY at the revision the spec names (`spec/theme.json`, ``legacy_commit``), its unix
    build (MicroPython and LVGL 6) on a private X server the size of the panel. A capture is a
    grab of that server (what ``DeviceSession.capture`` does for ``legacy_sim``).
``rust_renderer``
    The device application of specte-rs (``specte-device::Session``) on the loopback, drawn by
    ``specte-render`` (embedded-graphics), the one renderer of the firmware. A capture is the
    answer of the console's ``!fb``: the framebuffer as the display controller scans it out
    (ARGB8888), decoded by the harness for both firmwares with the same code.

Per story and executor one directory: ``manifest.json`` (the provenance of every image) and
``steps/sNNN.png``, one image per step of the story at rest. The frame of step 0 is the first
screen of a fresh device.

At rest means: the screen the step expects has come up (or the device shows another, which is
then what the comparison sees), the active screen read again says the same, and a second
capture of it was taken right after. The number of pixels the two captures differ by is in the
manifest (``probe_changed``): above zero, the screen moves by itself (an animation, a clock,
words drawn at random) and no comparison may read it as a difference between the two
implementations.

The first screen the device reports after an action is captured too, before the one at rest:
when the two are not the same screen it is kept as ``steps/tNNN.png``, a transition. A
transition is caught as it passes: the capture takes a third of a second on the legacy
simulator, so what it holds may be a little later than the event that triggered it. It is
evidence to look at, not a measurement.

Nothing sleeps for a fixed time to let a screen settle, and nothing is masked here: what is
drawn is what is kept.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.device import DeviceSession, screen_summary  # noqa: E402
from specter_harness.expectations import check_expectation, snapshot_template  # noqa: E402
from specter_harness.keywords import HOST_SCREEN_GRACE, HOST_SCREENS_AT_MOST  # noqa: E402
from specter_harness.spec import SYMBOL_ALIASES  # noqa: E402

SCHEMA = "specte-visual-capture/1"
EXECUTORS = ("legacy_sim", "rust_renderer")
PANEL = (480, 800)
FIRST_SECONDS = 0.6      # how long the first screen after an action is waited for
EXPECT_SECONDS = 20.0    # how long the screen a step expects is waited for
AT_REST_AT_MOST = 6      # how often the active screen may be read again before it gives up
CONSOLE_PORT = 7100      # the loopback console, in the private network namespace of the capture
WIDGETS_SECONDS = 5.0    # how long the loopback is given to say what it holds of the screen


# ------------------------------------------------------------------ inputs
def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def git_revision(root: Path) -> dict:
    """The tree the capture runs in: the commit, and whether anything in it is not committed."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True).stdout.strip()
    try:
        return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))}
    except OSError:
        return {"commit": None, "dirty": None}


def default_loopback() -> Path | None:
    """The loopback example built for the host, where cargo leaves it."""
    env = os.environ.get("SPECTER_VISUAL_LOOPBACK")
    if env:
        return Path(env)
    targets = []
    if os.environ.get("CARGO_TARGET_DIR"):
        targets.append(Path(os.environ["CARGO_TARGET_DIR"]))
    targets.append(ROOT / "rust" / "board" / "target")
    for target in targets:
        binary = target / "x86_64-unknown-linux-gnu" / "debug" / "examples" / "loopback"
        if binary.is_file():
            return binary
    return None


_DIGESTS: dict = {}


def digest_file(path: Path) -> str:
    """The digest of a file, read once while its time and size stand: a binary is asked of every story."""
    path = Path(path)
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key not in _DIGESTS:
        _DIGESTS[key] = sha256_file(path)
    return _DIGESTS[key]


def driver_digest() -> str:
    """The digest of the code that makes a capture what it is: the driver, the stories, the
    harness and the trace of the simulator. A capture is kept only while this stands."""
    if "driver" not in _DIGESTS:
        files = [ROOT / "tools" / "visual" / "capture.py", ROOT / "tools" / "visual" / "stories.py",
                 ROOT / "tools" / "legacy_sim" / "trace_sim.py", ROOT / "tools" / "netns-exec",
                 *sorted((ROOT / "python" / "specter_harness").glob("*.py"))]
        h = hashlib.sha256()
        for f in files:
            h.update(f.name.encode())
            h.update(f.read_bytes() if f.is_file() else b"missing")
        _DIGESTS["driver"] = h.hexdigest()
    return _DIGESTS["driver"]


def legacy_tree(ev: dict | None) -> list[dict] | None:
    """The widgets the legacy's screen holds, as its trace describes them (tools/legacy_sim/trace_sim.py):
    the LVGL type of each, its box, its text and its state."""
    widgets = (ev or {}).get("widgets")
    if not isinstance(widgets, list):
        return None
    out = []
    for w in widgets:
        if not isinstance(w, dict) or "x" not in w:
            continue
        node = {"kind": w.get("t", ""), "role": w.get("role", ""), "box": [w.get("x"), w.get("y"), w.get("w"), w.get("h")]}
        node.update({k: w[k] for k in ("text", "hidden", "font", "ina", "on", "has_value", "style") if w.get(k) not in (None, False)})
        out.append(node)
    return out


def build_hint() -> str:
    return ("build it in rust/board with a build directory of its own, through heavy: "
            "CARGO_TARGET_DIR=<dir> heavy cargo build --locked --offline -p specte-device "
            "--example loopback --target x86_64-unknown-linux-gnu")


# ---------------------------------------------------------------- executors
class LegacySim:
    """Specter-DIY in its simulator, on a private X server the size of the panel."""

    name = "legacy_sim"
    capture_interface = "x11-grab-480x800x24"
    tree_interface = "trace-of-the-simulator:widgets"

    def __init__(self, legacy_root: Path | None, network: str) -> None:
        self.legacy_root = legacy_root
        self.network = network
        self.identity: dict | None = None

    def open(self, artifacts: Path) -> DeviceSession:
        d = DeviceSession(target="legacy_sim", legacy_root=self.legacy_root, network=self.network, fresh=True,
                          screenshots=True, artifacts=artifacts, log_path=artifacts / "legacy-sim.log")
        self.identity = d._backend.identity()
        return d

    def capture(self, d: DeviceSession, path: Path) -> dict:
        d._backend.capture(path)
        return {}

    def tree(self, d: DeviceSession, ev: dict) -> list[dict] | None:
        return legacy_tree(ev)

    def inputs(self, story: dict) -> dict:
        info = (self.identity or {}).get("binary") or {}
        return {"driver": driver_digest(), "story": story["fixture_sha256"],
                "simulator": info.get("sha256"), "legacy_tree": canonical((self.identity or {}).get("tree"))}

    def provenance(self) -> dict:
        info = self.identity or {}
        return {
            "implementation": "specter-diy",
            "revision": info.get("application", {}).get("commit"),
            "binary": info.get("binary", {}),
            "code": info.get("code"),
            "tree": info.get("tree", {}),
            "boot": info.get("boot", {}),
            "sd": info.get("sd"),
            "renderer": "LVGL 6 (unix simulator, SDL)",
        }

    def close(self) -> None:
        pass


class RustRenderer:
    """The device application of specte-rs on the loopback; a capture is `!fb`."""

    name = "rust_renderer"
    capture_interface = "console-!fb-argb8888-rle"
    tree_interface = "console-!widgets"

    def __init__(self, loopback: Path, card: Path | None, network: str) -> None:
        self.loopback = loopback
        self.card = card
        self.network = network
        self.server: subprocess.Popen | None = None
        self.url: str | None = None
        self.identity: dict | None = None
        self.log: Path | None = None

    def start_server(self, work: Path) -> None:
        cmd = [sys.executable, str(ROOT / "rust" / "board" / "tools" / "loopback_console.py"),
               "--loopback", str(self.loopback), "--port", str(CONSOLE_PORT), "--quiet"]
        if self.card is not None:
            cmd += ["--sd", str(self.card)]
        self.log = work / "loopback-console.log"
        with open(self.log, "wb") as log:
            self.server = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True)
        line = self.server.stdout.readline() if self.server.stdout else ""
        self.url = line.strip() if line.startswith("socket://") else None
        if self.url is None:
            self.stop_server()
            raise RuntimeError(f"the loopback console did not say its address; see {self.log}")

    def stop_server(self) -> None:
        if self.server is not None:
            self.server.terminate()
            try:
                self.server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.server.kill()
            self.server = None

    def open(self, artifacts: Path) -> DeviceSession:
        if self.url is None:
            raise RuntimeError("the loopback console is not started")
        os.environ["SPECTER_BOARD_CONSOLE"] = self.url
        d = DeviceSession(target="serial", fresh=True, screenshots=True, artifacts=artifacts,
                          log_path=artifacts / "board.log")
        self.identity = d._backend.read_identity()
        return d

    def capture(self, d: DeviceSession, path: Path) -> dict:
        """One `!fb`: the dump collected as the harness collects it, decoded and written by the
        harness (`decode_frame`, `frame_to_image`), with the digest of the raw pixels."""
        from specter_harness.serial_board import decode_frame, frame_to_image

        board = d._backend
        header, parts, ack = board.framebuffer(60)
        frame = decode_frame(header, parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        frame_to_image(header, frame).save(path)
        board.dump = dict(ack, frame=header)
        return {"frame_sha256": hashlib.sha256(frame).hexdigest(), "frame_runs": ack.get("runs"),
                "frame_bytes": ack.get("bytes"), "frame_ms": ack.get("ms")}

    def tree(self, d: DeviceSession, ev: dict) -> list[dict] | None:
        """`!widgets`: what the renderer holds of the screen now, every widget with its box."""
        event = d._backend._ask("!widgets", lambda ev: ev.get("event") == "widgets", WIDGETS_SECONDS)
        return event.get("widgets") if event else None

    def inputs(self, story: dict) -> dict:
        return {"driver": driver_digest(), "story": story["fixture_sha256"], "loopback": digest_file(Path(self.loopback))}

    def provenance(self) -> dict:
        ident = self.identity or {}
        tree = git_revision(ROOT)
        return {
            "implementation": "specte-rs",
            "revision": tree["commit"],
            "tree_dirty": tree["dirty"],
            "binary": {"path": str(self.loopback), "sha256": sha256_file(self.loopback)},
            "renderer": ident.get("renderer"),
            "spec": ident.get("spec"),
            "crypto": ident.get("crypto"),
            "wallet": ident.get("wallet"),
            "entropy": ident.get("entropy"),
            "clock": ident.get("clock"),
            "storage": ident.get("storage"),
            "keystore": ident.get("keystore"),
            "version": ident.get("version"),
        }

    def close(self) -> None:
        self.stop_server()


def executor_for(name: str, legacy_root: Path | None, loopback: Path | None, card: Path | None,
                 network: str):
    if name == "legacy_sim":
        return LegacySim(legacy_root, network)
    if name == "rust_renderer":
        if not loopback or not Path(loopback).is_file():
            raise SystemExit(f"visual: the loopback example is not built ({loopback}); {build_hint()}, "
                             "or name it with --loopback")
        return RustRenderer(Path(loopback), card, network)
    raise SystemExit(f"visual: unknown executor {name!r}; implemented: {', '.join(EXECUTORS)}")


# ------------------------------------------------------------------ images
def _pixels(path: Path):
    import numpy as np
    from PIL import Image

    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def pixel_digest(path: Path) -> tuple[str, int]:
    """The digest of the pixels of an image and its number of colours."""
    import numpy as np

    a = _pixels(path)
    return hashlib.sha256(a.tobytes()).hexdigest(), int(len(np.unique(a.reshape(-1, 3), axis=0)))


def changed_pixels(a: Path, b: Path) -> int:
    x, y = _pixels(a), _pixels(b)
    if x.shape != y.shape:
        return int(max(x.size, y.size) // 3)
    return int((x != y).any(axis=2).sum())


# ------------------------------------------------------------------ replay
def identity_of(ev: dict | None) -> dict | None:
    """What makes a screen the same screen as another: the snapshot without its sequence number."""
    if ev is None:
        return None
    snap = {k: ev.get(k) for k in ("template", "screen", "title", "note", "message", "labels", "buttons", "popup")}
    if isinstance(snap.get("buttons"), list):
        snap["buttons"] = [{k: b.get(k) for k in ("text", "value", "g", "key", "has_value")} if isinstance(b, dict) else b
                           for b in snap["buttons"]]
    return snap


def perform(d: DeviceSession, step: dict) -> None:
    a = step["action"]
    if a == "pin":
        d.enter_pin(step["value"])
    elif a == "click":
        d.click(SYMBOL_ALIASES.get(step["label"], step["label"]))
    elif a == "key":
        d.press_key(step["value"])
    elif a == "text":
        d.type_text(step["value"])
    elif a == "digits":
        d.enter_digits(step["value"])
    elif a == "mnemonic":
        d.enter_mnemonic(step["value"])
    else:
        raise ValueError(f"unsupported action {a!r}")


def queued(d: DeviceSession, takes, timeout: float, drops=None) -> dict | None:
    """The first event waiting on the GUI channel that `takes` accepts, within `timeout`; the
    events before it go back to the queue, as the channel's own waits do.

    The harness's `wait_screen` drops what is not a screen, which is right where it is used
    and wrong inside a request of the host: there the answer of the device is an event too
    (`{"event":"host",..}`), and the channel waiting for it must get it. `drops` names events
    that are read and thrown away on purpose: the acknowledgement of the host command, which
    the device sends when it has opened the screen of the request, before anything is tapped
    (SerialBoard answers a request by that acknowledgement when it finds it first)."""
    gui = d.gui
    deadline = time.monotonic() + timeout
    pending: list[dict] = []
    taken: dict | None = None
    try:
        while taken is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                ev = gui.events.get(timeout=remaining)
            except queue.Empty:
                break
            if takes(ev):
                taken = ev
            elif drops is not None and drops(ev):
                continue
            else:
                pending.append(ev)
    finally:
        for ev in pending:
            gui.events.put(ev)
    return taken


def is_host_ack(ev: dict) -> bool:
    return ev.get("event") == "ack" and ev.get("cmd") == "host"


def is_host_answer(ev: dict) -> bool:
    return ev.get("event") == "host"


class Capture:
    """One story on one executor."""

    def __init__(self, executor, story: dict, out_dir: Path) -> None:
        self.ex = executor
        self.story = story
        self.out = out_dir
        self.shots = out_dir / "steps"
        self.shots.mkdir(parents=True, exist_ok=True)
        self.steps: list[dict] = []
        self.error: str | None = None

    # -- one image, with what the device said of the screen it is of
    def shot(self, d: DeviceSession, name: str, ev: dict) -> dict:
        path = self.shots / f"{name}.png"
        extra = self.ex.capture(d, path)
        digest, colors = pixel_digest(path)
        ref = {"png": f"steps/{name}.png", "sha256_file": sha256_file(path), "pixels_sha256": digest,
               "colors": colors, **extra, "screen": screen_summary(ev), "seq": ev.get("seq") if ev else None,
               "template": (ev or {}).get("template")}
        tree = self.ex.tree(d, ev)
        if tree is not None:
            ref["tree"] = tree
        if name.startswith("h") and ev:
            ref["snapshot"] = identity_of(ev)     # a popup the host asked for: what the device said of it
        return ref

    def at_rest(self, d: DeviceSession, ev: dict) -> dict:
        """The screen at rest: the active screen is read again until two readings in a row agree
        (the answer comes when the device's loop is free, so a screen still being built is not
        read as one at rest)."""
        current = ev
        for _ in range(AT_REST_AT_MOST):
            again = d.current_screen(timeout=15)
            same = identity_of(again) == identity_of(current)
            current = again
            if same:
                break
        return current

    def probe(self, d: DeviceSession, i: int, stable: dict) -> None:
        """A second capture of the screen at rest, right after the first: how many pixels the two
        differ by. Above zero the screen moves by itself (an animation, a clock, words drawn at
        random). The image is not kept; its digest is."""
        path = self.shots / f"p{i:03d}.png"
        self.ex.capture(d, path)
        stable["probe_changed"] = changed_pixels(self.out / stable["png"], path)
        stable["probe_pixels_sha256"] = pixel_digest(path)[0]
        path.unlink(missing_ok=True)

    def settle(self, d: DeviceSession, i: int, expect: dict | None) -> dict:
        """The screen after an action: the first one the device reports, then the one at rest, and
        a second capture of that. The first is kept as a transition when the screen at rest is
        another screen."""
        first_ev = None
        try:
            first_ev = d.wait_screen(timeout=FIRST_SECONDS)
        except AssertionError:
            first_ev = None
        if first_ev is None:       # the action changed the screen in place, with no screen-load event
            first_ev = d.current_screen(timeout=EXPECT_SECONDS)
        first = self.shot(d, f"f{i:03d}", first_ev)

        want = {k: v for k, v in (expect or {}).items() if k in ("screen", "title")}
        rest_ev = first_ev
        if want and check_expectation(first_ev, want):     # not the screen the step expects yet
            try:
                rest_ev = d.wait_screen(screen=want.get("screen"), title=want.get("title"),
                                        timeout=EXPECT_SECONDS, after_seq=first_ev.get("seq"))
            except AssertionError:
                rest_ev = d.current_screen(timeout=EXPECT_SECONDS)   # it never came: what is shown is the finding
        rest_ev = self.at_rest(d, rest_ev)

        transition = None
        if identity_of(rest_ev) == identity_of(first_ev):
            (self.shots / f"f{i:03d}.png").unlink(missing_ok=True)
        else:
            (self.shots / f"f{i:03d}.png").rename(self.shots / f"t{i:03d}.png")
            first["png"] = f"steps/t{i:03d}.png"
            transition = first
        stable = self.shot(d, f"s{i:03d}", rest_ev)
        self.probe(d, i, stable)
        errors = check_expectation(rest_ev, expect) if expect is not None else []
        return {
            "i": i, "screen": snapshot_template(rest_ev), "snapshot": identity_of(rest_ev),
            "stable": stable, "transition": transition, "host_screens": [],
            "expect_ok": None if expect is None else not errors, "expect_errors": errors,
        }

    def host(self, d: DeviceSession, i: int, step: dict) -> dict:
        """A request of the host that the device answers on a screen (`confirm` in the step, or a
        screen it expects: the rule of tools/gen_robot.py). Every screen it opens is captured
        before the button is tapped, at most HOST_SCREENS_AT_MOST times, as the harness's keyword
        walks it (keywords.py); what the step expects of the screen is held against the first
        screen of the request, and its `response` against the answer. A request that is asked
        and answered with no screen is `host_plain`."""
        if "confirm" not in step and "screen" not in (step.get("expect") or {}):
            return self.host_plain(d, i, step)
        label = step.get("confirm") or "Confirm"
        button = SYMBOL_ALIASES.get(label, label)
        expect = step.get("expect") or {}
        screens: list[dict] = []
        on_board = d.target == "serial"
        state: dict = {"ack": None}

        def popup_after(seq: int):
            return lambda ev: ev.get("event") == "screen" and ev.get("popup") and ev.get("seq", 0) > seq

        def note_ack(ev: dict) -> bool:
            if is_host_ack(ev):
                state["ack"] = ev
                return True
            return False

        def next_screen(after: dict) -> dict | None:
            """The screen the request shows after a tap on `after`, or None when it is over: the
            device answered (its answer stays in the queue for the channel that waits for it),
            or nothing came while the answer was still awaited."""
            takes = (lambda ev: is_host_answer(ev) or popup_after(after["seq"])(ev)) if on_board \
                else popup_after(after["seq"])
            limit = EXPECT_SECONDS if on_board else HOST_SCREEN_GRACE
            ev = queued(d, takes, limit, drops=note_ack)
            if ev is not None and is_host_answer(ev):
                d.gui.events.put(ev)       # the answer is the channel's, not ours
                return None
            return ev

        def confirm() -> None:
            marker = d._marker()
            ev = queued(d, popup_after(marker), EXPECT_SECONDS, drops=note_ack)
            if ev is None:
                raise AssertionError("the device opened no screen for the request")
            state["first"] = ev
            screens.append(self.shot(d, f"h{i:03d}", ev))
            for taps in range(1, HOST_SCREENS_AT_MOST + 1):
                d.click(button)
                if taps == HOST_SCREENS_AT_MOST:
                    return
                ev = next_screen(ev)
                if ev is None:
                    return
                screens.append(self.shot(d, f"h{i:03d}_{taps}", ev))

        began = time.monotonic()
        response = d.usb.query(step["request"], before_response=confirm)
        rest_ev = self.at_rest(d, d.current_screen(timeout=EXPECT_SECONDS))
        stable = self.shot(d, f"s{i:03d}", rest_ev)
        text = response.decode("utf-8", "replace")
        errors = check_expectation(state.get("first"), {k: v for k, v in expect.items() if k != "response"})
        errors += check_expectation(None, {k: v for k, v in expect.items() if k == "response"}, response)
        return {
            "i": i, "screen": snapshot_template(rest_ev), "snapshot": identity_of(rest_ev),
            "stable": stable, "transition": None, "host_screens": screens,
            "host_ack": state.get("ack"),
            "response": text, "response_ms": round(1000 * (time.monotonic() - began)),
            "expect_ok": None if not expect else not errors, "expect_errors": errors,
        }

    def host_plain(self, d: DeviceSession, i: int, step: dict) -> dict:
        began = time.monotonic()
        response = d.host_query(step["request"])
        rest_ev = self.at_rest(d, d.current_screen(timeout=EXPECT_SECONDS))
        stable = self.shot(d, f"s{i:03d}", rest_ev)
        self.probe(d, i, stable)
        text = response.decode("utf-8", "replace")
        expect = step.get("expect")
        errors = check_expectation(rest_ev, expect, response) if expect is not None else []
        return {
            "i": i, "screen": snapshot_template(rest_ev), "snapshot": identity_of(rest_ev),
            "stable": stable, "transition": None, "host_screens": [],
            "response": text, "response_ms": round(1000 * (time.monotonic() - began)),
            "expect_ok": None if expect is None else not errors, "expect_errors": errors,
        }

    def run(self) -> dict:
        d = self.ex.open(self.out / "artifacts")
        began = time.time()
        try:
            ev = self.at_rest(d, d.current_screen(timeout=60))
            stable = self.shot(d, "s000", ev)
            self.probe(d, 0, stable)
            self.steps.append({"i": 0, "action": "boot", "arg": "", "expect": None, "screen": snapshot_template(ev),
                               "snapshot": identity_of(ev), "stable": stable, "transition": None,
                               "host_screens": [], "expect_ok": None, "expect_errors": []})
            for i, st in enumerate([st for st in self.story["steps"] if "action" in st], 1):
                base = {"i": i, "action": st["action"],
                        "arg": str(st.get("label") or st.get("value") or st.get("request") or ""),
                        "expect": st.get("expect"), "transition": None, "host_screens": [],
                        "stable": None, "screen": None, "snapshot": None, "expect_ok": None, "expect_errors": []}
                try:
                    if st["action"] == "host":
                        record = self.host(d, i, st)
                    else:
                        perform(d, st)
                        record = self.settle(d, i, st.get("expect"))
                except (AssertionError, TimeoutError, RuntimeError, OSError, ValueError) as e:
                    base["error"] = f"{type(e).__name__}: {e}"[:600]
                    self.steps.append(base)
                    self.error = f"step {i}: {base['error']}"
                    break
                record.update({k: base[k] for k in ("action", "arg", "expect")})
                self.steps.append(record)
        finally:
            d.close()
        return {"seconds": round(time.time() - began, 2)}


def capture_story(executor, story: dict, story_file: str, out_root: Path, run: str,
                  fixture_sha256: str, network: str, spec_legacy_commit: str | None) -> dict:
    out = out_root / run / story["id"]      # out_root is the executor's own directory
    out.mkdir(parents=True, exist_ok=True)
    cap = Capture(executor, story, out)
    timing = cap.run()
    provenance = executor.provenance()
    manifest = {
        "schema": SCHEMA,
        "executor": executor.name,
        "capture_interface": executor.capture_interface,
        "tree_interface": executor.tree_interface,
        "run": run,
        "network": network,
        "panel": list(PANEL),
        "story": {"id": story["id"], "title": story.get("title", ""), "file": story_file,
                  "tags": story.get("tags", []), "fixture_sha256": fixture_sha256,
                  "steps": sum(1 for st in story["steps"] if "action" in st)},
        "provenance": provenance,
        "oracle_matches_spec": (provenance.get("revision") == spec_legacy_commit
                                if executor.name == "legacy_sim" and spec_legacy_commit else None),
        "specte_rs_tree": git_revision(ROOT),
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "seconds": timing["seconds"],
        "error": cap.error,
        "inputs": executor.inputs(story),
        "steps": cap.steps,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    return manifest


def cache_key(executor_name: str, provenance: dict, fixture_sha256: str, network: str,
              card: bool) -> str:
    """What makes a capture of a story worth taking again: the implementation (its revision and
    its binary), the story, the network, the card, and this schema."""
    impl = provenance.get("implementation")
    revision = provenance.get("revision")
    binary = (provenance.get("binary") or {}).get("sha256")
    return hashlib.sha256(canonical([SCHEMA, executor_name, impl, revision, binary, fixture_sha256,
                                     network, card])).hexdigest()[:16]
