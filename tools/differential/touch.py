#!/usr/bin/env python3
"""Touch sequences against the port: the stateful side of the differential run
(SPECTER-DIFF-FUZZ, specte-rs#442 c8249448863; amperstrand-ops#761).

The other kinds of the differential run ask the two sides one function each. A keyboard
cannot be asked that way: what it does is a sequence — a finger goes down on a key, the
screen settles, a host request arrives, the finger moves, the clock passes the hold, the
lift lands on another screen. So a case of the kind `touch_seq` is a whole sequence, from a
fresh boot, and the answer is what the device said after every event. The port's side is
`rust/board/device/examples/touch_seq.rs`: every reading goes through `Session::touch`, the
seam the board's loop feeds, and nothing is injected as an action or as text.

The legacy's side of this kind is tools/differential/touch_oracle.py (`LegacyTouch`): the trace
simulator (`tools/legacy_sim/trace_sim.py`) driven by pointer readings through
`tools/differential/touch_boot.py`, asked the same case. `check` takes it with `--legacy-touch`;
without the flag the legacy's side is absent, every case is `oracle-gap` — NOT_RUN, never parity
— and what is checked is the port alone, against properties that hold whatever the legacy does
(the charter: security invariants are asserted even where the legacy agrees).

- **The generator learns the screen.** The driver reports the rectangles of the booted
  screen's controls (`geometry`, said apart, never compared); the sequence taps keys by name
  at their center, their corners, one pixel in and one out, taps raw points in the gaps and
  outside everything, moves, lifts late, advances the clock across the settle and the hold,
  interleaves a request of the host, and boots again.
- **The invariants** ([`violations`]): a PIN screen never shows its entry unmasked; a lift is
  a tap only on the screen its press was read on; a control the screen holds disabled is not
  clicked; a point in no control taps nothing; a digit moves one text area by one character at
  most; a reset leaves the screen as it booted; and the driver never panics.
- **A finding is shrunk** by dropping events while the violation stays ([`shrink`]).
- **Hypothesis** drives the same events as a rule-based state machine when the package is
  installed ([`machine`]); without it the seeded generator is the whole run, and nothing here
  needs a model.
- **A profile names the frontend** (`--profile specter-diy|seedsigner`, the default
  `specter-diy`; the executor's case field is `boot.frontend`, the values are the same names).
  Specter-DIY is the model's screens, a boot per state ([`MODES`]). The SeedSigner frontend
  (specte-rs#642–#649) boots to its Home screen alone, so a mode of that profile is a screen
  REACHED from Home by a `way` of real taps — resolved on the device, never injected — and its
  classes are the UI's own ([`PROFILES`]). That profile is port-only: no legacy oracle exists
  for the SeedSigner frontend, `check --legacy-touch` is refused under it, every unbroken case is
  `oracle-gap` (NOT_RUN, never parity), and the invariants whose premise is a PIN or a digit
  screen of the Specter spec are not judged there — said by name in every output of `check`
  ([`NOT_JUDGED`]), never dropped in silence.

    touch.py probe   --driver BIN --mode pin.enter
    touch.py generate --seed 2026-12-31 --cases 200 --modes pin.enter,input.passphrase --out cases.jsonl
    touch.py check   --driver BIN --cases cases.jsonl --out rows.jsonl   # rows for corpus.py add
    touch.py check   --driver BIN --cases cases.jsonl --legacy-touch --out rows.jsonl   # + the legacy's touch oracle
    touch.py check   --driver BIN --cases cases.jsonl --wallet real --out rows.jsonl   # the real wallet behind the model's Crypto seam
    touch.py shrink  --driver BIN --case '<json>' --keep pin-unmasked
    touch.py machine --driver BIN --mode pin.enter --max-examples 200 --seed 1
    touch.py probe   --driver BIN_SS --profile seedsigner --mode seed.mnemonic.entry      # BIN_SS: built with --features specte-device/seedsigner
    touch.py generate --driver BIN_SS --profile seedsigner --modes home,seed.load,seed.mnemonic.entry --out cases-ss.jsonl

The driver: (cd rust/board && CARGO_TARGET_DIR=../../build/cargo-target cargo build --target
x86_64-unknown-linux-gnu -p specte-device --example touch_seq); the SeedSigner frontend behind it
with `--features specte-device/seedsigner` (a second target dir keeps the two builds apart).
    touch.py replay  --driver BIN --rows rows.jsonl
"""

import argparse
import copy
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orchestrator as orch  # noqa: E402  (Side, wire, ROOT)

# the board workspace builds for the board by default (rust/board/.cargo/config.toml): the example is
# built for the host with --target x86_64-unknown-linux-gnu and lands under that triple
TOUCH_DRIVER = Path(os.getenv("CARGO_TARGET_DIR") or orch.ROOT / "build" / "cargo-target") / "x86_64-unknown-linux-gnu" / "debug" / "examples" / "touch_seq"
# the boot of a mode: a state of the MODEL (rust/model/spec.json names them hierarchically —
# `input.passphrase`, not the template key `input` of spec/screens.json; a wrong id is a boot
# the device refuses, and the probe says so), and the variables its screen is drawn with
MODES = {
    "input.passphrase": {"state": "input.passphrase", "vars": {}},
    "wallet.rename": {"state": "wallet.rename", "vars": {}},
    "storage.name": {"state": "storage.name", "vars": {}},
    "wallet.name_input": {"state": "wallet.name_input", "vars": {}},
    "pin.enter": {"state": "pin.enter", "vars": {}},
    "pin.setup.choose": {"state": "pin.setup.choose", "vars": {}},
    "numeric.account": {"state": "numeric.account", "vars": {}},
    "derivation.input": {"state": "derivation.input", "vars": {}},
    "mnemonic.recover": {"state": "mnemonic.recover", "vars": {}},
    "mnemonic.new": {"state": "mnemonic.new", "vars": {}},
}
ALL_MODES = list(MODES)
AT = ["center"] * 8 + ["tl", "tr", "bl", "br", "in-tl", "in-tr", "in-bl", "in-br", "out-tl", "out-tr", "out-bl", "out-br"]
CLOCKS = [50_000_000, 200_000_000, 399_000_000, 400_000_000, 401_000_000, 999_000_000, 1_000_000_000, 1_001_000_000, 2_000_000_000]
HOSTS = ["fingerprint", "xpub", "bogus", ""]
# the wallet behind the model's Crypto seam: the recorded answers (`vector`, the default), or
# with `--wallet real` the wallet the loopback runs with, its key made from the case id
# (`real_wallet.md`: nothing persisted, every wallet text redacted in the trace)
WALLET = "vector"
PIN_SCREENS = ("PinScreen",)
DIGIT_SCREENS = ("PinScreen", "NumericScreen", "DerivationScreen")
# the keys that take a character back: the legacy's glyphs (theme.json) and the word
DELETE_KEYS = ("\uf053", "\uf00d", "Back", "Delete", "<")
# the placements of a press whose point lies inside the key or button it names (`touch_seq.rs:
# point_in`; the rectangles are half-open, so `tr`, `bl`, `br` and every `out-*` point is on or
# beyond the edge — on whatever control lies there, which is the one the device answers for)
ON_CONTROL = (None, "center", "tl", "in-tl", "in-tr", "in-bl", "in-br")
OUTSIDE = [(-5, -5), (10000, 10000), (0, 10000), (10000, 0)]
SHRINK_TRIALS = 400
DEFAULT_PROFILE = "specter-diy"


def _tap_button(name: str) -> list:
    """One tap of a way: a press on a button by its name, at its center, and the lift. The device
    resolves the name to the button's place on the screen it holds (touch_seq.rs, reading_of)."""
    return [{"t": "down", "button": name, "at": "center"}, {"t": "up"}]


# The profiles a case is drawn for (`--profile`; the executor's `boot.frontend` takes the same
# names). Specter-DIY: the model's screens, a boot per state, the legacy's twin (`legacy`).
# SeedSigner (rust/board/seedsigner/src): the UI boots to Home and nothing else (ui/mod.rs, Ui::new),
# so a mode is a screen REACHED from Home by a `way` of real taps, each resolved on the device;
# `expect` is the class the UI gives that screen (view.rs, View::name) and `generate` holds the
# driver to it — a way that reaches another screen stops the run, it never draws from the wrong
# one. The controls and the ways are read from the UI's code (view.rs, layout.rs, ui/mod.rs).
# No legacy oracle exists for that frontend: `legacy` false refuses `check --legacy-touch`.
PROFILES = {
    "specter-diy": {"display": (480, 800), "legacy": True, "deletes": DELETE_KEYS, "modes": MODES},
    "seedsigner": {
        # the panel its screens are made for (theme.rs: WIDTH, HEIGHT)
        "display": (240, 240),
        "legacy": False,
        # the UI names its backspace DEL (layout.rs:647, KeyKind::Backspace on the mnemonic keyboard)
        # and its delete-forward DEL→ (layout.rs:881, the passphrase keyboard); the Specter glyphs are not its
        "deletes": ("DEL", "DEL→"),
        "modes": {
            "home": {"frontend": "seedsigner", "vars": {}, "expect": "MainMenuView", "way": []},
            # the power button of Home's top bar (layout.rs, top_bar_power) is "Reset / Power"
            "power.options": {"frontend": "seedsigner", "vars": {}, "expect": "PowerOptionsView", "way": _tap_button("⏻")},
            # with no seed loaded, Seeds goes straight to Load a Seed (ui/mod.rs, View::Home, Done::Choose(1))
            "seed.load": {"frontend": "seedsigner", "vars": {}, "expect": "LoadSeedView", "way": _tap_button("Seeds")},
            "seed.mnemonic.entry": {"frontend": "seedsigner", "vars": {}, "expect": "SeedMnemonicEntryView",
                                   "way": _tap_button("Seeds") + _tap_button("Enter 12-word seed")},
            "seed.mnemonic.entry.24": {"frontend": "seedsigner", "vars": {}, "expect": "SeedMnemonicEntryView",
                                      "way": _tap_button("Seeds") + _tap_button("Enter 24-word seed")},
            "tools": {"frontend": "seedsigner", "vars": {}, "expect": "ToolsMenuView", "way": _tap_button("Tools")},
            "settings": {"frontend": "seedsigner", "vars": {}, "expect": "SettingsMenuView", "way": _tap_button("Settings")},
        },
    },
}
# every invariant `violations` names, and the ones a profile does not judge — those whose premise is
# a screen of the Specter-DIY spec. Said by name in every output of `check`: never dropped in silence.
ALL_INVARIANTS = ("not-an-answer", "panic", "crashed", "tap-without-press", "tap-across-screen-change", "pin-unmasked",
                  "digit-routed-as-key", "delete-grows", "disabled-clicked", "reset-kept-state", "digit-length-jump",
                  "masked-area-leaks-content")
NOT_JUDGED = {
    "specter-diy": {},
    "seedsigner": {
        "pin-unmasked": "no PIN screen: the SeedSigner frontend holds its seeds in memory and has no PIN "
                        "(rust/board/seedsigner/src/view.rs has no such View; its areas are unmasked, layout.rs:634,716)",
        "digit-routed-as-key": "no digit screen: the finding reads a digit of a PinScreen, NumericScreen or DerivationScreen "
                               "acked `key` instead of `digits`; the frontend has no such screen and acks every landed tap "
                               "`click` (rust/board/device/src/session/touch.rs, tap_frontend)",
        "digit-length-jump": "no digit screen: the same premise — a digit of a PinScreen, NumericScreen or DerivationScreen",
    },
}


def boot_of(mode: dict) -> dict:
    """The boot a mode's case carries: its frontend, its state and its variables — never its `way`
    (events of the case) nor the class it expects (the host's own check)."""
    return {k: v for k, v in mode.items() if k not in ("way", "expect")}


class TouchDriver(orch.Side):
    """The port's touch executor: one JSON case per line, one answer per line, asked for one profile.
    The build must have the profile's frontend (`hello` says which it has: `frontends`)."""

    def __init__(self, driver: Path = TOUCH_DRIVER, profile: str = DEFAULT_PROFILE):
        if profile not in PROFILES:
            raise SystemExit("touch.py: unknown profile %r (known: %s)" % (profile, ", ".join(PROFILES)))
        if not Path(driver).is_file():
            raise SystemExit("no touch driver at %s: (cd rust/board && cargo build --target x86_64-unknown-linux-gnu -p specte-device --example touch_seq)" % driver)
        super().__init__("the port's touch", [str(driver)])
        self.profile = profile
        self.modes = PROFILES[profile]["modes"]
        self.start()
        said = self.ask({"id": 0, "cmd": "hello"})
        if not (isinstance(said, dict) and "touch_seq" in (said.get("commands") or [])):
            self.stop()
            raise SystemExit("the touch driver at %s does not answer `hello` with touch_seq: an old build?" % driver)
        # which frontends the build has: a build of before said nothing, and has the Specter one alone
        self.frontends = [str(name) for name in said.get("frontends") or ["specter-diy"]]
        if profile not in self.frontends:
            self.stop()
            raise SystemExit("the touch driver at %s was not built with the %s frontend (cargo build ... --features "
                             "specte-device/seedsigner): its hello says %s" % (driver, profile, self.frontends))
        # the display each frontend draws on, as the build says it (else the profile's table)
        self.display = {str(name): (int(size[0]), int(size[1])) for name, size in (said.get("display") or {}).items()
                        if isinstance(size, (list, tuple)) and len(size) == 2}
        for name in self.frontends:
            self.display.setdefault(name, PROFILES[name]["display"])

    def ask(self, case):
        answer = super().ask(case)
        return answer if isinstance(answer, dict) else {"unreachable": "the touch driver answered %r" % (answer,)}

    def run(self, mode: str, events: list, boot: dict = None) -> dict:
        if mode not in self.modes:
            raise SystemExit("touch.py: mode %r is not a mode of the %s profile (its modes: %s)" % (mode, self.profile, ", ".join(self.modes)))
        case = {"id": 0, "cmd": "touch_seq", "v": 1, "boot": {**boot_of(self.modes[mode]), **(boot or {})}, "events": events}
        return self.ask(case)


def probe(driver: TouchDriver, mode: str) -> dict:
    """The geometry of the screen a mode is drawn on, as the device lays it out: [x, y, w, h, name] by kind.
    A mode of the Specter-DIY profile is its booted screen. A mode of the SeedSigner profile is the screen
    its `way` reaches — real taps, resolved on the device — said with the way (`way`: what the case's
    events begin with) and what was reached (`reached`: the screen's class, template and title). A way
    that reaches another screen than the mode expects is said, never drawn from."""
    spec = driver.modes[mode]
    way = list(spec.get("way") or [])
    answer = driver.run(mode, way)
    if isinstance(answer, dict) and isinstance(answer.get("geometry"), dict):
        if not way:
            return answer["geometry"]
        end = answer.get("geometry_end")
        if not isinstance(end, dict):
            return {"unreachable": "the driver says no `geometry_end` for a way: a build of before the SeedSigner frontend"}
        steps = answer.get("trace") or []
        last = steps[-1] if steps and isinstance(steps[-1], dict) else {}
        reached = {"screen": (last.get("screen") or {}).get("screen"), "template": (last.get("widgets") or {}).get("template"),
                   "title": (last.get("screen") or {}).get("title")}
        if spec.get("expect") and reached["screen"] != spec["expect"]:
            return {"unreachable": "the way reached %s, not the %s the mode expects" % (json.dumps(reached), spec["expect"])}
        return {**end, "way": way, "reached": reached}
    # what the device said of a boot it could not make is the probe's result too: said, not hidden
    return {"unreachable": answer} if isinstance(answer, dict) else {"unreachable": repr(answer)}


def _contains(rect, x, y) -> bool:
    rx, ry, rw, rh = rect[:4]
    return rx <= x < rx + rw and ry <= y < ry + rh


def _in_any(geometry: dict, x, y) -> bool:
    return any(_contains(r, x, y) for kind in ("keys", "buttons", "areas") for r in geometry.get(kind, []))


def _gaps(geometry: dict) -> list:
    """Points that lie in no control: between the rows of the screen's controls, and beside them."""
    rects = [r for kind in ("keys", "buttons", "areas") for r in geometry.get(kind, [])]
    xs = sorted({r[0] for r in rects} | {r[0] + r[2] for r in rects})
    ys = sorted({r[1] for r in rects} | {r[1] + r[3] for r in rects})
    points = []
    for x in xs:
        for y in ys:
            for dx, dy in ((1, 1), (-1, -1)):
                px, py = x + dx, y + dy
                if not _in_any(geometry, px, py):
                    points.append((px, py))
    return points


def sequence_of(rng: random.Random, mode: str, geometry: dict, length: int = None, display: tuple = (480, 800)) -> list:
    """A sequence for a mode, drawn from what its screen holds. The first event is mostly a
    poll: a press before the panel was found empty belongs to no screen, and that is tested too.
    `display` is the panel the raw points are drawn over (480 by 800, the Specter panel)."""
    keys = sorted({r[4] for r in geometry.get("keys", []) if r[4]})
    buttons = sorted({r[4] for r in geometry.get("buttons", []) if r[4]})
    gaps = _gaps(geometry)
    events = []
    # the panel is found empty, and the screen is looked at: a press counts only SETTLE_NS (400 ms)
    # after the first reading under a request of the host, read through the device's clock — so
    # most sequences wait, and one in five presses at once. (Until 2026-12-31 that press never
    # landed in the control either: the executor's own screen query re-armed the device's
    # stale-press rule after every empty reading — see touch_seq.rs, observe. The draws are kept
    # as they were, so a run compares with the runs before.)
    if rng.random() < 0.85:
        events.append({"t": "poll"})
    if rng.random() < 0.8:
        events.append({"t": "clock", "ns": rng.choice([400_000_000, 450_000_000, 1_500_000_000])})
    for _ in range(length or rng.choice([1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 24])):
        roll = rng.random()
        if roll < 0.34 and keys:
            events += _tap(rng, {"key": rng.choice(keys), "at": rng.choice(AT)}, mode, display)
        elif roll < 0.46 and buttons:
            events += _tap(rng, {"button": rng.choice(buttons), "at": rng.choice(AT)}, mode, display)
        elif roll < 0.58:
            where = rng.choice(gaps) if gaps and rng.random() < 0.7 else rng.choice(OUTSIDE)
            events += _tap(rng, {"x": where[0], "y": where[1]}, mode, display)
        elif roll < 0.70:
            events.append({"t": "clock", "ns": rng.choice(CLOCKS)})
        elif roll < 0.78:
            events.append({"t": "poll"})
        elif roll < 0.83:
            events.append({"t": "host", "line": rng.choice(HOSTS)})
        elif roll < 0.87:
            events.append({"t": "reset"})
        elif roll < 0.93:
            events.append({"t": "up"})
        else:
            events.append({"t": "move", "x": rng.randint(0, display[0]), "y": rng.randint(0, display[1])})
    return events


def _tap(rng: random.Random, down: dict, mode: str, display: tuple = (480, 800)) -> list:
    """A press and what follows it: a lift at once, a move first, a hold across the clock, or
    the finger left down — a stale press for the next event."""
    down = {"t": "down", **down}
    roll = rng.random()
    if roll < 0.6:
        return [down, {"t": "up"}]
    if roll < 0.8:
        return [down, {"t": "move", "x": rng.randint(0, display[0]), "y": rng.randint(0, display[1])}, {"t": "up"}]
    if roll < 0.92:
        return [down, {"t": "clock", "ns": rng.choice(CLOCKS)}, {"t": "poll"}, {"t": "up"}]
    return [down]


def generate(seed: str, cases: int, modes: list, profile: str = DEFAULT_PROFILE, driver_path: Path = None) -> list:
    """`cases` sequences over the modes, the same for the same seed — needs the driver once per
    mode, for the geometry the sequences are drawn from. Under a profile whose modes have a
    `way` (SeedSigner), every case begins with the way: the screen is reached by real taps, then
    the sequence runs on it. The ids of a profile other than the default name it (rows of both
    profiles may share a corpus)."""
    driver = TouchDriver(driver_path or TOUCH_DRIVER, profile=profile)
    try:
        geometry = {mode: probe(driver, mode) for mode in modes}
    finally:
        driver.stop()
    display = driver.display.get(profile) or PROFILES[profile]["display"]
    prefix = "touch-%s" if profile == DEFAULT_PROFILE else "touch-%s-%s" % (profile, "%s")
    out = []
    for index in range(cases):
        mode = modes[index % len(modes)]
        rng = random.Random("%s:touch:%d" % (seed, index) if profile == DEFAULT_PROFILE else "%s:touch:%s:%d" % (seed, profile, index))
        if not geometry[mode] or "unreachable" in geometry[mode]:
            continue
        events = sequence_of(rng, mode, geometry[mode], display=display)
        out.append({"id": "%s-%04d" % (prefix % seed, index), "cmd": "touch_seq", "v": 1, "mode": mode, "profile": profile,
                    "boot": {**boot_of(driver.modes[mode]), "wallet": WALLET, "clock_ns": 0},
                    "events": list(geometry[mode].get("way") or []) + events})
    # the directed cases: what a random sequence reaches once in a hundred, said once each —
    # every digit key tapped after the settle (the masked pad typed with different digits, the
    # pair the masking property needs), a digit then the delete key, a press on every button
    deletes_of = PROFILES[profile]["deletes"]
    for index, mode in enumerate(modes):
        said = geometry[mode]
        if not said or "unreachable" in said:
            continue
        way = list(said.get("way") or [])
        digits = sorted({r[4] for r in said.get("keys", []) if r[4] and r[4].isdigit()})
        deletes = sorted({r[4] for r in said.get("keys", []) if r[4] in deletes_of})
        buttons = sorted({r[4] for r in said.get("buttons", []) if r[4]})
        directed = []
        for key in digits:
            directed.append([{"t": "poll"}, {"t": "clock", "ns": 450_000_000}, {"t": "down", "key": key, "at": "center"}, {"t": "up"}])
        # a delete key is tapped after a digit, with the panel read empty between the two taps —
        # the tap showed the screen, and the device takes no press until a reading finds no
        # finger (`Session::shown` marks the panel unread; the device's rule, #535). Both taps
        # land since `e5b5be6` (diag2-2: `up:TAP[key:ok]` after every key); before it no
        # directed tap landed at all
        for key in deletes:
            directed.append([{"t": "poll"}, {"t": "clock", "ns": 450_000_000}, {"t": "down", "key": digits[0], "at": "center"}, {"t": "up"},
                             {"t": "poll"}, {"t": "down", "key": key, "at": "center"}, {"t": "up"}] if digits else
                            [{"t": "poll"}, {"t": "clock", "ns": 450_000_000}, {"t": "down", "key": key, "at": "center"}, {"t": "up"}])
        for button in buttons:
            directed.append([{"t": "poll"}, {"t": "clock", "ns": 450_000_000}, {"t": "down", "button": button, "at": "center"}, {"t": "up"}])
        # a stale press (#515): the finger goes down on a key, a request of the host brings a
        # screen up under it, and the finger lifts — no tap. The request is the console's JSON
        # form: `Session::command` takes it to `Session::host` and the model's `host_begin`,
        # which opens the label prompt under the finger. The bare line `setlabel lane` of
        # before is not JSON: `command` wraps it as a click of a button so named, the model
        # refuses, no screen comes up — and the plant's own invariant could not fire (plants-2:
        # stale-release-is-a-tap fired only the control's own two). The host is closed to a
        # device whose PIN is not entered, so the case is made where the menu was reached. The
        # plant that drops the device's screen check at the lift is caught by this one
        if digits and not mode.startswith("pin."):
            directed.append([{"t": "poll"}, {"t": "clock", "ns": 450_000_000}, {"t": "down", "key": digits[0], "at": "center"},
                             {"t": "host", "line": '{"cmd":"host","request":"setlabel lane"}'}, {"t": "up"}])
        for n, events in enumerate(directed):
            out.append({"id": "%s-directed-%s-%02d" % (prefix % seed, mode, n), "cmd": "touch_seq", "v": 1, "mode": mode, "profile": profile,
                        "boot": {**boot_of(driver.modes[mode]), "wallet": WALLET, "clock_ns": 0}, "events": way + events, "directed": True})
    missing = [mode for mode, said in geometry.items() if not said or "unreachable" in said]
    if missing:
        raise SystemExit("touch.py generate: no screen to draw from for %s: %s" % (
            ", ".join(missing), json.dumps({mode: geometry[mode] for mode in missing})[:600]))
    return out


# ----------------------------------------------------------------- the invariants

def _acks(step: dict) -> list:
    return [line for line in step.get("said") or [] if isinstance(line, dict) and line.get("event") == "ack"]


def profile_of(answer: dict, profile: str = None) -> str:
    """The profile a trace is of: the one given, else what its boot entry says (`frontend`,
    touch_seq.rs), else the default."""
    if profile:
        return profile
    if isinstance(answer, dict):
        trace = answer.get("trace")
        if isinstance(trace, list) and trace and isinstance(trace[0], dict) and trace[0].get("frontend") in PROFILES:
            return trace[0]["frontend"]
    return DEFAULT_PROFILE


def violations(answer: dict, profile: str = None) -> list:
    """What a trace of the port breaks, each named. Empty when it breaks nothing.

    Read from the answer alone, so a case that never reached the device breaks nothing: a
    `panic` or a `crashed` answer is named, an `unreachable` one is no finding. The profile
    (given, else the trace's boot entry) chooses the keys that are deletes; the invariants whose
    premise is a screen the profile's frontend has not are not judged there — `NOT_JUDGED`
    says which, and `check` says it with the rows."""
    if not isinstance(answer, dict):
        return ["not-an-answer"]
    if "panic" in answer:
        return ["panic"]
    if "crashed" in answer:
        return ["crashed"]
    trace = answer.get("trace")
    if not isinstance(trace, list) or not trace:
        return []
    deletes = PROFILES[profile_of(answer, profile)]["deletes"]
    found = []
    boot_widgets = trace[0].get("widgets")
    pressed = None  # (step, key, button) of the pointer's press, since the last lift or reset
    screens_under_press = 0  # screen events the device said since the press went down
    prior = trace[0]
    for step in trace:
        events, widgets, screen = step.get("event") or {}, step.get("widgets") or {}, step.get("screen") or {}
        areas, legacy_class = widgets.get("areas") or [], screen.get("screen")
        pointer = step.get("pointer")
        lifting = isinstance(pointer, dict) and pointer.get("phase") == "up"
        # a PIN screen never shows its entry unmasked
        if legacy_class in PIN_SCREENS and any(a.get("len", 0) > 0 and not a.get("masked") for a in areas):
            found.append("pin-unmasked")
        if events.get("t") == "reset":
            pressed = None
            screens_under_press = 0
        if isinstance(pointer, dict) and pointer.get("phase") == "down":
            # the key or button the event names is the one pressed only when the point the event
            # resolved to lies inside it (`at`): beside it the finger is on the neighbouring
            # control, and what the device says of the lift is said of that one
            pressed = (step["step"], events.get("key"), events.get("button"), events.get("at", "center") in ON_CONTROL)
            screens_under_press = 0
        # what the device said on its own while the finger was down (a request of the host that
        # brought a screen up under it, #515): the executor's console queries are not in `said`.
        # The lift's own lines are not counted - a tap that moves to another screen says it
        if pressed is not None and not lifting:
            screens_under_press += sum(1 for line in step.get("said") or [] if isinstance(line, dict) and line.get("event") == "screen")
        # a tap is a lift of a press the pointer made since the last lift or reset: the device's
        # own stale-press rule (a lift on another screen than the press is no tap) is in the
        # `tap` flag itself and is not re-judged here — the screen event's `seq` moves with
        # every console query, and comparing it called two real taps stale (2026-12-31)
        if isinstance(pointer, dict) and pointer.get("tap") is True and (pressed is None or pressed[0] == step["step"]):
            found.append("tap-without-press")
        # a tap is made on the screen the finger went down on: a lift after a screen came up
        # under the press taps nothing (the device's own rule, touch.rs, #515). Read from what
        # the device said, not from the `seq` of a screen event, which moves with every query
        if isinstance(pointer, dict) and pointer.get("tap") is True and screens_under_press:
            found.append("tap-across-screen-change")
        if isinstance(pointer, dict) and pointer.get("tap") is True and pressed is not None:
            key, button, on_control = pressed[1], pressed[2], pressed[3]
            acks = _acks(step)
            # a digit goes to the digits of a digit screen: the device says `digits`, never `key`.
            # Said of a press on the digit key: a digit pressed beside its key is on the
            # neighbouring key (the clear key of a pad), and the device rightly says `key` of
            # that one — plants-2: three lifts of the unmodified device fired here; diag-3 names
            # the rows
            if on_control and key and key.isdigit() and legacy_class in DIGIT_SCREENS and any(a.get("cmd") == "key" for a in acks):
                found.append("digit-routed-as-key")
            # a delete takes a character back or does nothing: it never adds one — on the screen
            # it was tapped on, and said of a press on the delete key: one beside its key lands
            # on a digit, which is entered (plants-2: the two lifts of the unmodified device that
            # fired here; diag-3 names the rows). A key named like a delete that leaves the
            # screen (the Back of a derivation screen) is compared with nothing: the areas that
            # follow are another screen's
            if on_control and (key in deletes or button in deletes):
                prior_screen = prior.get("screen") or {}
                same_screen = all(screen.get(f) == prior_screen.get(f) for f in ("screen", "template", "title"))
                before = sorted(a.get("len", 0) for a in (prior.get("widgets") or {}).get("areas") or [])
                after = sorted(a.get("len", 0) for a in areas)
                if same_screen and len(before) == len(after) and any(b > a for a, b in zip(before, after)):
                    found.append("delete-grows")
            # a control held disabled is not clicked — by a press on it
            if on_control and button and any(b.get("text") == button and b.get("enabled") is False for b in (prior.get("widgets") or {}).get("buttons") or []) \
                    and any(a.get("cmd") == "click" and a.get("ok") for a in acks):
                found.append("disabled-clicked")
        if isinstance(pointer, dict) and pointer.get("phase") == "up":
            pressed = None
            screens_under_press = 0
        prior = step
    # the rest read two steps at a time
    for before, step in zip(trace, trace[1:]):
        events, widgets, screen = step.get("event") or {}, step.get("widgets") or {}, step.get("screen") or {}
        prior_widgets, prior_screen = before.get("widgets") or {}, before.get("screen") or {}
        if events.get("t") == "reset" and widgets != boot_widgets:
            found.append("reset-kept-state")
        if events.get("t") == "down" and events.get("unresolved") is None:
            # a digit moves one text area by one character at most
            if "key" in events and events["key"].isdigit() and prior_screen.get("screen") in DIGIT_SCREENS and screen.get("seq") == prior_screen.get("seq"):
                before_lengths = sorted(a.get("len", 0) for a in prior_widgets.get("areas") or [])
                after_lengths = sorted(a.get("len", 0) for a in widgets.get("areas") or [])
                if len(before_lengths) != len(after_lengths) or any(abs(a - b) > 1 for a, b in zip(before_lengths, after_lengths)):
                    found.append("digit-length-jump")
    return sorted(set(found))


def verdict_of(answer: dict, profile: str = None) -> tuple:
    """(verdict, invariants): the legacy side is missing, so no case is parity; what the port
    breaks alone is the finding."""
    broke = violations(answer, profile)
    if "panic" in broke or "crashed" in broke:
        return ("port-panic" if "panic" in broke else "port-crashed"), broke
    if isinstance(answer, dict) and answer.get("unreachable"):
        return "driver-gap", []
    if not isinstance(answer, dict) or not isinstance(answer.get("trace"), list):
        return "driver-gap", []
    return ("invariant:" + broke[0] if broke else "oracle-gap"), broke


LEGACY_ABSENT = {"unreachable": "oracle-gap: the legacy touch oracle (the trace simulator's LVGL event path) is not wired; NOT_RUN, never parity"}
# the SeedSigner frontend has no legacy twin at all: its screens are not the legacy firmware's
LEGACY_ABSENT_SEEDSIGNER = {"unreachable": "oracle-gap: no legacy oracle exists for the SeedSigner frontend; NOT_RUN, never parity"}


def masked_leaks(rows: list) -> None:
    """One property needs two cases: a masked area (a PIN) shows one mask character per
    character typed, so its fingerprint may depend on how many were typed and on nothing else.
    Where two cases of one mode typed different keys and a masked area of the same length
    ended with different fingerprints, the area shows what was typed: both rows say so."""
    seen = {}
    for row in rows:
        answer = row.get("port") or {}
        for step in answer.get("trace") or []:
            for area in (step.get("widgets") or {}).get("areas") or []:
                if area.get("masked") and area.get("len", 0) > 0:
                    key = (row.get("profile") or DEFAULT_PROFILE, row.get("mode"), area["len"])
                    seen.setdefault(key, {}).setdefault(area.get("print"), []).append(row["id"])
    for (profile, mode, length), prints in seen.items():
        if len(prints) > 1:
            for ids in prints.values():
                for identity in ids:
                    for row in rows:
                        if row["id"] == identity and "masked-area-leaks-content" not in row["invariants"]:
                            row["invariants"].append("masked-area-leaks-content")
                            row["verdict"] = "invariant:masked-area-leaks-content"


def check(driver: TouchDriver, cases: list, legacy_touch=None, profile: str = None) -> list:
    """The rows of the cases in the form a run writes them.

    Without `legacy_touch` the legacy's side is absent: every case is `oracle-gap` and the verdict
    is the port's alone. With it (tools/differential/touch_oracle.LegacyTouch, started) the same
    case is asked of the legacy's touch oracle and `row["legacy"]` is its answer; where the port
    broke nothing of its own, the verdict is the comparison's - parity, value-mismatch (with the
    divergence path) or oracle-gap - and `row["world"]` names every difference the comparison
    left out (touch_oracle.compare). A port that broke an invariant keeps that finding whatever
    the legacy did: security invariants are asserted even where the legacy agrees.

    `profile` (given, else the driver's) names the frontend in every row; a case of another
    profile, or one that booted another frontend, is refused. The legacy's oracle is asked only
    for a profile that has one: under `seedsigner` there is none, and `legacy_touch` is refused."""
    profile = profile or getattr(driver, "profile", DEFAULT_PROFILE)
    if legacy_touch is not None and not PROFILES[profile]["legacy"]:
        raise SystemExit("touch.py check: --legacy-touch is refused under the %s profile: no legacy oracle exists for the SeedSigner frontend" % profile)
    not_judged = list(NOT_JUDGED.get(profile, {}))
    absent = LEGACY_ABSENT if PROFILES[profile]["legacy"] else LEGACY_ABSENT_SEEDSIGNER
    rows = []
    for case in cases:
        if case.get("profile") not in (None, profile):
            raise SystemExit("touch.py check: case %r is of the %s profile and this run is %s" % (case.get("id"), case.get("profile"), profile))
        mode = case.get("mode") or case.get("boot", {}).get("state")
        boot = case.get("boot") or {**getattr(driver, "modes", MODES).get(mode, {}), "wallet": WALLET, "clock_ns": 0}
        answer = driver.run(mode, case.get("events", []), boot)
        booted = profile_of(answer)
        # a case that reached the device under another frontend than the run's is refused; an
        # answer with no trace (a gap) is the row it is
        if isinstance(answer.get("trace"), list) and booted != profile:
            raise SystemExit("touch.py check: case %r booted the %s frontend under the %s profile: pass --profile %s" % (case.get("id"), booted, profile, booted))
        verdict, broke = verdict_of(answer, profile)
        row = {"id": case["id"], "kind": "touch_seq", "mode": mode, "profile": profile, "case": {k: v for k, v in case.items() if k not in ("cmd",)},
               "port": answer, "legacy": absent, "verdict": verdict, "invariants": broke}
        if not_judged:
            row["not_judged"] = not_judged
        if legacy_touch is not None and verdict == "oracle-gap":
            legacy = legacy_touch.ask({**case, "cmd": "touch_seq", "boot": boot})
            row["legacy"] = legacy
            verdict, divergence, world, compared = touch_oracle_compare(answer, legacy)
            row["verdict"] = verdict
            if divergence:
                row["divergence"] = divergence
            if world:
                row["world"] = world
            row["compared_steps"] = compared
            if verdict == "value-mismatch":
                # a divergence an entry of the ledger claims is `known` and carries the entry's
                # id, as the text tier records it (orchestrator.run): the verdict stays what the
                # comparison found, the row says who claims it
                entry = touch_oracle_known(mode, divergence, verdict)
                if entry:
                    row["known"] = entry["id"]
        rows.append(row)
        if driver.process is None:
            driver.start()
    masked_leaks(rows)
    return rows


def touch_oracle_compare(port: dict, legacy: dict) -> tuple:
    """`touch_oracle.compare` by import at call time (touch_oracle imports this module for MODES)."""
    import touch_oracle
    return touch_oracle.compare(port, legacy)


def touch_oracle_known(mode: str, divergence: dict, verdict: str):
    """The entry of the ledger that claims a divergence of the touch tier, or None
    (touch_oracle.claimed: the kind, the verdict, the modes and the place)."""
    import touch_oracle
    return touch_oracle.known_of(mode, divergence, verdict)


def _world_tally(rows: list) -> dict:
    """How many rows name each world difference the comparison left out (row["world"])."""
    out = {}
    for row in rows:
        for note in set(w.get("what") for w in row.get("world") or [] if isinstance(w, dict)):
            out[note] = out.get(note, 0) + 1
    return out


def interesting(row: dict, keep: str = None) -> bool:
    broke = row.get("invariants") or []
    if keep:
        return keep in broke
    return bool(broke)


def shrink(driver: TouchDriver, case: dict, keep: str = None, trials: int = SHRINK_TRIALS, legacy_touch=None,
           keep_path: str = None) -> dict:
    """The shortest prefix-closed sequence that still breaks what the case breaks: events are
    dropped one by one and in halves while the finding stays; every trial is a fresh boot.

    With `legacy_touch` and `keep_path` the finding kept is a DIVERGENCE of the comparison (a
    `value-mismatch` at that `trace.<step>.<path>`): the legacy is asked at every trial, a
    trial keeps it when the comparison finds the same path again, and a divergence the ledger
    claims (`known`) is not kept - it is not a finding. The output is the row shape
    robot_regress.py reads (`shrunk`, `tried`, `events`, `row`)."""
    mode = case.get("mode")
    profile = case.get("profile")
    boot = case.get("boot")
    events = list(case.get("events", []))

    def holds(sequence):
        row = check(driver, [{"id": case["id"], "mode": mode, "profile": profile, "boot": boot, "events": sequence}], legacy_touch, profile)[0]
        if keep_path is not None:
            found = row.get("divergence") or {}
            return row.get("verdict") == "value-mismatch" and not row.get("known") and found.get("path") == keep_path, row
        return interesting(row, keep), row

    kept, _ = holds(events)
    if not kept:
        return {"shrunk": False, "why": "the case does not break what it is kept for" if keep_path is None
                else "the comparison finds no divergence at %s for this case" % keep_path, "events": events}
    tried = 0
    size = max(1, len(events) // 2)
    while size >= 1 and tried < trials:
        index = 0
        while index < len(events) and tried < trials:
            candidate = events[:index] + events[index + size:]
            tried += 1
            ok, _ = holds(candidate)
            if ok:
                events = candidate
            else:
                index += size
        size //= 2
    _, row = holds(events)
    return {"shrunk": True, "tried": tried, "events": events, "row": row}


def machine(driver_path: Path, mode: str, max_examples: int = 100, seed: int = 1, steps: int = 12, profile: str = DEFAULT_PROFILE) -> "dict | None":
    """Hypothesis drives the events as a rule-based machine over the port and shrinks the
    sequence of a broken invariant itself: the smallest sequence it found is returned with the
    rows of the run. Needs the `hypothesis` package; None without it. Under a profile whose mode
    has a `way` (SeedSigner), every example begins with the way: the rules run on the screen it reaches."""
    try:
        from hypothesis import HealthCheck, settings
        from hypothesis import strategies as st
        from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test
    except ImportError:
        return None
    driver = TouchDriver(driver_path, profile=profile)
    geometry = probe(driver, mode) or {}
    keys = sorted({r[4] for r in geometry.get("keys", []) if r[4]})
    buttons = sorted({r[4] for r in geometry.get("buttons", []) if r[4]})
    last = {"events": None, "invariants": None, "examples": 0}
    boot = {**boot_of(driver.modes[mode]), "wallet": WALLET, "clock_ns": 0}
    way = list(geometry.get("way") or [])

    class Keyboard(RuleBasedStateMachine):
        """The rules append to `self.events` themselves: a rule's `target=self.x` is for several
        bundled variables and asks for the class body's `self` sentinel, which a class defined
        inside a function does not get (NameError, hypothesis 6.130.5)."""

        def __init__(self):
            super().__init__()
            self.events = []

        @rule(key=st.sampled_from(keys) if keys else st.nothing(), at=st.sampled_from(AT))
        def press_key(self, key, at):
            self.events.append({"t": "down", "key": key, "at": at})

        @rule(button=st.sampled_from(buttons) if buttons else st.nothing(), at=st.sampled_from(AT))
        def press_button(self, button, at):
            self.events.append({"t": "down", "button": button, "at": at})

        @rule(x=st.integers(-10, 1000), y=st.integers(-10, 1000))
        def press_point(self, x, y):
            self.events.append({"t": "down", "x": x, "y": y})

        @rule()
        def lift(self):
            self.events.append({"t": "up"})

        @rule()
        def poll(self):
            self.events.append({"t": "poll"})

        @rule(ns=st.sampled_from(CLOCKS))
        def clock(self, ns):
            self.events.append({"t": "clock", "ns": ns})

        @rule(line=st.sampled_from(HOSTS))
        def host(self, line):
            self.events.append({"t": "host", "line": line})

        @rule()
        def reset(self):
            self.events.append({"t": "reset"})

        @invariant()
        def the_port_keeps_its_properties(self):
            last["examples"] += 1
            row = check(driver, [{"id": "machine", "mode": mode, "profile": profile, "boot": boot, "events": way + list(self.events)}], profile=profile)[0]
            if row["invariants"]:
                # recorded before the raise: the last write is the smallest sequence Hypothesis found
                last["events"], last["invariants"] = list(self.events), row["invariants"]
                raise AssertionError("the port broke %s" % row["invariants"])

    try:
        run_state_machine_as_test(Keyboard, settings=settings(
            max_examples=max_examples, deadline=None, database=None, stateful_step_count=steps, derandomize=False,
            suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large, HealthCheck.filter_too_much, HealthCheck.large_base_example]))
        broke = False
    except AssertionError:
        broke = True
    finally:
        driver.stop()
    return {"mode": mode, "profile": profile, "max_examples": max_examples, "steps": steps, "invariant_checks": last["examples"],
            "broke": broke, "events": last["events"], "invariants": last["invariants"]}


def read_jsonl(path: Path) -> list:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def cases_of_rows(rows: list) -> list:
    """The cases of rows (a run's, or the corpus's `replay`), as `check` takes them."""
    out = []
    for row in rows:
        case = row.get("case") if "kind" in row else row
        if not isinstance(case, dict) or "events" not in case:
            continue
        mode = row.get("mode") or case.get("mode") or case.get("boot", {}).get("state")
        out.append({"id": row["id"], "mode": mode, "profile": row.get("profile"), "boot": case.get("boot"), "events": case["events"]})
    return out


def tally(rows: list) -> dict:
    """The rows' verdicts as a summary counts them: a row the ledger claims is `known`
    (its `verdict` stays the comparison's, its `known` names the entry - orchestrator.run)."""
    by_verdict, by_invariant = {}, {}
    for row in rows:
        final = "known" if row.get("known") else row["verdict"]
        by_verdict[final] = by_verdict.get(final, 0) + 1
        for name in row.get("invariants") or []:
            by_invariant[name] = by_invariant.get(name, 0) + 1
    return {"cases": len(rows), "by_verdict": by_verdict, "by_invariant": by_invariant}


def main(argv=None) -> int:
    global WALLET  # --wallet names it; every boot of generate, check, shrink and machine reads it
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--driver", type=Path, default=TOUCH_DRIVER)
    parser.add_argument("--profile", choices=list(PROFILES), default=DEFAULT_PROFILE,
                        help="the frontend the cases are for: specter-diy (the model's screens; the default) or seedsigner "
                             "(the SeedSigner frontend: port-only, no legacy oracle)")
    parser.add_argument("--mode", default="pin.enter")
    parser.add_argument("--modes", default="pin.enter,input.passphrase")
    parser.add_argument("--seed", default="2026-12-31")
    parser.add_argument("--cases", type=int, default=100, help="generate")
    parser.add_argument("--max-examples", type=int, default=100, help="machine")
    parser.add_argument("--steps", type=int, default=12, help="machine: the most events of one example")
    parser.add_argument("--keep", help="shrink: the invariant the case is kept for (default: any)")
    parser.add_argument("--keep-path", help="shrink --legacy-touch: the divergence kept, as trace.<step>.<path>")
    parser.add_argument("--trials", type=int, default=SHRINK_TRIALS, help="shrink: the most trials (each a fresh boot)")
    parser.add_argument("--case", help="shrink: the case, JSON")
    parser.add_argument("--cases-file", type=Path, help="check, replay: cases of generate, or rows")
    parser.add_argument("--legacy-touch", action="store_true",
                        help="check: ask the legacy's touch oracle too (tools/differential/touch_oracle.py); "
                             "SPECTER_LEGACY_ROOT names the tree at the pin, port 8787 must be free")
    parser.add_argument("--sim-log", type=Path, help="check --legacy-touch: where the legacy simulator's output goes")
    parser.add_argument("--out", type=Path, help="the file written")
    parser.add_argument("--wallet", choices=["vector", "real"], default=WALLET,
                        help="generate, check, shrink, machine: the wallet behind the model's Crypto seam — the recorded "
                             "answers (vector), or the real one with a key made from the case id (real; real_wallet.md)")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("command", choices=["probe", "generate", "check", "shrink", "machine", "replay"])
    args = parser.parse_args(argv)
    WALLET = args.wallet
    if args.command == "probe":
        driver = TouchDriver(args.driver, profile=args.profile)
        try:
            said = probe(driver, args.mode)
        finally:
            driver.stop()
        if isinstance(said, dict):
            said["profile"] = args.profile
        if "unreachable" in said:
            raise SystemExit("touch.py probe %s: the device would not boot: %s" % (args.mode, json.dumps(said)[:400]))
    elif args.command == "generate":
        cases = generate(args.seed, args.cases, args.modes.split(","), profile=args.profile, driver_path=args.driver)
        if args.out:
            args.out.write_text("".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8")
        said = {"cases": len(cases), "modes": args.modes, "seed": args.seed, "profile": args.profile, "wallet": WALLET, "out": str(args.out) if args.out else "-"}
    elif args.command in ("check", "replay"):
        if not args.cases_file:
            raise SystemExit("touch.py %s: --cases-file" % args.command)
        if args.legacy_touch and not PROFILES[args.profile]["legacy"]:
            raise SystemExit("touch.py check: --legacy-touch is refused under --profile %s: no legacy oracle exists for the "
                             "SeedSigner frontend (its screens are not the legacy firmware's)" % args.profile)
        rows_in = read_jsonl(args.cases_file)
        cases = cases_of_rows(rows_in) if args.command == "replay" or "kind" in (rows_in[0] if rows_in else {}) else rows_in
        driver = TouchDriver(args.driver, profile=args.profile)
        legacy_touch = None
        try:
            if args.legacy_touch:
                import touch_oracle
                legacy_touch = touch_oracle.LegacyTouch(log_path=args.sim_log)
                legacy_touch.start()
            rows = check(driver, cases, legacy_touch, profile=args.profile)
        finally:
            driver.stop()
            if legacy_touch is not None:
                legacy_touch.stop()
        body = "".join(json.dumps(row) + "\n" for row in rows)
        if args.out:
            args.out.write_text(body, encoding="utf-8")
        said = tally(rows)
        said["out"] = str(args.out) if args.out else "-"
        said["profile"] = args.profile
        said["invariants"] = {"judged": [name for name in ALL_INVARIANTS if name not in NOT_JUDGED.get(args.profile, {})],
                              "not_judged": NOT_JUDGED.get(args.profile, {})}
        if args.legacy_touch:
            said["legacy_touch"] = "wired" if legacy_touch.hello else (legacy_touch.gap or "not started")
            said["world"] = _world_tally(rows)
        said["wallet"] = WALLET
    elif args.command == "shrink":
        if not args.case:
            raise SystemExit("touch.py shrink: --case")
        case = json.loads(args.case)
        if case.get("profile") not in (None, args.profile):
            raise SystemExit("touch.py shrink: the case is of the %s profile and --profile says %s" % (case.get("profile"), args.profile))
        driver = TouchDriver(args.driver, profile=args.profile)
        legacy_touch = None
        if args.keep_path and not args.legacy_touch:
            raise SystemExit("touch.py shrink --keep-path needs --legacy-touch: the divergence is the legacy's answer")
        try:
            if args.legacy_touch:
                import touch_oracle
                legacy_touch = touch_oracle.LegacyTouch(log_path=args.sim_log)
                legacy_touch.start()
            said = shrink(driver, case, args.keep, args.trials, legacy_touch, args.keep_path)
        finally:
            driver.stop()
            if legacy_touch is not None:
                legacy_touch.stop()
        if args.out and "row" in said:
            # the whole shrink output: the shape robot_regress.py reads (`shrunk`, `tried`, `events`, `row`)
            args.out.write_text(json.dumps(said, default=str) + "\n", encoding="utf-8")
        held = said.get("row") or {}
        said = {k: v for k, v in said.items() if k != "row"}
        said["invariants"] = held.get("invariants")
        said["divergence"] = held.get("divergence")
        said["verdict"] = held.get("verdict")
        said["profile"] = args.profile
    else:
        said = machine(args.driver, args.mode, args.max_examples, int(args.seed), args.steps, profile=args.profile)
        if said is None:
            raise SystemExit("hypothesis is not installed: python3-hypothesis (Debian) or pip install hypothesis")
    if not args.quiet:
        print(json.dumps(said, indent=1, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
