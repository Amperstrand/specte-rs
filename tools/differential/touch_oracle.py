"""The legacy side of `touch_seq` on the host (SPECTER-DIFF-FUZZ, specte-rs#442 c8249448863;
amperstrand-ops#761).

`LegacyTouch` is the side the port's `TouchDriver` (tools/differential/touch.py) answers the same
cases: it starts the trace simulator through python/specter_harness/legacy_sim.py's launcher
(imported, never edited) with tools/differential/touch_boot.py as the entry script in place of
trace_sim.py, connects to the GUI channel, and answers a case by translating every event into
`touch`/`observe` commands and mapping the semantic selectors of the case ({"t":"down","key":"5",
"at":"center"}, the corners tl/tr/bl/br/in-*/out-*) to the legacy's own coordinates, asked of the
simulator's `geometry`. The answer has the shape of the port's: `{"v":1, "events", "geometry",
"trace", "clock", "released_at"}`, or `{"unreachable": "oracle-gap: ...", "at_step": N, "trace":
[...]}`. A missing binary, a missing root or a start that fails answers `unreachable` and nothing
starts: NOT_RUN, never parity.

What is compared is `normalise`; what is left out is NAMED in the row's `world` list, never
dropped in silence (`compare`). The world differences the design note names are here: the mask
glyph (the port draws the theme's `\\u25cf`, LVGL 6.0.2 draws `*`: the fingerprint of a masked
area is not compared), the anti-phishing words (the stand-in keystore has a secret, the port
boots with none), where a stand-in releases (after a Done/Back/Next the port's model moves on
and the legacy has no caller for the value: the steps after it are not asked), the port's
acknowledgements of its own taps (the legacy's callbacks say nothing on the wire), what each side
calls a button or a key and which keys the port models, and the pointer's `tap`.

Clock events: the simulator has no injectable clock - a clock event is observed and moves
nothing, and the answer says so under `clock`.
"""

import json
import logging
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import corpus  # noqa: E402  (divergence_of)
import orchestrator as orch  # noqa: E402  (Side, ROOT)
import touch  # noqa: E402  (MODES)

TOUCH_BOOT = orch.ROOT / "tools" / "differential" / "touch_boot.py"
SPEC = orch.ROOT / "rust" / "model" / "spec.json"
SEAM = "trace_sim TraceGUI + LVGL PRESSED/RELEASED at a finger's point"
CLOCK_NOTE = "not injectable in the legacy simulator: a clock event is observed and moves nothing"
POPUP_SECONDS = 5.0
MASK_NOTE = ("mask glyph: the port draws one theme glyph per character (spec theme text_areas pin mask), "
             "LVGL 6.0.2 draws '*': the fingerprint of a masked area is not compared, its masking and length are")
WORDS_NOTE = ("anti-phishing words: the legacy stand-in keystore has a secret and the PIN screen shows them "
              "(input.py:223-225, 296-301); the port's touch_seq boots with no keystore secret, so it shows none")
ACK_NOTE = ("said: the port's console acknowledges its own taps (digits/key/click acks); the legacy's "
            "callbacks say nothing on the wire - the screen events alone are compared")
TAP_NOTE = ("pointer.tap: on the port it means no move since the press (pointer.rs:24-26); on the legacy "
            "it means the lift reached a control - not compared")
QUERY_NOTE = ("screen_queried: the port re-tells its screen through the console only while no finger is "
              "down; the legacy builds its observation from the live objects at every step - not compared")
PORT_SAYS_NOTE = ("said: after a tap the port's console answers with the screen it changed (rust/board/device/src/"
                  "session.rs:54-55 - answered with the same lines whether the harness or a finger acted); the "
                  "legacy's wire never does: its GUI channel writes a class name at load and popup only "
                  "(src/gui/tcp_gui.py:36-52) and the trace stand-in emits at load, popup, close and the `screen` "
                  "command only (tools/legacy_sim/trace_sim.py:668-699) - a re-tell of the screen the step "
                  "already holds is not compared; a popup's event is")
RELEASE_NOTE = "the stand-in released here: the port's model moves on to another screen, the legacy has no caller for the value"
MODAL_NOTE = "the exit modal of the recovery screen opened: the snapshot cannot see it, the oracle cannot tap it"
log = logging.getLogger(__name__)


def fingerprint(text: str) -> str:
    """FNV-1a 64 over the UTF-8 bytes of `text`, 16 hex digits - touch_seq.rs:169-176, and the
    same arithmetic touch_boot.py does inside the simulator."""
    h = 0xcbf29ce484222325
    for byte in text.encode("utf-8"):
        h = ((h ^ byte) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return "{:016x}".format(h)


def area_entry(text: str, masked: bool) -> dict:
    """What is said of a text area: masking, length in characters, a fingerprint of what it SHOWS.
    The text itself is never returned - for a masked area not even hashed (the entry is the PIN)."""
    return {"masked": bool(masked), "len": len(text), "print": fingerprint("*" * len(text) if masked else text)}


def spec_phrase() -> str:
    """The spec's test mnemonic (rust/model/spec.json test_mnemonic.phrase): what the port's
    `vector` wallet is, so the legacy's keystore holds the same key."""
    try:
        return json.loads(SPEC.read_text(encoding="utf-8"))["test_mnemonic"]["phrase"]
    except (OSError, KeyError, ValueError):
        return ""


def template_of(mode: str):
    try:
        return json.loads(SPEC.read_text(encoding="utf-8"))["states"][mode]["screen"]
    except (OSError, KeyError, ValueError):
        return None


def legacy_root() -> Path:
    return Path(os.getenv("SPECTER_LEGACY_ROOT") or orch.default_legacy_root())


# ------------------------------------------------------------------ the selector -> the point
def point_in(rect, at: str):
    """A point in a control, by `at`: the center, a corner, a corner one pixel in or out of it -
    touch_seq.rs:122-141, so the port's corner is the legacy's corner (`tr` is (w, 0): one pixel
    outside the half-open box, on both sides)."""
    x, y, w, h = rect[0], rect[1], rect[2], rect[3]
    dx, dy = {
        "tl": (0, 0), "tr": (w, 0), "bl": (0, h), "br": (w, h),
        "in-tl": (1, 1), "in-tr": (w - 1, 1), "in-bl": (1, h - 1), "in-br": (w - 1, h - 1),
        "out-tl": (-1, -1), "out-tr": (w + 1, -1), "out-bl": (-1, h + 1), "out-br": (w + 1, h + 1),
    }.get(at, (w // 2, h // 2))
    return int(x + dx), int(y + dy)


def resolve_point(event: dict, geometry: dict):
    """The point an event names on the LEGACY's screen: a raw point as given; the place of a key
    or a button from the legacy's own geometry - the generator names what the PORT's geometry
    holds, and the port models the input keyboard's Back and Done as buttons where the legacy has
    them as keys (spec states input.*: buttons [<BACK>, <DONE>]), so a name is looked up among
    the keys and among the buttons both. (None, why) when the screen holds no such name: no
    reading is made, as on the port (an observation, not an error). `why` is spelled as the port
    spells it (`key "h"`, touch_seq.rs:157/163: the name in Rust's {:?})."""
    if "key" not in event and "button" not in event:
        if "x" in event and "y" in event:
            return int(event["x"]), int(event["y"])
        return None, "names no point"
    name = event.get("key", event.get("button"))
    at = event.get("at") or "center"
    index = int(event.get("index") or 0)
    kind = "key" if "key" in event else "button"
    why = "%s %s" % (kind, json.dumps(name))
    for where in ("keys", "buttons"):
        found = [r for r in (geometry or {}).get(where) or [] if len(r) > 4 and r[4] == name]
        if not found:
            # the port's plainly named control is the legacy's glyphed one ("Done" is
            # "\uf00c Done", "Next" is "Next \uf054"): one control, two spellings
            found = [r for r in (geometry or {}).get(where) or [] if len(r) > 4 and plain(r[4]) == name]
        if found:
            return point_in(found[index], at) if index < len(found) else (None, why)
    return None, why


# ------------------------------------------------------------------ what a step may carry
_STEP_KEYS = ("step", "event", "pointer", "screen_queried", "screen", "widgets", "said", "hit", "on",
              "released", "modal", "host", "console", "unreachable", "snapshot_error", "keys_error")
_SCREEN_KEYS = ("event", "screen", "popup", "labels", "buttons", "anti_phishing_words", "seq", "title",
                "note", "network", "template", "message")
_WIDGETS_KEYS = ("template", "buttons", "keys", "areas")


def _keep(value, keys):
    return {k: value[k] for k in keys if k in value} if isinstance(value, dict) else value


def scrub(step: dict) -> dict:
    """Only the keys a step is shaped with survive (touch_boot.py's `_step`): anything else a
    simulator may have put there - a raw snapshot's `widgets`, a `text` - is dropped before a row
    holds it. The fingerprint and the length are all an area ever carries."""
    if not isinstance(step, dict):
        return step
    out = _keep(step, _STEP_KEYS)
    if isinstance(out.get("screen"), dict):
        out["screen"] = _keep(out["screen"], _SCREEN_KEYS)
        out["screen"]["buttons"] = [_keep(b, ("text", "key", "value")) for b in out["screen"].get("buttons") or []]
    if isinstance(out.get("widgets"), dict):
        w = _keep(out["widgets"], _WIDGETS_KEYS)
        w["buttons"] = [_keep(b, ("text", "enabled", "key")) for b in w.get("buttons") or []]
        w["areas"] = [_keep(a, ("masked", "len", "print")) for a in w.get("areas") or []]
        out["widgets"] = w
    if isinstance(out.get("said"), list):
        out["said"] = [_keep(s, _SCREEN_KEYS) if isinstance(s, dict) else s for s in out["said"]]
    return out


def screen_of_snapshot(snap: dict, words=None) -> dict:
    """The screen fields of a trace_sim snapshot as the oracle says them: its `widgets` are left
    out whole (a password area's real text is among them, trace_sim.py:303-309), and so are the
    title and note labels (the port's screen event does not list them) and the anti-phishing
    words of a PIN screen, said apart. The same rule as touch_boot.py's `_screen_of`."""
    drop = {snap.get("title"), snap.get("note"), words}
    return {"event": "screen", "screen": snap.get("screen"), "popup": bool(snap.get("popup")),
            "labels": [label for label in snap.get("labels") or [] if label is not None and label != "" and label not in drop],
            "buttons": [{"text": b.get("text"), "key": bool(b.get("key"))} for b in snap.get("buttons") or []],
            "anti_phishing_words": words}


# ------------------------------------------------------------------ the comparison
_GLYPHS = re.compile(r"^[\uf000-\uf0ff ]+|[\uf000-\uf0ff ]+$")


def plain(name):
    """A control's name without its icon glyph: the port's `widgets.buttons` and its `geometry`
    say "Back", "Done" and "Next" where its own screen event and the legacy's map say
    "\\uf053 Back", "\\uf00c Done" and "Next \\uf054" (measured 2026-12-31, HP jobs toracle-2
    and toracle-7: 16 cases went unresolved on the legacy for the want of it)."""
    return _GLYPHS.sub("", name) if isinstance(name, str) else name


def _event_of(step):
    """The event as taken, without the coordinates a name resolved to, and with a name that did
    not resolve as the fact (`unresolved: true`), not the words: the port says `key "h"`
    (touch_seq.rs reading_of), the legacy says `key 'h'`."""
    event = {k: v for k, v in (step.get("event") or {}).items() if k not in ("x", "y")}
    if "unresolved" in event:
        event["unresolved"] = True
    return event


def _areas_of(step, side, notes, step_no):
    out = []
    for area in (step.get("widgets") or {}).get("areas") or []:
        if not isinstance(area, dict):
            continue
        entry = {"masked": area.get("masked"), "len": area.get("len")}
        if area.get("masked"):
            if not any(n.get("what") == MASK_NOTE for n in notes):
                notes.append({"what": MASK_NOTE, "side": side})
        else:
            entry["print"] = area.get("print")
        out.append(entry)
    return out


def _common(port_names, legacy_names, what, notes, step_no, with_state=None):
    """The names both sides hold (compared) and, for the rest, a note saying which side alone
    names them - a modelling difference, said and not counted a finding."""
    port_names, legacy_names = list(port_names or []), list(legacy_names or [])
    only_port = sorted(set(port_names) - set(legacy_names), key=str)
    only_legacy = sorted(set(legacy_names) - set(port_names), key=str)
    if only_port or only_legacy:
        note = {"what": what, "port": only_port, "legacy": only_legacy}
        if with_state:
            note["state"] = with_state
        notes.append(note)
    return sorted(set(port_names) & set(legacy_names), key=str)


def normalise(port_step: dict, legacy_step: dict):
    """What is compared of one step on each side, and what was left out, as notes. Compared: the
    event as taken (without the coordinates each side resolved a name to), the screen's class and
    popup, the names of the buttons both sides hold, the enabled state of the controls both name
    (a button on one side may be a key on the other: said, per side the ones it holds as keys),
    the keys both name (a key the other side holds as a button is the kind note's, not "one side
    alone"), each area's masking and length and - unmasked only - its fingerprint, and the screen
    events said. Not compared and named: everything one side alone models, and the fields the
    note lists (said once per run)."""
    notes = []
    p, l = port_step or {}, legacy_step or {}
    step_no = l.get("step", p.get("step"))
    ps, ls = p.get("screen") or {}, l.get("screen") or {}
    # the screen event
    p_names = [b.get("text") for b in ps.get("buttons") or [] if isinstance(b, dict)]
    l_names = [b.get("text") for b in ls.get("buttons") or [] if isinstance(b, dict)]
    common = _common(p_names, l_names, "screen.buttons named by one side alone", notes, step_no)
    p_key = {b.get("text"): bool(b.get("key")) for b in ps.get("buttons") or [] if isinstance(b, dict)}
    l_key = {b.get("text"): bool(b.get("key")) for b in ls.get("buttons") or [] if isinstance(b, dict)}
    kinds = sorted(n for n in common if p_key.get(n) != l_key.get(n))
    if kinds:
        # per side, the controls IT holds as a key while the other holds them as a button
        notes.append({"what": "a button on one side is a key on the other", "port": [n for n in kinds if p_key.get(n)],
                      "legacy": [n for n in kinds if l_key.get(n)]})
    _common(ps.get("labels"), ls.get("labels"), "labels shown by one side alone", notes, step_no)
    if ls.get("anti_phishing_words") is not None and not any(n.get("what") == WORDS_NOTE for n in notes):
        notes.append({"what": WORDS_NOTE, "legacy": ls.get("anti_phishing_words")})
    # the widgets
    pw, lw = p.get("widgets") or {}, l.get("widgets") or {}
    pb = {b.get("text"): b.get("enabled") for b in pw.get("buttons") or [] if isinstance(b, dict)}
    lb = {b.get("text"): b.get("enabled") for b in lw.get("buttons") or [] if isinstance(b, dict)}
    pk = {k for k in pw.get("keys") or [] if k}
    lk = {k for k in lw.get("keys") or [] if k}
    # a key one side lists and the other holds as a BUTTON is not named by one side alone: the
    # kind note above says it (the input keyboard's Back and Done: keys of the legacy, buttons of the port)
    _common(pk - set(lb), lk - set(pb), "keys named by one side alone", notes, step_no)
    # the legacy's glyphed key is the port's plainly named button (touch_seq.rs widgets_of says
    # "Done", its own screen event and the legacy's map say "\uf00c Done" - measured 2026-12-31,
    # HP job toracle-2): one control, compared under the plain name, so that a difference in
    # `enabled` is a finding; the glyphed spelling is not said to be the legacy's alone then
    lb_named = {n: e for n, e in lb.items() if n in pb or plain(n) not in pb}
    for name, enabled in lb.items():
        if name not in pb and plain(name) in pb:
            lb_named[plain(name)] = enabled
    both = _common(pb, lb_named, "controls named by one side alone (buttons)", notes, step_no,
                   with_state={"port": {n: pb[n] for n in pb if n not in lb_named}, "legacy": {n: lb_named[n] for n in lb_named if n not in pb}})
    if any(not isinstance(n, str) for n in both):
        # a registered button whose caption trace_sim could not find is named None: not a name
        # to compare by (said, and the sort of the compared dicts would not take it)
        notes.append({"what": "a control without a name (a button whose caption was not found)", "layout": False})
        both = [n for n in both if isinstance(n, str)]
    # what was said: the screen events; the port's acks of its own taps are named, not compared.
    # A re-tell of the screen the step already holds is the port's console answering the tap
    # with the screen it changed - the legacy's wire never does (cited in PORT_SAYS_NOTE) - so
    # it is named and not compared; a popup's event is compared (measured 2026-12-31, toracle-8:
    # 55 of 69 divergences were this, and the walk stopped at the first tap of every case)
    def said_screen(s):
        return [s.get("screen"), bool(s.get("popup"))] if isinstance(s, dict) else s

    def re_told(s, own):
        # a screen event that tells the screen the step already holds (a re-tell, not a popup)
        return isinstance(s, dict) and s.get("event") == "screen" and not s.get("popup") and bool(own) and s.get("screen") == own.get("screen")

    p_said = [said_screen(s) for s in p.get("said") or [] if isinstance(s, dict) and s.get("event") == "screen" and not re_told(s, ps)]
    if any(re_told(s, ps) for s in p.get("said") or []) and not any(n.get("what") == PORT_SAYS_NOTE for n in notes):
        notes.append({"what": PORT_SAYS_NOTE})
    l_said = [said_screen(s) for s in l.get("said") or [] if isinstance(s, dict) and s.get("event") == "screen" and not re_told(s, ls)]
    acks = [s for s in p.get("said") or [] if isinstance(s, dict) and s.get("event") != "screen"]
    if acks and not any(n.get("what") == ACK_NOTE for n in notes):
        notes.append({"what": ACK_NOTE, "legacy": "nothing: the callbacks of the legacy say nothing on the wire"})
    # said once: the fields never compared
    if p.get("pointer") is not None and not any(n.get("what") == TAP_NOTE for n in notes):
        notes.append({"what": TAP_NOTE})
    if "screen_queried" in p and not any(n.get("what") == QUERY_NOTE for n in notes):
        notes.append({"what": QUERY_NOTE})
    np_ = {"event": _event_of(p), "screen": {"screen": ps.get("screen"), "popup": bool(ps.get("popup")), "buttons": common},
           "widgets": {"buttons": {n: pb.get(n) for n in both}, "keys": sorted(pk & lk, key=str), "areas": _areas_of(p, "port", notes, step_no)},
           "said": p_said}
    nl_ = {"event": _event_of(l), "screen": {"screen": ls.get("screen"), "popup": bool(ls.get("popup")), "buttons": common},
           "widgets": {"buttons": {n: lb_named.get(n) for n in both}, "keys": sorted(pk & lk, key=str), "areas": _areas_of(l, "legacy", notes, step_no)},
           "said": l_said}
    if not ps and ls.get("screen"):
        # the port's `screen` is the console's last answer to its own query, and it asks only
        # while no finger is down (touch_seq.rs:229-237): a finger held over a reset left it
        # null. The class of the screen the port holds is its widgets' template's, not nothing:
        # said, and the class is not compared at this step (measured, HP job toracle-7)
        notes.append({"what": "the port's screen is the console's last answer, and it asked none since the reset: the screen's class is not compared here",
                      "port": None, "legacy": ls.get("screen")})
        np_["screen"].pop("screen", None)
        nl_["screen"].pop("screen", None)
    # the layout: a named press that lands on another control of the legacy, or a raw point that
    # taps on one side alone - the two sides did not press the same thing, said and not a finding
    event = p.get("event") or {}
    on = l.get("on") or {}
    wanted = plain(event.get("key") or event.get("button"))  # the port's plain name is the legacy's glyphed one
    if event.get("t") in ("down", "move") and on and wanted:
        if on.get("kind") in ("key", "button") and plain(on.get("name")) != wanted:
            notes.append({"what": "layout: the point of the port's control lies on another control of the legacy",
                          "port": event.get("key") or event.get("button"), "legacy": on.get("name"), "layout": True})
        elif on.get("kind") not in ("key", "button"):
            notes.append({"what": "layout: the point of the port's control lies on no control of the legacy",
                          "port": event.get("key") or event.get("button"), "legacy": on, "layout": True})
    # a name one side holds and the other does not: one made a reading, the other marked the
    # event unresolved (touch_seq.rs:146-166) - the two sides did not press the same thing
    levent = l.get("event") or {}
    if ("unresolved" in event) != ("unresolved" in levent):
        notes.append({"what": "layout: a control one side holds by that name and the other does not",
                      "port": event.get("key") or event.get("button"), "legacy": levent.get("key") or levent.get("button"), "layout": True})
    return np_, nl_, notes


def compare(port: dict, legacy: dict):
    """(verdict, divergence, world, compared) of a case's two answers.

    `parity` only when every step the legacy was asked answered the same normalised observation as
    the port's; `value-mismatch` with the first place they differ (`trace.<step>.<path>`, for
    corpus.divergence_of) - unless a layout note came before it, for then the two sides did not
    press the same control and the difference is not a finding (oracle-gap, said); `oracle-gap`
    when the legacy answered unreachable, stopped early (a stand-in releases where the port moves
    on) or was blocked (a modal the oracle cannot tap). Never parity on a gap."""
    world = []
    if not isinstance(legacy, dict):
        return "oracle-gap", None, [{"what": "the legacy answered %r" % (legacy,)}], 0
    if "crashed" in legacy:
        return "legacy-crashed", {"path": "$.legacy", "port": None, "legacy": str(legacy.get("crashed"))[-400:]}, world, 0
    if not isinstance(legacy.get("trace"), list):
        why = legacy.get("unreachable") if isinstance(legacy.get("unreachable"), str) else "the legacy left no trace"
        return "oracle-gap", None, [{"what": "not asked of the legacy", "why": why}], 0
    if not isinstance(port, dict) or not isinstance(port.get("trace"), list):
        return "driver-gap", None, world, 0
    ptrace, ltrace = port["trace"], legacy["trace"]
    compared = skipped = 0
    divergence = None
    layout_at = None
    named_press = None  # whether the press before a lift named a control (a raw point otherwise)
    seen = set()

    def note(step_no, what):
        """A world difference, said once a run however many steps it holds: the first step is kept.
        The key of the set is the JSON in the order it was built - a control's name may be None
        (a caption not found), and sorted keys would not take it."""
        key = json.dumps(what, default=str)
        if key in seen:
            return
        seen.add(key)
        world.append({"step": step_no, **what})

    for p, l in zip(ptrace, ltrace):
        if l.get("unreachable"):
            skipped += 1
            note(l.get("step"), {"what": "not asked of the legacy", "why": l.get("unreachable")})
            continue
        if l.get("released") or l.get("modal"):
            skipped += 1
            note(l.get("step"), {"what": RELEASE_NOTE if l.get("released") else MODAL_NOTE, "legacy": _event_of(l)})
            continue
        for name, what in (("host", "a host request on the legacy stand-in"), ("console", "a console line on the legacy")):
            if l.get(name):
                note(l.get("step"), {"what": what, "legacy": l.get(name)})
        if l.get("snapshot_error") or l.get("keys_error"):
            note(l.get("step"), {"what": "the legacy's snapshot could not be read in full",
                                 "legacy": {"snapshot": l.get("snapshot_error"), "keys": l.get("keys_error")}})
        np_, nl_, notes = normalise(p, l)
        for what in notes:
            note(l.get("step"), what)
            if what.get("layout") and layout_at is None:
                layout_at = l.get("step")
        pevent = p.get("event") or {}
        if pevent.get("t") == "down":
            named_press = bool(pevent.get("key") or pevent.get("button"))
        # a raw point taps on one side alone: read at the lift, for the press before it
        pp, lp = p.get("pointer") or {}, l.get("pointer") or {}
        if pp.get("phase") == "up" and named_press is False and bool(pp.get("tap")) != bool(lp.get("tap")):
            if layout_at is None:
                layout_at = l.get("step")
            note(l.get("step"), {"what": "layout: a raw point taps on one side alone", "port": bool(pp.get("tap")),
                                 "legacy": bool(lp.get("tap")), "legacy_on": l.get("on"), "layout": True})
        found = corpus.divergence_of(np_, nl_)
        if found:
            divergence = {"step": l.get("step"), "path": "trace.%s%s" % (l.get("step"), found["path"][1:]),
                          "port": found["port"], "legacy": found["legacy"]}
            break
        compared += 1
    if len(ptrace) != len(ltrace):
        skipped += abs(len(ptrace) - len(ltrace))
        world.append({"step": max(len(ltrace) - 1, 0), "what": "one trace is longer: the legacy stopped early or the case ended",
                      # what the legacy said of it, when it said something (a release, a gap and why)
                      "why": legacy.get("unreachable") if isinstance(legacy.get("unreachable"), str) else None,
                      "port": len(ptrace), "legacy": len(ltrace)})
    if divergence is not None:
        if layout_at is not None and layout_at <= divergence["step"]:
            world.append({"step": divergence["step"], "what": "a difference after a layout note: the two sides did not press the same control, not a finding"})
            return "oracle-gap", divergence, world, compared
        return "value-mismatch", divergence, world, compared
    if skipped or len(ptrace) != len(ltrace):
        return "oracle-gap", None, world, compared
    return "parity", None, world, compared


# ------------------------------------------------------------------ the ledger
LEDGER = orch.ROOT / "tools" / "differential" / "known_divergences.json"


def load_ledger(path: Path = None) -> list:
    """The lane's ledger (`known_divergences.json`), as orchestrator.load_ledger reads it."""
    path = Path(path) if path else LEDGER
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def claimed(entry: dict, mode: str, divergence: dict, verdict: str) -> bool:
    """Whether an entry of the ledger is this divergence of the touch tier - the orchestrator's
    `claimed`, with the place for the tag: the entry names the kind (`touch_seq` or `*`), the
    verdict (`when.verdict`), the modes (`when.modes`), the place (`when.path`, a prefix of the
    divergence's `trace.<step>.<path>`) and, if it says them, the two values (`when.port`,
    `when.legacy`). An entry claims a divergence only by what it cites (`reference`): a world
    difference is `known` with its legacy `file:line`, never by the port's word alone."""
    if "touch_seq" not in entry.get("kinds", []) and "*" not in entry.get("kinds", []):
        return False
    when = entry.get("when") or {}
    if "verdict" in when and verdict not in when["verdict"]:
        return False
    if "modes" in when and mode not in when["modes"]:
        return False
    found = divergence or {}
    if "path" in when and not str(found.get("path", "")).startswith(when["path"]):
        return False
    if "path_re" in when and not re.search(when["path_re"], str(found.get("path", ""))):
        return False
    # a side's value absent at the place (`corpus._ABSENT`), or present: for the class "the port
    # says a screen event where the legacy says nothing on the wire"
    for side in ("port", "legacy"):
        if when.get(side + "_absent") is not None and (isinstance(found.get(side), dict) and found[side].get("absent") is True) != bool(when[side + "_absent"]):
            return False
    for side in ("port", "legacy"):
        if side in when and found.get(side) != when[side]:
            return False
    return bool(entry.get("reference"))


def known_of(mode: str, divergence: dict, verdict: str, ledger: list = None):
    """The first entry of the ledger that claims the divergence, or None."""
    for entry in (load_ledger() if ledger is None else ledger):
        if claimed(entry, mode, divergence, verdict):
            return entry
    return None


# ------------------------------------------------------------------ the side
def _tail_of(gui, lines: int = 3, width: int = 160) -> str:
    """The last raw lines the GUI channel delivered, each cut to `width` - what the simulator
    said, for a gap's message; nothing when the channel carries no log."""
    raw = getattr(gui, "raw_log", None) or []
    return " | ".join(str(line)[:width] for line in list(raw)[-lines:]) or "nothing"


class LegacyTouch(orch.Side):
    """The legacy's touch oracle: one case in, one answer out, through the trace simulator."""

    def __init__(self, root: Path = None, phrase: str = None, log_path: Path = None, gui_port: int = 8787):
        root = Path(root) if root else legacy_root()
        self.root = root
        self.binary = root / "bin" / "micropython_unix"
        self.phrase = phrase if phrase is not None else spec_phrase()
        self.log_path = Path(log_path) if log_path else None
        self._own_log_dir = None  # the simulator's log when none was given: this oracle's own temp dir
        self.tail = None  # the last lines the simulator printed, kept past its stop
        self.gui_port = gui_port
        self.gap = None
        self.hello = None
        self.identity = None
        self.sim = None
        self._saved = None
        if not self.binary.is_file():
            self.gap = "oracle-gap: no legacy simulator at %s (SPECTER_LEGACY_ROOT must name the tree at the pin with bin/micropython_unix built)" % self.binary
        elif not TOUCH_BOOT.is_file():
            self.gap = "oracle-gap: no entry script at %s" % TOUCH_BOOT
        super().__init__("the legacy's touch", [])
        self.process = None  # never a pipe: the simulator speaks TCP (legacy_sim.py)

    # -- the lifecycle
    def start(self):
        if self.gap:
            return
        sys.path.insert(0, str(orch.ROOT / "python"))
        import specter_harness.legacy_sim as legacy_sim
        self._saved = (legacy_sim.TRACE_SIM, os.environ.get("SPECTER_TOUCH_PHRASE"))
        legacy_sim.TRACE_SIM = TOUCH_BOOT  # a module attribute LegacySim.start reads at call time (:56, :404-441)
        os.environ["SPECTER_TOUCH_PHRASE"] = self.phrase
        if self.log_path is None:
            # the simulator's output is kept even when nobody asked for the file: a gap says
            # what the simulator printed (a traceback, a failed write), never only a silence
            self._own_log_dir = tempfile.mkdtemp(prefix="specter-touch-oracle-")
            self.log_path = Path(self._own_log_dir) / "sim.log"
        self.sim = legacy_sim.LegacySim(legacy_root=self.root, log_path=self.log_path, gui_port=self.gui_port)
        try:
            self.sim.start()
            self.identity = self.sim.identity_info
            self.hello = self._cmd("hello")
            if not (isinstance(self.hello, dict) and self.hello.get("touch_seq")):
                raise RuntimeError("the simulator did not answer `hello` with touch_seq: %s" % json.dumps(self.hello)[:300])
        except Exception as error:
            self.stop()
            self.gap = ("oracle-gap: the legacy touch oracle did not start: %s: %s; the simulator says: %s"
                        % (type(error).__name__, error, self.tail))

    def stop(self):
        if self.sim is not None:
            try:
                self.sim.stop()
            except Exception as error:  # a stop is a stop
                log.warning("the legacy simulator did not stop cleanly: %s", error)
            self.sim = None
        self.tail = self.sim_tail()  # after the stop: what it printed as it went is said too
        if self._own_log_dir is not None:
            shutil.rmtree(self._own_log_dir, ignore_errors=True)
            self._own_log_dir = None
        if self._saved is not None:
            try:
                import specter_harness.legacy_sim as legacy_sim
                legacy_sim.TRACE_SIM, phrase = self._saved
                if phrase is None:
                    os.environ.pop("SPECTER_TOUCH_PHRASE", None)
                else:
                    os.environ["SPECTER_TOUCH_PHRASE"] = phrase
            except Exception:
                pass
            self._saved = None
        self.process = None

    # -- the channel
    def sim_tail(self, lines: int = 8) -> str:
        """The last lines the simulator printed (its stdout and stderr: a traceback, a record it
        could not write), as one line of text - what every gap of this oracle says with its
        reason, so that a silence is never only a silence. The snapshots go to the socket, not
        to this file (trace_sim.py:660-666); what is printed there are errors and tracebacks."""
        path = getattr(self, "log_path", None)
        if not path or not Path(path).is_file():
            return getattr(self, "tail", None) or "no simulator log"
        try:
            with open(path, "rb") as held:
                held.seek(0, 2)
                held.seek(max(0, held.tell() - 8000))
                text = held.read().decode("utf-8", "replace")
        except OSError as error:
            return "the simulator log could not be read: %s" % error
        said = [line for line in text.splitlines() if line.strip()]
        return " | ".join(line[:200] for line in said[-lines:]) or "(the simulator said nothing)"

    def _cmd(self, name: str, payload: dict = None, timeout: float = None, step: bool = False) -> dict:
        """One command and its payload: the line the simulator writes before its ack. With
        `step` the payload is a step's record and only the keys a step is shaped with survive
        (`scrub`); `show` and `reset` answer the step under "step" and the geometry beside it.
        A line that is not JSON (a payload the simulator could not write whole) and a silence
        are named with what the channel carried last and what the simulator printed - a gap
        says why, and touch-oracle-1's "no payload for show" said nothing of either."""
        import specter_harness.legacy_sim as legacy_sim
        gui = self.sim.gui
        bound = timeout or legacy_sim.ACK_SECONDS
        try:
            ack = gui.command({"cmd": name, **(payload or {})}, timeout=bound)
        except TimeoutError as error:  # no ack: the simulator is gone, or stuck before the ack
            raise TimeoutError("no ack for %s (%s); the simulator says: %s" % (name, error, self.sim_tail()))
        if not ack.get("ok"):
            # the dispatch raised before a payload: the ack carries why, and it is said at once
            return {"unreachable": "oracle-gap: %s refused: %s; the simulator says: %s" % (name, ack.get("error"), self.sim_tail())}
        deadline = time.monotonic() + (timeout or legacy_sim.ACK_SECONDS)
        while True:
            remaining = deadline - time.monotonic()
            ev = gui.next_event(timeout=max(0.05, remaining))
            if ev is None:
                raise TimeoutError("the legacy simulator sent no payload for %s; the channel carried last: %s; the simulator says: %s" % (
                    name, _tail_of(gui), self.sim_tail()))
            if ev.get("event") == "protocol_error":
                raw = str(ev.get("raw") or "")
                raise RuntimeError("the legacy simulator sent a line that is not JSON (%d chars): %s ... %s" % (
                    len(raw), raw[:160], raw[-160:]))
            if ev.get("event") == "write_error":
                raise RuntimeError("the legacy simulator could not write the payload of %s: %s" % (name, ev.get("error")))
            if ev.get("obs_of") == name:  # the simulator's envelope: one key, the command's name
                # `show` and `reset` answer the step under "step", beside the geometry; every
                # other payload IS the step record (touch-oracle-1's shape check mistook the
                # record's own step number for that wrapper and scrubbed nothing). Only a step
                # record is scrubbed, and only when the caller asks for one (`step`): hello,
                # peek, confirm and host are not step records, and a scrub of hello left the
                # oracle "{}" - it did not start (measured, HP job toracle-4)
                if name in ("show", "reset") and isinstance(ev.get("step"), dict):
                    ev["step"] = scrub(ev["step"])
                    return ev
                return scrub(ev) if step else ev
            if ev.get("event") == "ack" and ev.get("cmd") == name and not ev.get("ok"):
                # the dispatch raised before a payload: the ack carries why
                return {"unreachable": "oracle-gap: %s: %s; the simulator says: %s" % (name, ev.get("error"), self.sim_tail())}

    # -- the case
    def ask(self, case: dict):
        cmd = case.get("cmd") if isinstance(case, dict) else None
        if cmd == "hello":
            if self.hello:
                return {"touch_seq": True, "v": 1, "seam": SEAM, "simulator": self.hello}
            return {"unreachable": self.gap or "the legacy touch oracle is not started"}
        if cmd != "touch_seq":
            return {"unreachable": "unknown command %r" % cmd}
        if self.gap:
            return {"unreachable": self.gap}
        boot = case.get("boot") or {}
        mode = case.get("mode") or boot.get("state")
        return self.run(mode, case.get("events") or [], boot)

    def run(self, mode: str, events: list, boot: dict = None) -> dict:
        boot = boot or {}
        if mode not in touch.MODES:
            return {"unreachable": "oracle-gap: no legacy screen is named for mode %r" % mode}
        if self.sim is None or self.sim.proc is None or self.sim.proc.poll() is not None:
            return {"unreachable": "oracle-gap: the legacy simulator is not running (exit %s); the simulator says: %s" % (
                self.sim.proc.returncode if self.sim is not None and self.sim.proc is not None else None, self.sim_tail())}
        trace, geometry, clock, injected = [], None, None, False
        try:
            shown = self._cmd("show", {"mode": mode, "template": template_of(mode), "state": boot.get("state"),
                                       "wallet": boot.get("wallet")})
            if "unreachable" in shown:
                return {"unreachable": "oracle-gap: %s" % shown["unreachable"].replace("oracle-gap: ", ""), "at_step": 0,
                        "hello": self.hello}
            geometry = shown.get("geometry")
            trace.append(shown["step"])
            for index, event in enumerate(events):
                step = index + 1
                kind = event.get("t") if isinstance(event, dict) else None
                if kind in ("down", "move"):
                    trace.append(self._reading(kind, event, step, geometry))
                elif kind in ("up", "poll"):
                    # the panel read with no finger: on the port a poll is touch(None), the lift (touch_seq.rs:300)
                    trace.append(self._cmd("touch", {"phase": "up", "event": event, "step": step}, step=True))
                elif kind == "clock":
                    clock = CLOCK_NOTE
                    trace.append(self._cmd("observe", {"event": event, "step": step}, step=True))
                elif kind == "reset":
                    said = self._cmd("reset", {"event": event, "step": step})
                    geometry = said.get("geometry", geometry)
                    trace.append(said["step"])
                elif kind == "host":
                    trace.append(self._host(event, step))
                elif kind == "console":
                    injected = True
                    trace.append(self._console(event, step))
                else:
                    return {"unreachable": "unknown event %r" % kind, "at_step": step, "trace": trace}
        except Exception as error:
            return {"unreachable": "oracle-gap: %s: %s" % (type(error).__name__, error), "at_step": len(trace), "trace": trace}
        return {"v": 1, "events": len(events), "geometry": geometry, "trace": trace, "clock": clock,
                "released_at": [s.get("step") for s in trace if isinstance(s, dict) and s.get("released")],
                "console_injected": injected, "seam": SEAM, "oracle": self.identity, "hello": self.hello}

    def _reading(self, kind: str, event: dict, step: int, geometry: dict) -> dict:
        point = resolve_point(event, geometry)
        if point[0] is None:
            # a name the legacy's screen does not hold: no reading is made, as on the port
            taken = {**event, "unresolved": point[1]}
            return self._cmd("observe", {"event": taken, "step": step}, step=True)
        x, y = point
        return self._cmd("touch", {"phase": "down" if kind == "down" else "move", "x": x, "y": y,
                                   "event": {**event, "x": x, "y": y}, "step": step}, step=True)

    def _host(self, event: dict, step: int) -> dict:
        """A request of the host, on the USB channel: the line the host reads, with a popup the
        request opens confirmed as mp_oracle._confirm does (the registered button whose value is
        True), waited for at most POPUP_SECONDS."""
        note = {"popup": None, "confirmed": None}

        def before():
            deadline = time.monotonic() + POPUP_SECONDS
            while time.monotonic() < deadline:
                peek = self._cmd("peek")
                if peek.get("popup"):
                    note["popup"] = peek.get("screen")
                    done = self._cmd("confirm")
                    note["confirmed"] = done.get("confirmed")
                    if not done.get("confirmed"):
                        note["stuck"] = done.get("unreachable") or done.get("error")
                        raise RuntimeError("the popup cannot be confirmed: %s" % note["stuck"])
                    return
                time.sleep(0.1)
        try:
            note["line"] = self.sim.usb.query(event.get("line") or "", before_response=before).decode("utf-8", "replace")
        except Exception as error:
            note["error"] = "%s: %s" % (type(error).__name__, error)
        try:
            note["host_errors"] = self._cmd("host").get("host_errors")
        except Exception as error:
            note["host_errors"] = repr(error)
        obs = self._cmd("observe", {"event": event, "step": step}, step=True)
        obs["host"] = note
        return obs

    def _console(self, event: dict, step: int) -> dict:
        """A line of the console, on the GUI channel as the legacy console sends it (a bare value
        is a `set`, tcp_gui.py:198-210): not a finger, and the case says so."""
        line = event.get("line") or ""
        note = None
        try:
            self.sim.gui.send_line(line)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                ev = self.sim.gui.next_event(timeout=max(0.05, deadline - time.monotonic()))
                if ev is None:
                    break
                if ev.get("event") == "ack":
                    note = {"ok": ev.get("ok"), "error": ev.get("error")}
                    break
        except Exception as error:
            note = {"error": "%s: %s" % (type(error).__name__, error)}
        obs = self._cmd("observe", {"event": event, "step": step}, step=True)
        obs["console"] = note
        return obs


def probe(legacy: LegacyTouch, mode: str) -> dict:
    """The geometry of a mode's booted legacy screen, or what the simulator said of a boot it
    could not make (pin.* when the pad's order could not be verified)."""
    answer = legacy.ask({"id": 0, "cmd": "touch_seq", "mode": mode, "boot": {**touch.MODES.get(mode, {})}, "events": []})
    if isinstance(answer, dict) and isinstance(answer.get("geometry"), dict) and answer.get("trace"):
        return answer["geometry"]
    return {"unreachable": answer}
