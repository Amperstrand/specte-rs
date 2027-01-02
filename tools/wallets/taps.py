"""The cards and the taps of the three wallets.

A **card** says what is the wallet's: how two screens are told apart, what a user can do on a
screen and what the engine tries first, which control is Back or terminal, which screens are
error paths, and which records of the catalogue a screen shows. A **tap** is an executor behind
``reset(setup)`` and ``act(action)``: the loopback of the Rust device over its console (one JSON
line in, events out until the acknowledgement), the Python spec model (Specter-DIY, with no
process at all), or a recording (a trace of actions and observations: the committed corpus, or
what a run wrote).

The setups are the deterministic initializations: a named list of actions played after the boot
that puts the device in a known state (``home`` of Krux: the disclaimer acknowledged twice, then
the mnemonic of the tests read by the console's shortcut).
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalogue  # noqa: E402
from engine import Action, Card, Obs, Tap, TapError, norm_label  # noqa: E402

ROOT = catalogue.ROOT
PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
MASK = re.compile(r"\b[A-Za-z0-9]{20,}\b")   # an xpub, an address, a signature: not an identity


def mask(text: str | None) -> str | None:
    return MASK.sub("<key>", text) if isinstance(text, str) else text


def _buttons_text(buttons: list) -> list[dict]:
    out = []
    for b in buttons or []:
        out.append({"text": b} if isinstance(b, str) else dict(b))
    return out


# =========================================================================== cards
class SpecterCard(Card):
    """Specter-DIY: a touch panel; a click is a button by its text; a PIN keypad; the on-screen
    keyboards are driven whole (a text, the digits, the mnemonic)."""
    wallet = "specter-diy"
    never = ()
    pin_screens = ("PINScreen", "PinScreen", "pin")
    recover_screens = ("RecoverMnemonicScreen", "RecoverMnemonic", "mnemonic_recover")
    new_mnemonic_screens = ("NewMnemonicScreen", "NewMnemonic", "mnemonic_new")
    key_screens = ("InputScreen", "TextInput", "text_input")

    def __init__(self, cat: dict | None = None, setup_vars: dict | None = None, legacy_map: dict | None = None,
                 stories: list[dict] | None = None):
        super().__init__(cat)
        self.setup_vars = setup_vars or {}
        # the setups of the committed stories, each a deterministic initialization of the spec
        # model (a boot state and its variables): the seeds of the exploration
        self.state_setups: dict[str, tuple[str, dict]] = {}
        self.setup_table: dict[str, dict] = {}
        if stories is None:
            stories = [st for f in sorted((ROOT / "spec" / "stories").glob("*.json"))
                       for st in json.loads(f.read_text(encoding="utf-8")).get("stories", [])]
        seen: dict[str, str] = {}
        for st in stories:
            su = st.get("setup") or {}
            state, variables = su.get("state") or "boot", {k: v for k, v in (su.get("vars") or {}).items()}
            key = json.dumps([state, sorted(variables.items())], sort_keys=True)
            if key not in seen:
                name = f"setup:{len(seen)}"
                seen[key] = name
                self.state_setups[name] = (state, variables)
                self.setup_table[name] = {"state": state, "vars": variables, "stories": []}
            self.setup_table[seen[key]]["stories"].append(st.get("id"))
        # the states of the spec that stand for each GUI call site (spec/legacy-map.json): the
        # join of a screen of the spec model to the catalogue of the upstream
        self._views_of_state: dict[str, list[str]] = {}
        for row in (legacy_map or {}).get("screens", {}).get("rows", []):
            vid = f"view:{row.get('file')}#{row.get('line')}"
            for state in row.get("states") or []:
                self._views_of_state.setdefault(state, []).append(vid)

    def recognizes(self, obs: Obs) -> list[str]:
        state = obs.raw.get("state") if isinstance(obs.raw, dict) else None
        if state and self._views_of_state.get(state):
            return list(self._views_of_state[state])
        return super().recognizes(obs)

    @property
    def setups(self) -> dict[str, list[Action]]:
        return {"boot": [], "menu": [Action("pin", self.pin), Action("pin", self.pin)]}

    def key(self, obs: Obs) -> str:
        return json.dumps([obs.screen, obs.popup, mask(obs.title), mask(obs.note), obs.controls()], ensure_ascii=False)

    def candidates(self, obs: Obs) -> list[tuple[int, Action]]:
        s = obs.screen or ""
        if any(p in s for p in self.pin_screens):
            return [(1, Action("pin", self.wrong_pin)), (2, Action("pin", self.pin))]
        out: list[tuple[int, Action]] = []
        if any(p in s for p in self.recover_screens):
            out.append((2, Action("mnemonic", PHRASE)))
        keys = [b for b in obs.buttons if b.get("key") and b.get("text")]
        if keys:
            digits = sum(1 for k in keys if str(k.get("text", "")) in "0123456789") >= 8
            letters = any(any(c.isalpha() for c in str(k.get("text", ""))) and len(str(k.get("text", ""))) == 1 for k in keys)
            if digits and not letters:
                out.append((2, Action("digits", "1")))
            elif letters:
                out.append((2, Action("text", "crawl")))
            for k in keys:
                name = str(k["text"]).split(" ", 1)[-1].strip()      # "<glyph> Done" -> "Done"
                if name and not name.isdigit() and len(name) > 1:
                    action = Action("key", f"<{name.upper()}>")
                    out.append((3 if norm_label(name) in self.back_words else 2, action))
        out += [(cls, a) for cls, a in super().candidates(obs)]
        return out


class SeedSignerCard(Card):
    """SeedSigner: a joystick (UP, DOWN, LEFT, RIGHT, PRESS) and three buttons beside it; a list
    of options with a focus (``note`` says ``focus=N``); a tap on the panel chooses an option."""
    wallet = "seedsigner"
    back_words = ("back",)
    never = ()
    terminal_words = ("power off", "restart", "shutdown", "reboot")

    @property
    def setups(self) -> dict[str, list[Action]]:
        return {"home": []}

    def key(self, obs: Obs) -> str:
        return json.dumps([obs.screen, obs.title, obs.note, obs.message, obs.controls()], ensure_ascii=False)

    def candidates(self, obs: Obs) -> list[tuple[int, Action]]:
        out = [(2, Action("button", "PRESS")), (3, Action("button", "DOWN")), (3, Action("button", "UP"))]
        out += [(cls, a) for cls, a in super().candidates(obs) if a.label not in (None, "")]
        for k in ("LEFT", "RIGHT", "KEY1", "KEY2", "KEY3"):
            out.append((3, Action("button", k)))
        return out


class KruxCard(Card):
    """Krux on the Amigo: three buttons (PRESS selects, KEY1 and KEY2 move the focus) and a touch
    panel; a menu is a list with a focus (``note`` says ``focus=N``)."""
    wallet = "krux"
    back_words = ("back",)
    never = ()
    terminal_words = ("shutdown", "reboot", "restart", "power off")

    def __init__(self, cat: dict | None = None, phrase: str = PHRASE):
        super().__init__(cat)
        self.phrase = phrase

    @property
    def setups(self) -> dict[str, list[Action]]:
        # the disclaimer: the first press wakes the buttons, the second acknowledges (tests/krux)
        return {"disclaimer": [], "login": [Action("button", "PRESS"), Action("button", "PRESS")],
                "home": [Action("button", "PRESS"), Action("button", "PRESS"), Action("mnemonic", self.phrase)]}

    def key(self, obs: Obs) -> str:
        return json.dumps([obs.screen, mask(obs.title), obs.note, mask(obs.message), obs.controls()], ensure_ascii=False)

    def candidates(self, obs: Obs) -> list[tuple[int, Action]]:
        out = [(2, Action("button", "PRESS"))]
        out += [(cls, a) for cls, a in super().candidates(obs)]
        for k in ("KEY1", "KEY2", "KEY3", "LONG_A", "LONG_B", "LONG_C"):
            out.append((3, Action("button", k)))
        return out


CARDS = {"specter-diy": SpecterCard, "seedsigner": SeedSignerCard, "krux": KruxCard}


def card_for(wallet: str, load: bool = True, **kw) -> Card:
    cat, extra = None, {}
    path = catalogue.catalogue_path(wallet)
    if load and path.exists():
        cat = json.loads(path.read_text(encoding="utf-8"))
    if wallet == "specter-diy":
        legacy_map = ROOT / "spec" / "legacy-map.json"
        if legacy_map.exists():
            extra["legacy_map"] = json.loads(legacy_map.read_text(encoding="utf-8"))
    return CARDS[wallet](cat, **{**extra, **kw})


# =========================================================================== taps
class ProcessTap(Tap):
    """The loopback of ``specte-device`` over its console: a line in, events out until the ``ack``.

    The output is read by a thread of its own into a queue, so that every wait honours the
    deadline: a loopback that falls silent ends the run with a ``TapError``, it does not hang it.
    ``close()`` ends the process; ``run.py`` calls it in a ``finally``.
    """

    def __init__(self, cmd: list[str], card: Card, timeout: float = 60.0, env: dict | None = None):
        self.cmd, self.card, self.timeout = cmd, card, timeout
        self.env = {**os.environ, **(env or {})}
        self.wallet = card.wallet
        self._proc: subprocess.Popen | None = None
        self._lines: queue.Queue = queue.Queue()
        self.boot_observations: list[Obs] = []

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _pump(self, proc: subprocess.Popen) -> None:
        try:
            for raw in proc.stdout:          # ends when the pipe closes
                self._lines.put(raw)
        except Exception:  # noqa: BLE001
            pass
        self._lines.put(None)

    def _start(self) -> Obs:
        self.close()
        self._lines = queue.Queue()
        self._proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      text=True, bufsize=1, env=self.env)
        threading.Thread(target=self._pump, args=(self._proc,), daemon=True).start()
        first = self._event(lambda ev: ev.get("event") == "screen", self.timeout, "no first screen")
        return Obs.from_event(first)

    def _event(self, want, timeout: float, what: str) -> dict | None:
        """The next event ``want`` takes, before the deadline; None at the deadline."""
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                raw = self._lines.get(timeout=left)
            except queue.Empty:
                return None
            if raw is None:
                self._proc = None if not self.alive else self._proc
                raise TapError(f"the loopback closed its console ({what})")
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                ev = json.loads(raw)
            except ValueError:
                raise TapError(f"a line of the console that is not JSON: {raw[:80]}") from None
            if want(ev):
                return ev

    def reset(self, setup: str | None = None) -> Obs:
        obs = self._start()
        self.boot_observations = [obs]
        for action in self.card.setups.get(setup or "", []):
            obs = self.act(action)
            self.boot_observations.append(obs)
        return obs

    def _say(self, action_line: str) -> tuple[dict | None, dict | None]:
        """Write a line; collect the events until its acknowledgement: (the last screen, the ack)."""
        if not self.alive or self._proc is None or self._proc.stdin is None:
            raise TapError("the loopback is not running")
        try:
            self._proc.stdin.write(action_line + "\n")
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            raise TapError("the loopback closed its console") from None
        last = ack = None
        deadline = time.monotonic() + self.timeout
        while ack is None:
            ev = self._event(lambda e: True, max(0.0, deadline - time.monotonic()), f"after {action_line}")
            if ev is None:
                raise TapError(f"no acknowledgement of {action_line}")
            if ev.get("event") == "screen":
                last = ev
            elif ev.get("event") == "ack":
                ack = ev
        return last, ack

    def act(self, action: Action) -> Obs:
        line = json.dumps(action.cmd(), ensure_ascii=False)
        last, ack = self._say(line)
        if not ack.get("ok"):
            raise TapError(f"refused {line}: {ack.get('error')}")
        if last is None:
            raise TapError(f"no screen after {line}")
        return Obs.from_event(last)

    def observe(self) -> Obs | None:
        last, ack = self._say(json.dumps({"cmd": "screen"}))
        return Obs.from_event(last) if last is not None and ack.get("ok") else None

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proc.kill()
            try:
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                pass


def loopback_command(wallet: str, binary: str | None = None, network: str = "regtest") -> list[str]:
    binary = binary or os.environ.get("SPECTE_LOOPBACK")
    if not binary:
        raise TapError("no loopback binary: set SPECTE_LOOPBACK to the `loopback` example built with the wallet's feature")
    return [binary, network, f"--frontend={wallet}"]


class SpecTap(Tap):
    """Specter-DIY on the Python spec model (``python/specter_harness``): no process, no cargo."""

    wallet = "specter-diy"

    def __init__(self, card: SpecterCard, spec: dict | None = None, variables: dict | None = None):
        if str(ROOT / "python") not in sys.path:
            sys.path.insert(0, str(ROOT / "python"))
        from specter_harness.spec import SpecError, SpecModel, load_spec  # noqa: E402

        self._SpecError, self._SpecModel = SpecError, SpecModel
        self.spec = spec or load_spec()
        self.card = card
        self.variables = {**card.setup_vars, **(variables or {}), "test_mnemonic": True}
        self.m = None
        self.boot_observations: list[Obs] = []

    @property
    def alive(self) -> bool:
        return self.m is not None

    def reset(self, setup: str | None = None) -> Obs:
        state, variables = getattr(self.card, "state_setups", {}).get(setup or "", ("boot", {}))
        self.m = self._SpecModel(self.spec, start=state, variables={**self.variables, **variables})
        obs = self.observe()
        self.boot_observations = [obs]
        for action in self.card.setups.get(setup or "", []):
            obs = self.act(action)
            self.boot_observations.append(obs)
        return obs

    def observe(self) -> Obs | None:
        if self.m is None:
            return None
        snap = dict(self.m.snapshot())
        snap["state"] = getattr(self.m, "state", None)
        return Obs.from_event(snap)

    def act(self, action: Action) -> Obs:
        if self.m is None:
            raise TapError("the model is not booted")
        try:
            if action.do == "pin":
                snap = self.m.act_pin(action.value)
            elif action.do == "click":
                snap = self.m.act({"do": "click", "label": action.label})
            elif action.do in ("text", "digits", "mnemonic"):
                snap = self.m.act({"do": action.do, "value": action.value})
            elif action.do == "key":
                from specter_harness.spec import SYMBOL_ALIASES
                key = SYMBOL_ALIASES.get(action.value, action.value)
                try:
                    snap = self.m.act({"do": "key", "value": key})
                except self._SpecError:
                    snap = self.m.act({"do": "click", "label": key})
            elif action.do == "host":
                snap = self.m.act({"do": "host", "request": action.value, "confirm": action.label or "Confirm", "expect": {}})
            else:
                raise TapError(f"the spec model takes no {action.do!r}")
        except self._SpecError as e:
            raise TapError(str(e)[:200]) from None
        state = getattr(self.m, "state", None)
        snap = dict(snap)
        if state and snap.get("screen") in (None, ""):
            snap["screen"] = state
        snap.setdefault("state", state)
        return Obs.from_event(snap)


class RecordingTap(Tap):
    """A trace of a recording: every step is an action and what the device showed after it (or
    nothing, when the recording has actions alone). The trace ends when its actions are spent."""

    def __init__(self, card: Card, name: str, steps: list[tuple[Action, Obs | None]], setup: str | None = None, boot: Obs | None = None,
                 origin: str = ""):
        self.card, self.name, self.steps, self.setup, self.boot_obs, self.origin = card, name, steps, setup, boot, origin
        self.wallet = card.wallet
        self.i = 0
        self._booted = False

    @property
    def alive(self) -> bool:
        return self._booted and self.i < len(self.steps)

    def reset(self, setup: str | None = None) -> Obs:
        self.i, self._booted = 0, True
        return self.boot_obs if self.boot_obs is not None else Obs()

    def act(self, action: Action) -> Obs:
        if not self.alive:
            raise TapError(f"the recording {self.name} is spent")
        expected, obs = self.steps[self.i]
        if expected.key() != action.key():
            raise TapError(f"the recording {self.name} has {expected} at step {self.i + 1}, not {action}")
        self.i += 1
        return obs if obs is not None else Obs()

    def journey(self) -> "object":
        from engine import Journey
        return Journey(self.setup, [a for a, _ in self.steps], [o for _, o in self.steps if o is not None], None, "recorded")


# ----------------------------------------------------------------------------- trace loaders
def _specter_step(st: dict) -> Action | None:
    kind = st.get("action")
    if kind == "click":
        return Action("click", label=st.get("label"))
    if kind in ("pin", "key", "digits", "mnemonic", "text"):
        return Action(kind, st.get("value"))
    if kind == "host":
        return Action("host", st.get("request"), st.get("confirm", "Confirm"))
    return None


def _obs_from_expect(exp: dict) -> Obs:
    return Obs(raw={"expect": exp}, screen=exp.get("screen"), title=exp.get("title"), note=exp.get("note"), message=exp.get("message"),
               buttons=_buttons_text(exp.get("buttons") or exp.get("buttons_exact") or []), popup=bool(exp.get("popup")))


def specter_traces(card: Card, root: Path = ROOT) -> list[RecordingTap]:
    """Every story of ``spec/stories`` as a trace: the action, and the screen the story expects."""
    out = []
    for f in sorted((root / "spec" / "stories").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        for st in data.get("stories", []):
            steps = []
            pending = None
            for raw in st.get("steps", []):
                if "action" in raw:
                    if pending is not None:
                        steps.append((pending, Obs()))
                    pending = _specter_step(raw)
                    if pending is not None and raw.get("expect") is not None:   # the step carries what it expects
                        steps.append((pending, _obs_from_expect(raw["expect"])))
                        pending = None
                elif pending is not None and raw.get("expect") is not None:
                    steps.append((pending, _obs_from_expect(raw["expect"])))
                    pending = None
            if pending is not None:
                steps.append((pending, Obs()))
            out.append(RecordingTap(card, st.get("id") or f"{f.stem}#{i}", [s for s in steps if s[0] is not None],
                                    (st.get("setup") or {}).get("state"), origin=str(f.relative_to(root))))
    return out


def seedsigner_traces(card: Card, root: Path = ROOT) -> list[RecordingTap]:
    """The stories of ``spec/seedsigner/stories`` (actions alone) and the recordings of
    ``spec/seedsigner/recorded`` (the Rust device's own screens: a view, a title, the buttons)."""
    out = []
    for f in sorted((root / "spec" / "seedsigner" / "stories").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        for i, st in enumerate(data.get("stories", [])):
            out.append(RecordingTap(card, st.get("name") or f"{f.stem}#{i}", [(Action("button", k), None) for k in st.get("keys", [])],
                                    "home" if st.get("settings") else None, origin=str(f.relative_to(root))))
    for f in sorted((root / "spec" / "seedsigner" / "recorded").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        for name, rec in data.items():
            steps, boot = [], None
            for s in rec.get("steps", []):
                obs = Obs(raw=s, screen=s.get("screen"), title=s.get("title"), note=s.get("note"), message=s.get("message"),
                          buttons=_buttons_text(s.get("buttons") or []))
                if s.get("key"):
                    steps.append((Action("button", s["key"]), obs))
                elif not steps and boot is None:
                    boot = obs          # the first entry, before any key: the screen the boot came to
            out.append(RecordingTap(card, name, steps, "home", origin=str(f.relative_to(root)), boot=boot))
    return out


def krux_traces(card: Card, root: Path = ROOT, recordings: Path | None = None) -> list[RecordingTap]:
    """The stories of ``spec/krux/stories`` (the keys of the device, actions alone) and, when a
    directory of recordings is given (what ``tools/krux/all.py`` writes), each as a trace with
    the snapshot the executor drew after every input."""
    out = []
    for f in sorted((root / "spec" / "krux" / "stories").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        for i, st in enumerate(data.get("stories", [])):
            steps = []
            for s in st.get("steps", []):
                if "k" in s:
                    steps.append((Action("button", s["k"]), None))
                elif "tap" in s:
                    steps.append((Action("tap", None, None, tuple(s["tap"])), None))
            out.append(RecordingTap(card, st.get("name") or f"{f.stem}#{i}", steps, "disclaimer" if st.get("acknowledged") is False else "login",
                                    origin=str(f.relative_to(root))))
    if recordings and recordings.is_dir():
        for f in sorted(recordings.glob("*.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            steps = []
            for s in data.get("steps", []):
                inp = s.get("input") or {}
                name = inp.get("k") or inp.get("key") or inp.get("button")
                snap = s.get("snapshot") or {}
                obs = Obs(raw=s, screen=snap.get("screen"), title=snap.get("title"), note=snap.get("note"), message=snap.get("message"),
                          buttons=_buttons_text(snap.get("buttons") or []))
                steps.append((Action("button", name) if name else Action.from_step({"do": "tap", "args": inp.get("tap", ())}), obs))
            if steps:
                out.append(RecordingTap(card, f.stem, steps, "disclaimer", origin=str(f), boot=None))
    return out


LOADERS = {"specter-diy": lambda card, root, **kw: specter_traces(card, root),
          "seedsigner": lambda card, root, **kw: seedsigner_traces(card, root),
          "krux": lambda card, root, **kw: krux_traces(card, root, recordings=kw.get("recordings"))}


def traces_for(wallet: str, card: Card | None = None, root: Path = ROOT, **kw) -> list[RecordingTap]:
    card = card or card_for(wallet)
    return LOADERS[wallet](card, root, **kw)
