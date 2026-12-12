#!/usr/bin/env python3
"""Replay recorded stories on one target: one line per story, a JSON summary at the end.

On a board that runs the legacy firmware (three things are named, or nothing is sent to
the board; the target is never the board by default):

  SPECTER_BOARD_CONSOLE=rfc2217://192.168.13.221:49877?ign_set_control \\
      .venv/bin/python tools/run_stories.py --target serial --suite recorded \\
      --image /path/to/specter-diy.bin --wipe

On the simulator, the default target (the same steps, for comparison; the simulator
needs its TCP ports):

  tools/netns-exec .venv/bin/python tools/run_stories.py --suite recorded

The simulator runs the application from the bytecode frozen into its binary, the board's
compiler (--legacy-code source compiles the tree at run time instead), and the run's summary
records what it ran: the binary's digest, the commit its frozen application names, and whether
the source tree still builds that.

A story runs from a fresh device through the same steps on every target: the
two PIN entries of the boot, then every recorded step, each one checked against
what the story expects, with the semantics of the Robot keywords. On a board a
load can take 14 s, and a step that changes no screen emits nothing to wait
for. So a step waits long only when the expected screen is not the one shown.

That waiting is for a device that shows a screen while it goes on answering.
`--pacing events` is for a console that is synchronous, one whose !identity says
`"console": "sync"`: a line is answered whole, every screen of it and its
acknowledgement, before the next line is read. By the time a step's command is
acknowledged every screen the device showed for it is in the console's trace, so
the step is judged on what was said for it and nothing is waited for: the same
screens judged the same way as with the default (`quiet`). On the loopback of
rust/board, which says it, a step took 0.49 s instead of 0.97 s (2026-12-12); what
is left is the read of the console itself (python/specter_harness/serial_board.py).
It is for --target serial alone, and a device that does not say it is synchronous
is refused with the exit code 2 before any story runs:

  .venv/bin/python tools/run_stories.py --target serial --suite recorded \
      --console socket://<what loopback_console.py prints> --spec <legacy commit> --wipe \
      --pacing events

On the serial target the board's identity is read first and compared with the
image given as --image (the same definition as tools/bundle_identity.py), or,
for a port of the legacy firmware, with the legacy commit it compiled its spec
from, given as --spec (the board's !identity says it in "spec"): on a
mismatch the board does not run that bundle, nothing runs, the exit code is 2.
That comparison is the first thing that goes over the console, and it only reads.
A run on a board is refused, with the exit code 2 and before the console is
opened, unless --target serial comes with a console, --image and --wipe: --wipe
is what erases the device's data and reboots the board before every story (the
stories start on a fresh device), and it is the only thing here that writes to a
board. Whoever runs it holds the seat, and says so by naming the three.

A step that has no action is a look: it sends nothing and asserts the screen
the device is on. An action without an expectation of its own waits for the
screen of the look that follows it, as one step would; not before a look in
place, which is given the screen the action leaves at once.

A step that is a request of the host goes the way its target carries it: over
USB for the simulators, and over the console line for a port of the legacy
firmware ({"cmd":"host","request":..,"confirm":..}: the device taps the confirm
label on every screen of the request, as the stories do, and sends the screens
on the way). The screens the request went through are what the step's
expectation of the screen is judged against: one of them has to satisfy it. The
answer of the request is what the step's `response` is judged against, and the
answer of a `sign` by its partial signatures (`response_psbt_sigs_like`), as the
Robot keyword judges it. A story that names a confirm label is held to it: a
request that ends on a screen of its own did not get past the label, and the
step fails. --stories FILE runs the stories of a file in the format of a suite
(the tier that tools/specgen builds) instead of --suite. Without a board, the
port's own loopback stands in for it: rust/board/tools/loopback_console.py
prints a console URL for it.

A target that reports no SD card (a board without one, the simulator with
SPECTER_LEGACY_SD=absent) ends a story as skipped before its first step that
needs a card.

A run saves the trace of every story (actions and the screens observed after
them, volatile text masked) under --out/traces. A board and the simulator are
not reachable from one process, the simulator needs a network namespace and the
bench is outside of it, so the two are compared in two runs: the simulator's
run writes its traces, and the board's run names that directory as --against.

Exit code: 0 when every story passed, 1 when one failed or could not be judged,
2 when nothing ran or nothing was judged.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from specter_harness.expectations import check_expectation, snapshot_buttons  # noqa: E402
from specter_harness.spec import SYMBOL_ALIASES, normalize_label  # noqa: E402
from specter_harness.spec_driver import PLACEHOLDER_SIGNED  # noqa: E402

SUITES = {
    "recorded": ROOT / "spec" / "stories" / "recorded.json",
    "edges": ROOT / "spec" / "stories" / "recorded_edges.json",
    "wallet_types": ROOT / "spec" / "stories" / "wallet_types_v1.json",
}
FIRST_WAIT = 3.0
LOAD_WAIT = 45.0
QUIET, EVENTS = "quiet", "events"
SYNC_CONSOLE = "sync"
SETTLE_WAIT = 5.0
MASKS = [
    r"(Firmware version )\S+",
    r"Switch network \([^)]*\)",
    r"\b[0-9a-fA-F]{6,}\b",
    r"[1-9A-HJ-NP-Za-km-z]{20,}",
    r"m/(?:\d+h?/){1,}[\d*h*/]*",
    r"\b\d{2,}\b",
    r"(?:[a-z]{3,8}\s+){5,}[a-z]{3,8}",
]
ONE_WORD = re.compile(r"[a-z]+")


def hush(text: str) -> str:
    for rx in MASKS:
        text = re.sub(rx, "<masked>", text)
    return text


def hush_hint(step: dict) -> dict:
    """A screen that says 'these words' shows a word of the device's mnemonic next to it: every
    one-word lowercase text of such a screen is replaced."""
    texts = [w.get("text") for w in step.get("widgets", []) if isinstance(w.get("text"), str)]
    if not any("these words" in t for t in texts):
        return step
    for w in step.get("widgets", []):
        text = w.get("text")
        if isinstance(text, str) and ONE_WORD.fullmatch(text):
            w["text"] = "<hint>"
    return step


def load_stories(suite: str, ids: list[str], path: Path | None = None) -> list[dict]:
    """The stories of a suite by name, or of the file given instead (the tier the ladder builds)."""
    data = json.loads((path or SUITES[suite]).read_text())
    stories = data["stories"] if isinstance(data, dict) else data
    if ids:
        by_id = {s["id"]: s for s in stories}
        missing = [i for i in ids if i not in by_id]
        if missing:
            sys.exit(f"unknown story ids: {' '.join(missing)}")
        stories = [by_id[i] for i in ids]
    return stories


def observe(d, first: float, quiet: float = 0.8, wait=None) -> list[dict]:
    """The screens shown after an action, in order: the last of them is the screen shown now.
    When the action changed no screen, the one shown is asked for again. `wait` is the wait of
    the channel, or the lookup of a console that is synchronous (`wait_said`)."""
    wait = wait or d.gui.wait_screen
    marker = d._marker_after_action()
    seen = []
    for _ in range(8):
        ev = wait(None, timeout=first if not seen else quiet, after_seq=marker)
        if ev is None:
            break
        seen.append(ev)
        marker = ev.get("seq", marker)
        d.trace.add_screen(ev)
    if not seen:
        seen.append(d.current_screen(timeout=15))
    return seen


def wait_said(d):
    """The wait of a console that is synchronous (`--pacing events`): the next screen after a
    sequence number, looked up in what the console said. Nothing is waited for: by the time the
    command of a step is acknowledged, every screen the device showed for it is in the trace."""

    def wait_screen(predicate=None, timeout=None, after_seq=None) -> dict | None:
        with d.gui.lock:
            return next((ev for ev in d.gui.trace
                         if ev.get("event") == "screen" and (after_seq is None or ev.get("seq", 0) > after_seq)
                         and (predicate is None or predicate(ev))), None)

    return wait_screen


def settled(d, timeout: float) -> None:
    """The end of a request of the host on a console that is not waited on: its acknowledgement.

    The request is answered by its event (BoardUSB.query), one line before the
    acknowledgement. Where the step after it is not waited for, that line stays in the queue
    and would end the next request at once. A request the device refused carries it already
    (`last_ack`)."""
    if isinstance(getattr(d.usb, "last_ack", None), dict):
        return
    deadline = time.monotonic() + timeout
    while True:
        try:
            ev = d.gui.events.get(timeout=max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            break
        if ev.get("event") == "ack" and ev.get("cmd") == "host":
            return
    raise TimeoutError(f"the console did not acknowledge the request of the host within {timeout:.0f} s")


LOOK, HOST, ACTION = "look", "host", "action"


def step_kind(step: dict) -> str:
    """`look`: a step without an action, an assertion of the screen the device is on; `host`: a
    request of the host; `action`: every other step."""
    action = step.get("action")
    if action is None:
        return LOOK
    return HOST if action == "host" else ACTION


def count_steps(stories: list[dict]) -> dict[str, int]:
    """How many steps the stories have of each kind (step_kind), and how many requests of the
    host name a confirm label."""
    counted = dict.fromkeys((LOOK, HOST, ACTION, "confirm"), 0)
    for story in stories:
        for step in story["steps"]:
            kind = step_kind(step)
            counted[kind] += 1
            counted["confirm"] += kind == HOST and "confirm" in step
    return counted


def same_screen(a: dict, b: dict) -> bool:
    """Two snapshots tell of one screen: same class, popup, title, note and buttons (the harness's
    own _same_screen, which no tool imports)."""
    return (all(a.get(k) == b.get(k) for k in ("screen", "popup", "title", "note"))
            and snapshot_buttons(a) == snapshot_buttons(b))


def offers(snap: dict, label: str) -> bool:
    """Whether a screen has a button named `label`, compared as check_expectation compares buttons."""
    want = normalize_label(SYMBOL_ALIASES.get(label, label))
    return want in [normalize_label(t) for t in snapshot_buttons(snap)]


def confirm_missed(screens: list[dict], before: dict | None, label: str) -> str | None:
    """Why the screens shown after a request that names a confirm label say that the device never
    tapped it; None when they do not.

    With a label the device taps it on every screen of the request and shows the screen that
    follows the last. So the request is over only when its last screen is not still up: one
    that offers the label is waiting for the tap, and one that offers the label nowhere is where
    the device stopped for want of it. The screen the device was on before the request is not
    one of the request's: it is back when the request is over, and a request that shows no
    screen of its own had no label to tap.
    """
    request = [s for s in screens if before is None or not same_screen(before, s)]
    if not request:
        return None
    if screens[-1] is request[-1] and offers(screens[-1], label):
        return f"confirm {label!r}: the device still shows a screen that offers it"
    if not any(offers(s, label) for s in request):
        return f"confirm {label!r}: no screen of the request offers it"
    return None


PSBT_LIKE = "response_psbt_sigs_like"


def signatures_differ(resp, expect: dict) -> str | None:
    """Why the answer of a `sign` fails `response_psbt_sigs_like`; None when it does not.

    check_expectation does not read that key. The Robot keyword judges it on the partial
    signatures of the signed PSBT (the reader of specter_harness.keywords), whatever else the two
    PSBTs say, and skips it for the placeholder the spec model answers; so does this. What cannot
    be compared does not pass.
    """
    like = expect.get(PSBT_LIKE)
    if like is None:
        return None
    got = resp.decode("utf-8", "replace") if isinstance(resp, bytes) else (resp or "")
    if got in (like, PLACEHOLDER_SIGNED):
        return None
    try:
        import specter_harness.keywords as K
        mine, ref = K._psbt_signatures(got), K._psbt_signatures(like)
    except Exception as ex:  # the reader's own AssertionError when embit is missing; a PSBT it cannot read
        return f"{PSBT_LIKE}: cannot compare the signatures: {ex}"
    if mine != ref:
        return f"{PSBT_LIKE}: the partial signatures of the answer differ from those of the story"
    return None


def failures(snap: dict, expect: dict, resp) -> list[str]:
    """What a screen and the answer of a request fail of an expectation: check_expectation, and
    what it does not read of the answer."""
    differ = signatures_differ(resp, expect)
    return check_expectation(snap, expect, response=resp) + ([differ] if differ else [])


def screen_part(expect: dict) -> dict:
    """The part of an expectation that is about the screen shown. Not what it expects of the answer
    of a request: that is not known before the request was made, and no screen shows it."""
    return {k: v for k, v in expect.items() if not k.startswith("response")}


def look_ahead(expect: dict, after: dict) -> dict:
    """The expectation an action without one of its own borrows from the look that follows it,
    which waits for a screen of its own: the part of it that is about a screen. Nothing when there
    is none: the action has its own expectation, nothing follows, or the next step is not a look or
    is a look in place."""
    if expect or not after or step_kind(after) != LOOK or after.get("in_place"):
        return {}
    return screen_part(after.get("expect") or {})


def judge_host(screens: list[dict], expect: dict, resp: bytes | str | None, before: dict | None,
               label: str | None) -> tuple[dict, list[str]]:
    """How a request of the host is judged: on the screens its request went through, in order.

    The step passes when one of them fails none of the expectation (failures), and the confirm
    label, when the story names one, is not missed (confirm_missed). When it does not pass, the
    errors are those of the screen that comes closest, and what the confirm label is held to comes
    first. What comes back is the screen the errors are about.
    """
    tried = [(s, failures(s, expect, resp)) for s in screens]
    missed = confirm_missed(screens, before, label) if label is not None else None
    for shown, errs in tried:
        if not errs and missed is None:
            return shown, []
    shown, errs = min(tried, key=lambda tried: len(tried[1]))
    return shown, ([missed] if missed else []) + errs


SD_STEP = re.compile(r"Save to SD|\(plaintext\)")


def run_story(d, story: dict, absent: list[str] | None = None, pacing: str = QUIET) -> dict:
    """One story from a fresh device. A step that needs something the board reports as absent
    (absent: names of !status flags) ends the story as skipped at that step.

    A step without an action is a look: it sends nothing and asserts the screen the device is on.
    A request of the host is judged on the screens its request went through (judge_host). Every
    other step is judged on the screen its action leaves. A step that fails waits up to LOAD_WAIT
    more for a later screen when an action was made for it, or comes just before it (a look after
    an action may wait for the screen that action is still loading).

    With `pacing` events the screens are read from what a synchronous console said for the step
    (wait_said) and none is waited for; the waits of the default are the same looks, in time.
    """
    import crawl_legacy as C

    wait = wait_said(d) if pacing == EVENTS else d.gui.wait_screen
    res: dict = {"ok": None, "steps_total": len(story["steps"]), "seconds": None}
    t0 = time.monotonic()
    try:
        cur = d.current_screen(timeout=60)
        res["ok"] = True
        steps = story["steps"]
        before, after_action = None, False
        for i, step in enumerate(steps):
            kind = step_kind(step)
            expect = step.get("expect") or {}
            if kind != LOOK:
                text = " ".join(str(v) for k, v in step.items() if k not in ("action", "expect"))
                if "sd" in (absent or []) and SD_STEP.search(text):
                    res.update(ok="skip", skipped_at=i, reason="needs an SD card; the target reports none")
                    break
            resp = None
            late = 0
            if kind == LOOK:
                # a failing look waits for a late screen only when an action comes just before it: that
                # action may still be loading the screen; a first look, or one after another look, does not
                before = before if after_action else None
                screens, shown, errs = [cur], cur, failures(cur, expect, None)
            else:
                after = steps[i + 1] if i + 1 < len(steps) else {}
                # the wait for the first screen is long only when the expected screen is not the one shown:
                # an action without an expectation of its own expects the screen of the look that follows it
                pending = bool(check_expectation(cur, screen_part(expect) or look_ahead(expect, after)))
                before = cur
                if kind == HOST:
                    # the request goes the way each target carries it (USB for the simulators, the
                    # console line of the port for a board); its answer is judged as `response`
                    if getattr(d.usb, "label", None) is not None:
                        d.usb.label = step.get("confirm", "Confirm")
                    resp = d.host_query(step["request"])
                    if pacing == EVENTS:
                        settled(d, SETTLE_WAIT)
                else:
                    C.perform(d, [{"do": step["action"], **{k: v for k, v in step.items() if k not in ("action", "expect")}}])
                screens = observe(d, LOAD_WAIT if pending else FIRST_WAIT, wait=wait)
                cur = shown = screens[-1]
                if kind == HOST:
                    shown, errs = judge_host(screens, expect, resp, before, step.get("confirm"))
                else:
                    errs = failures(cur, expect, resp)
            # a screen that did not satisfy may be one on the way to the one that does
            while errs and before is not None and cur.get("seq", 0) > before.get("seq", 0):
                ev = wait(None, timeout=LOAD_WAIT, after_seq=cur["seq"])
                if ev is None:
                    break
                d.trace.add_screen(ev)
                cur = shown = ev
                screens.append(ev)
                late += 1
                if kind == HOST:
                    shown, errs = judge_host(screens, expect, resp, before, step.get("confirm"))
                else:
                    errs = failures(cur, expect, resp)
            after_action = kind != LOOK
            if late:
                res["late_screens"] = res.get("late_screens", 0) + late
            res["steps_passed"] = i + 1
            if errs:
                res.update(ok=False, failed_step=i, action={k: v for k, v in step.items() if k != "expect"},
                           shown=C.short(shown), errors=[hush(e) for e in errs])
                break
        else:
            res["steps_passed"] = len(story["steps"])
    except Exception as ex:
        res.update(ok=None, error=hush(f"{type(ex).__name__}: {str(ex)[:200]}"))
    res["seconds"] = round(time.monotonic() - t0, 1)
    return res


def board_refusals(target: str, wipe: bool, image: Path | None, console: str | None,
                   spec: str = "") -> list[str]:
    """Why a run on the board is refused before its console is opened: nothing."""
    if target != "serial":
        return []
    why = []
    if not console:
        why.append("no console: --console or SPECTER_BOARD_CONSOLE is missing")
    if image is None and not spec:
        why.append("--image or --spec is missing: the board's identity is compared with it before anything else "
                   "(--image: the legacy bundle the board has to run; --spec: the legacy commit a port compiled in)")
    if image is not None:
        import bundle_identity

        try:
            bundle_identity.firmware_identity(image.read_bytes())
        except (OSError, ValueError) as e:
            why.append(f"--image {image} gives no identity to compare with: {e}")
    if not wipe:
        why.append("--wipe is missing: every story starts on a fresh device, which on a board means "
                   "erasing the device's data and rebooting it")
    return why


def new_session(target: str, out: Path, wipe: bool, legacy_code: str | None = None):
    from specter_harness.device import DeviceSession

    # the simulator is reset before every story; a board only when --wipe says so
    return DeviceSession(target=target, fresh=target != "serial" or wipe, artifacts=str(out / "artifacts"),
                         legacy_code=legacy_code)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("ids", nargs="*", help="story ids (default: every story of the suite)")
    ap.add_argument("--target", default="legacy_sim", choices=["serial", "legacy_sim"],
                    help="the simulator by default; a board only when it is named (then --image and --wipe are due)")
    ap.add_argument("--suite", default="recorded", choices=sorted(SUITES))
    ap.add_argument("--stories", type=Path,
                    help="a file of stories in the format of a suite (the tier tools/specgen builds), run instead of --suite")
    ap.add_argument("--console", help="pyserial URL of the board's console (default: SPECTER_BOARD_CONSOLE)")
    ap.add_argument("--image", type=Path, help="the specter-diy.bin the board has to run (due with --target serial, "
                                                  "or --spec for a port of the legacy firmware)")
    ap.add_argument("--spec", default="", help="with --target serial: the legacy commit whose spec the board's "
                                               "port compiled in (the prefix is enough)")
    ap.add_argument("--wipe", action="store_true",
                    help="with --target serial: erase the device's data and reboot the board before every story "
                         "(the only thing here that writes to a board)")
    ap.add_argument("--pacing", choices=(QUIET, EVENTS), default=QUIET,
                    help="how a step waits for its screens: quiet (the default) waits 0.8 s for the screen to settle; "
                         "events judges each step on what the console said for it and waits for nothing, on a console "
                         "whose !identity says it is synchronous (the loopback of rust/board)")
    ap.add_argument("--against", type=Path,
                    help="traces directory of a run on another target; every story's trace is compared with its file there")
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "stories")
    ap.add_argument("--legacy-code", choices=["frozen", "source"],
                    help="what the simulator runs: the bytecode frozen into its binary (default, the board's "
                         "compiler) or the source tree compiled at run time (default: SPECTER_LEGACY_CODE, frozen)")
    args = ap.parse_args()
    refused = board_refusals(args.target, args.wipe, args.image, args.console or os.environ.get("SPECTER_BOARD_CONSOLE"),
                             args.spec)
    if refused:
        print(f"--target serial is refused, nothing was sent to any board, the exit code is 2:", file=sys.stderr)
        for why in refused:
            print(f"  - {why}", file=sys.stderr)
        return 2
    if args.pacing == EVENTS and args.target != "serial":
        print("--pacing events is refused, nothing ran, the exit code is 2: it is for --target serial, on a console "
              "whose !identity says it is synchronous", file=sys.stderr)
        return 2
    if args.console:
        os.environ["SPECTER_BOARD_CONSOLE"] = args.console
    if args.stories is not None and not args.stories.is_file():
        print(f"--stories: no such file: {args.stories}", file=sys.stderr)
        return 2
    stories = load_stories(args.suite, args.ids, args.stories)
    suite_name = str(args.stories) if args.stories is not None else args.suite
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    from specter_harness.device import diff_traces, normalize_trace

    summary: dict = {"target": args.target, "suite": suite_name, "pacing": args.pacing, "stories": {}}
    absent = None
    if args.target == "serial":
        from specter_harness.device import DeviceSession

        d = DeviceSession(target="serial", fresh=False, artifacts=str(out / args.target / "artifacts"))
        try:
            ident = d._backend.read_identity()
            sd = d._backend.status().get("sd")
        finally:
            d.close()
        summary["board"] = {"sd": sd}
        absent = ["sd"] if sd is False else None
        if sd is False:
            print("board: no SD card; a story stops as skipped at its first step that needs one", flush=True)
        summary["identity"] = {k: ident.get(k) for k in ("firmware", "head_end", "tail_end", "device", "git", "spec", "board")}
        if args.pacing == EVENTS and ident.get("console") != SYNC_CONSOLE:
            summary["verdict"] = "the console is not said to be synchronous: nothing ran"
            print(f"console: --pacing events needs a device whose !identity says console {SYNC_CONSOLE!r}; the device "
                  f"says {ident.get('console')!r} (board {ident.get('board')!r}): nothing ran, the exit code is 2",
                  flush=True)
            print(json.dumps(summary, ensure_ascii=False), flush=True)
            return 2
        if args.image is not None:
            import bundle_identity

            want = bundle_identity.firmware_identity(args.image.read_bytes())
            summary["image"] = {"file": str(args.image), **{k: want[k] for k in ("firmware", "head_end", "tail_end")}}
            got = (ident.get("firmware"), ident.get("head_end"), ident.get("tail_end"))
            need = (want["firmware"], want["head_end"], want["tail_end"])
            if got != need:
                summary["verdict"] = "the board does not run the image given: nothing ran"
                if got[0] is None:
                    print(f"identity: the board names no firmware digest in its identity (it says spec "
                          f"{ident.get('spec')!r}): it runs no legacy bundle that --image could name; a port of "
                          f"the legacy firmware is driven with --spec; nothing ran", flush=True)
                else:
                    print(f"identity: board {got[0][:16]} ends at {got[2]}; image {need[0][:16]} ends at {need[2]}: "
                          f"the board does not run this bundle, nothing ran", flush=True)
                print(json.dumps(summary, ensure_ascii=False), flush=True)
                return 2
        elif args.spec:
            got = ident.get("spec")
            if not isinstance(got, str) or not got.startswith(args.spec):
                summary["verdict"] = "the board does not run a port of the spec given: nothing ran"
                print(f"identity: the board says spec {got!r}; --spec says {args.spec}: "
                      f"the board does not run a port of this spec, nothing ran", flush=True)
                print(json.dumps(summary, ensure_ascii=False), flush=True)
                return 2
    dead = None
    for story in stories:
        sid = story["id"]
        d = None
        try:
            d = new_session(args.target, out, args.wipe, args.legacy_code)
            if args.target == "legacy_sim" and "simulator" not in summary:
                summary["simulator"] = d._backend.identity_info
                sim = summary["simulator"]
                tree = sim["tree"]
                frozen = (f", the tree's src/ {tree['frozen']}" if "frozen" in tree else "")
                boot = f"; what boot.py gives the device: {', '.join(sorted(sim['boot']))}" if sim.get("boot") else ""
                card = sim.get("sd", "present")
                no_card = "; no SD card" if card == "absent" else ""
                print(f"simulator: {sim['code']} application of commit {sim['application']['commit'][:7]}, "
                      f"tree {tree['head']} (src/ {tree['src']}{frozen}); binary {sim['binary']['sha256'][:8]} of "
                      f"{sim['binary']['bytes']} bytes, built {sim['binary']['built']}{boot}{no_card}", flush=True)
                if card == "absent":
                    absent = ["sd"]
                    print("simulator: no SD card; a story stops as skipped at its first step that needs one", flush=True)
            r = run_story(d, story, absent, args.pacing)
            path = out / "traces" / f"{sid}.{args.target}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"target": args.target, "id": sid,
                                        "steps": normalize_trace(d.trace.steps, MASKS)}, ensure_ascii=False) + "\n")
            path.with_suffix(".layout.json").write_text(json.dumps(
                {"target": args.target, "id": sid,
                 "steps": [hush_hint(s) for s in normalize_trace(d.trace.steps, MASKS, True)]}, ensure_ascii=False) + "\n")
        finally:
            if d is not None:
                d.close()
        summary["stories"][sid] = r
        verdict = {True: "PASS", False: "FAIL", "skip": "SKIP"}.get(r["ok"], "NONE")
        line = f"{sid:<9} {verdict} {r.get('steps_passed', 0)}/{r['steps_total']} steps {r['seconds']:6.1f} s"
        if r["ok"] is False:
            line += f"  step {r['failed_step']} {r['action']}: {r['errors'][0][:150]}"
        elif r["ok"] is None:
            line += f"  {r['error'][:150]}"
        elif r["ok"] == "skip":
            line += f"  step {r['skipped_at']} {r['reason']}"
        other = ([p for p in args.against.glob(f"{sid}.*.json")
                  if not p.name.endswith(f".{args.target}.json") and not p.name.endswith(".layout.json")]
                 if args.against else [])
        if other and r["ok"] != "skip":
            base = json.loads(other[0].read_text())
            diffs = diff_traces(json.loads(path.read_text())["steps"], base["steps"])
            summary["stories"][sid]["trace_diffs"] = diffs
            line += (f"  | trace vs {base['target']}: {len(diffs)} differences" if diffs
                     else f"  | trace = {base['target']}")
        print(line, flush=True)
        if r["ok"] is None and "did not" in (r.get("error") or ""):
            dead = r["error"]
            break
    for story in stories[len(summary["stories"]):]:
        summary["stories"][story["id"]] = {"ok": None, "error": "not run: " + (dead or "the run stopped")}
        print(f"{story['id']:<9} NONE not run: {hush(dead or 'the run stopped')[:90]}", flush=True)
    verdicts = [v["ok"] for v in summary["stories"].values()]
    summary["passed"] = verdicts.count(True)
    summary["failed"] = verdicts.count(False)
    summary["skipped"] = verdicts.count("skip")
    summary["not_judged"] = verdicts.count(None)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    judged = summary["passed"] + summary["failed"] + summary["not_judged"]
    if judged == 0:
        return 2
    return 0 if summary["failed"] == 0 and summary["not_judged"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
