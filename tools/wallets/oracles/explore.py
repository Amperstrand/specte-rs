#!/usr/bin/env python3
"""Explores an oracle (or any process that speaks the console protocol) by journeys.

The oracle is the real upstream wallet, run one journey a process (``tools/wallets/oracles/``;
the protocol is in the README beside it). The explorer never resets a device it cannot reset:
to try the inputs a state offers, it replays the journey that reached the state and sends one
more command. A state is what the device shows when it waits for an input (the projection of
its ``screen`` object), so a journey is the shortest sequence of inputs that brings the device
there, and every edge is one input tried from a state it was led to by its shortest journey.

What comes out (``--out DIR``, never committed):

- ``graph.json``: the states (key, depth, what is on the screen, the symbol of the upstream
  that waited for the input) and the edges (the input, what came of it: ``ok``, ``refused``,
  ``ended``, ``closed``, ``timeout``, ``crash``, ``drift``; the error text; the state reached);
- ``journeys.jsonl``: for every state its shortest journey (the setup and the inputs) and the
  keys of the observations along it;
- ``summary.json``: the counts, the time, the budgets that stopped the run;
- ``report.md``: the same, to read.

Every shortest journey is replayed once more (``--verify``): a state is ``verified`` when the
two recordings agree at every step, and ``drift`` otherwise (the upstream is not deterministic
under the oracle, or the oracle's masking changed what it shows).

The options come first and ``--cmd`` last: what follows it is the command line of the oracle,
and the explorer appends nothing to it.

    explore.py --out build/wallets/krux/explore --jobs 4 --depth 12 --budget 1800 --verify \\
              --setup 'login=[{"cmd":"button","value":"PRESS"},{"cmd":"button","value":"PRESS"}]' \\
              --keys PRESS,KEY1,KEY2 --cmd <oracle> regtest --frontend=krux --krux <checkout>

A state is keyed on ``(screen, title, note, message, controls, popup)`` of its observation,
as the cards of the engine key one.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import select
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KEYS = ("screen", "title", "note", "message")
OUTCOMES = ("ok", "refused", "ended", "closed", "timeout", "crash", "drift")


# ----------------------------------------------------------------------------- the console
class Console:
    """One oracle process on the console protocol: a command in, events out until the ack."""

    def __init__(self, cmd: list[str], timeout: float = 60.0, env: dict | None = None, stderr=None):
        self.cmd, self.timeout = [str(c) for c in cmd], timeout
        self.env = {**os.environ, **(env or {})}
        self.stderr = stderr if stderr is not None else subprocess.DEVNULL
        self.proc: subprocess.Popen | None = None
        self._buf = b""
        self._eof = False

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> dict:
        """The first screen."""
        self.close()
        self.proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr, bufsize=0, env=self.env)
        self._buf, self._eof = b"", False
        ev = self._read_until(lambda e: e.get("event") in ("screen", "ack", "error"))
        if ev is None or ev.get("event") != "screen":
            self.close()
            raise EOFError(f"the oracle did not show a first screen ({ev})")
        return ev

    def send(self, cmd: dict) -> None:
        assert self.proc and self.proc.stdin
        self.proc.stdin.write(json.dumps(cmd, ensure_ascii=False).encode() + b"\n")
        self.proc.stdin.flush()

    def read_until_ack(self) -> tuple[list[dict], dict | None, dict | None]:
        """The screens shown, the ack (None when none came), the error event (None when none)."""
        screens, err, deadline = [], None, time.monotonic() + self.timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return screens, None, err
            ev = self._next_event(left)
            if ev is None:
                return screens, None, err
            kind = ev.get("event")
            if kind == "screen":
                screens.append(ev)
            elif kind == "ack":
                return screens, ev, err
            elif kind == "error":
                err = ev

    def step(self, cmd: dict) -> dict:
        """One command: ``{"cmd", "outcome", "obs", "error"}`` (the outcome is one of OUTCOMES)."""
        if not self.alive:
            return {"cmd": cmd, "outcome": "closed", "obs": None, "error": "the oracle is not running"}
        self.send(cmd)
        screens, ack, err = self.read_until_ack()
        if ack is None:
            if err is not None:
                outcome, error = "crash", str(err.get("error") or "the application ended")
            elif self.alive and not self._eof:
                outcome, error = "timeout", f"no acknowledgement in {self.timeout:g} s"
            else:
                outcome, error = "closed", "the oracle closed its console before the ack"
            self.close()
            return {"cmd": cmd, "outcome": outcome, "obs": screens[-1] if screens else None, "error": error}
        last = screens[-1] if screens else None
        if not ack.get("ok"):
            # a refusal leaves the device where it was; an application that died does not
            outcome = "crash" if err is not None else "refused"
            if outcome == "crash":
                self.close()
            return {"cmd": cmd, "outcome": outcome, "obs": last, "error": str(ack.get("error") or "refused")}
        # an oracle that ended its run answers, then exits: its console is at its end right after
        ended = self._ended_now()
        if ended:
            self.close()
        return {"cmd": cmd, "outcome": "ended" if ended else "ok", "obs": last, "error": None}

    def _ended_now(self) -> bool:
        """True when the process is over or its stdout is at its end, without waiting."""
        if self.proc.poll() is not None:
            return True
        if self._eof:
            return True
        try:
            ready, _, _ = select.select([self.proc.stdout], [], [], 0.02)
        except (ValueError, OSError):
            return True
        if not ready:
            return False
        chunk = os.read(self.proc.stdout.fileno(), 65536)
        if not chunk:
            self._eof = True
            return True
        self._buf += chunk
        return False

    def _next_event(self, timeout: float) -> dict | None:
        """The next JSON event; a line that is not one is skipped. None on EOF or timeout."""
        deadline = time.monotonic() + timeout
        while True:
            if b"\n" in self._buf:
                line, self._buf = self._buf.split(b"\n", 1)
                line = line.strip()
                if not line.startswith(b"{"):
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                return ev if isinstance(ev, dict) else None
            if self._eof or self.proc is None:
                return None
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.proc.stdout], [], [], left)
            if not ready:
                return None
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                self._eof = True
            self._buf += chunk

    def _read_until(self, want) -> dict | None:
        deadline = time.monotonic() + self.timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            ev = self._next_event(left)
            if ev is None:
                return None
            if want(ev):
                return ev

    def close(self) -> None:
        if self.proc is None:
            return
        proc, self.proc = self.proc, None
        try:
            for pipe in (proc.stdin, proc.stdout):
                if pipe is not None:
                    pipe.close()      # closing stdin is how the oracle is told it is over
            if proc.poll() is None:
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass
        for pipe in (proc.stdout, proc.stderr):
            try:
                if pipe is not None:
                    pipe.close()
            except Exception:  # noqa: BLE001
                pass


# ----------------------------------------------------------------------------- states
def controls_of(obs: dict) -> list[str]:
    out = []
    for b in obs.get("buttons") or []:
        if not isinstance(b, dict) or b.get("key") or b.get("ina"):
            continue
        t = b.get("text")
        if isinstance(t, str) and t and t not in out:
            out.append(t)
    return out


def key_of(obs: dict) -> str:
    """What a state is keyed on: the projection of the screen object."""
    return json.dumps([obs.get(k) for k in KEYS] + [controls_of(obs)], ensure_ascii=False)


def brief(obs: dict | None) -> dict:
    """The observation as the graph keeps it: what is on the screen, without the draw record."""
    if not obs:
        return {}
    keep = ("frontend", "screen", "legacy_class", "template", "state", "title", "note", "popup", "error")
    out = {k: obs.get(k) for k in keep if obs.get(k) is not None}
    out["message"] = (obs.get("message") or "")[:400]
    out["labels"] = [t for t in (obs.get("labels") or []) if isinstance(t, str)][:60]
    out["buttons"] = controls_of(obs)
    o = obs.get("oracle")
    if isinstance(o, dict):
        out["oracle"] = {k: o.get(k) for k in ("symbol", "widget", "focus", "draws") if k in o}
    return out


def candidates(obs: dict, keys: list[str], click: bool = True) -> list[dict]:
    """The inputs a state offers: its rows by their label, then the buttons of the device."""
    out: list[dict] = [{"cmd": "click", "text": t} for t in controls_of(obs)] if click else []
    out += [{"cmd": "button", "value": k} for k in keys]
    return out


def name_of(cmd: dict) -> str:
    """A candidate's name (the explorer's, to tell its candidates apart): a hypothesis by the
    frame it names, a scan without one by the start of its frame."""
    if cmd.get("_why"):
        return f"{cmd.get('cmd')}:{cmd['_why']}"
    if cmd.get("cmd") in ("qr", "scan") and "frame" in cmd:
        return f"{cmd['cmd']}:{str(cmd.get('frame'))[:16]}"
    if cmd.get("cmd") == "click":
        return f"click:{cmd.get('text')}"
    return f"{cmd.get('cmd')}:{cmd.get('value')}"


# ----------------------------------------------------------------------------- the explorer
class Explorer:
    def __init__(self, cmd: list[str], setup: list[dict], keys: list[str], depth: int, jobs: int, budget: float,
                 timeout: float, max_states: int, max_edges: int, env: dict | None = None, extra=None, click: bool = True,
                 stderr=None, frames: dict | None = None):
        self.cmd, self.setup, self.keys = cmd, list(setup), list(keys)
        self.depth, self.jobs, self.budget, self.timeout = depth, max(1, jobs), budget, timeout
        self.max_states, self.max_edges, self.env, self.click, self.stderr = max_states, max_edges, env, click, stderr
        self.extra = extra                      # a callable(obs) -> list[cmd]: the hypotheses (hypotheses.py)
        self.frames = frames                    # the frame corpus the hypotheses name (frames.py), or None
        self.t0 = time.monotonic()
        self.lock = threading.Lock()
        self.states: dict[str, dict] = {}       # id -> state
        self.edges: list[dict] = []
        self.drift: list[dict] = []
        self.boots = 0
        self.stopped: list[str] = []

    # -- one process a journey
    def _boot(self) -> Console:
        with self.lock:
            self.boots += 1
        return Console(self.cmd, timeout=self.timeout, env=self.env, stderr=self.stderr)

    def replay(self, journey: list[dict], expect: list[str] | None = None) -> tuple[Console, dict | None, str | None, list[str], bool]:
        """Boots the oracle, runs the setup and the journey: the console, the last observation,
        the first difference from the recorded keys (None when they agree, or none were given),
        the keys seen, and whether the oracle's run was over at the end."""
        c = self._boot()
        try:
            obs = c.start()
        except (EOFError, OSError) as e:
            return c, None, f"boot: {e}", [], False
        seen = [key_of(obs)]
        for i, cmd in enumerate(self.setup + journey):
            r = c.step(cmd)
            if r["outcome"] not in ("ok", "ended") or r["obs"] is None:
                return c, r["obs"], f"step {i + 1} {name_of(cmd)}: {r['outcome']} {r['error'] or ''}".strip(), seen, False
            obs = r["obs"]
            seen.append(key_of(obs))
            if r["outcome"] == "ended":
                return c, obs, None if (expect is None or seen == expect) else _first_diff(seen, expect), seen, True
        drift = None if expect is None or seen == expect else _first_diff(seen, expect)
        return c, obs, drift, seen, not c.alive

    def _record(self, obs: dict, depth: int, via: dict | None, seen: list[str], journey: list[dict]) -> str:
        k = key_of(obs)
        sid = hashlib.sha1(k.encode()).hexdigest()[:16]
        with self.lock:
            st = self.states.get(sid)
            if st is None:
                st = self.states[sid] = {"id": sid, "key": k, "depth": depth, "obs": brief(obs), "raw": obs, "journey": journey,
                                         "keys": seen, "expanded": False, "via": via}
            elif depth < st["depth"]:
                st.update(depth=depth, journey=journey, keys=seen, via=via, expanded=False)
        return sid

    def _extra(self, st: dict) -> list[dict]:
        """The hypotheses at a state: ``extra(obs)``, or ``extra(obs, state)`` when the hook
        wants the state too (it sets ``takes_state``: the kind of a scan is in its journey)."""
        if not self.extra:
            return []
        if not getattr(self.extra, "takes_state", False):
            return list(self.extra(st["raw"]))
        # the hook reads the kind of a scan in the inputs that led to it: the setup too, when it opened it
        return list(self.extra(st["raw"], {**st, "journey": self.setup + list(st["journey"])}))

    def expand(self, sid: str) -> list[dict]:
        """Tries every input the state offers; each from a fresh replay of its journey."""
        st = self.states[sid]
        out: list[dict] = []
        base = list(st["journey"])
        cands, seen_c = [], set()
        for c_ in candidates(st["raw"], self.keys, self.click) + self._extra(st):
            if name_of(c_) not in seen_c:
                seen_c.add(name_of(c_))
                # a hypothesis names itself in `_why`: the name goes on the edge, never to the oracle
                cands.append(({k: v for k, v in c_.items() if not k.startswith("_")}, c_.get("_why")))
        c, obs, drift, _, over = self.replay(base, st["keys"])
        if drift is not None or obs is None:
            c.close()
            what = drift or "the journey no longer reaches the state"
            with self.lock:
                self.drift.append({"state": sid, "what": what})
                st["expanded"], st["drift"] = True, what
                self.edges.append({"from": sid, "input": None, "outcome": "drift", "to": None, "error": what})
            return []
        if over:
            c.close()
            st["expanded"], st["terminal"] = True, True
            return []
        for i, (cmd, why) in enumerate(cands):
            if self.over():
                break
            if i:
                c.close()
                c, obs, drift, _, over = self.replay(base, st["keys"])
                if drift is not None or obs is None or over:
                    c.close()
                    what = drift or ("the oracle's run was over" if over else "the journey no longer reaches the state")
                    with self.lock:
                        self.drift.append({"state": sid, "what": what, "before": name_of(cmd)})
                    out.append({"from": sid, "input": cmd, "outcome": "drift", "to": None, "error": what})
                    break
            r = c.step(cmd)
            edge = {"from": sid, "input": cmd, "outcome": r["outcome"], "to": None, "error": r.get("error")}
            if why:
                edge["why"] = why
            if r["outcome"] in ("ok", "ended") and r["obs"] is not None:
                edge["to"] = self._record(r["obs"], st["depth"] + 1, {"from": sid, "input": cmd}, st["keys"] + [key_of(r["obs"])], base + [cmd])
            out.append(edge)
        c.close()
        with self.lock:
            self.edges.extend(out)
            st["expanded"] = True
        return out

    def over(self) -> bool:
        if self.stopped:
            return True
        if time.monotonic() - self.t0 > self.budget:
            self.stopped.append("budget")
        if len(self.states) > self.max_states:
            self.stopped.append("max-states")
        if len(self.edges) > self.max_edges:
            self.stopped.append("max-edges")
        return bool(self.stopped)

    def run(self) -> dict:
        """Level by level: every state of a depth is expanded before any of the next."""
        c, obs, err, seen, _ = self.replay([])
        c.close()
        if obs is None:
            raise SystemExit(f"the oracle did not start: {err}")
        self._record(obs, 0, None, seen, [])
        with ThreadPoolExecutor(max_workers=self.jobs) as pool:
            for depth in range(self.depth):
                if self.over():
                    break
                todo = [s for s, st in self.states.items() if not st["expanded"] and st["depth"] == depth]
                if not todo:
                    break
                list(pool.map(self.expand, todo))
        return self.summary()

    def verify(self) -> None:
        """Every state's shortest journey, a second time."""

        def one(sid: str) -> None:
            st = self.states[sid]
            c, _, drift, _, _ = self.replay(st["journey"], st["keys"])
            c.close()
            st["verified"] = drift is None
            if drift is not None:
                st["drift"] = drift

        with ThreadPoolExecutor(max_workers=self.jobs) as pool:
            list(pool.map(one, list(self.states)))

    def summary(self) -> dict:
        by = {o: 0 for o in OUTCOMES}
        for e in self.edges:
            by[e["outcome"]] = by.get(e["outcome"], 0) + 1
        out = {"states": len(self.states), "edges": len(self.edges), "by_outcome": by, "boots": self.boots,
               "seconds": round(time.monotonic() - self.t0, 1),
               "depth_reached": max((s["depth"] for s in self.states.values()), default=0),
               "stopped_by": list(self.stopped), "unexpanded": sum(1 for s in self.states.values() if not s["expanded"]),
               "terminal": sum(1 for s in self.states.values() if s.get("terminal")),
               # screens, not cursor states: a state symbol and its title, once (a keypad's every cursor
               # position is a state; what a user would call a screen is the pair)
               "screens": len({(s["obs"].get("state"), s["obs"].get("title")) for s in self.states.values()})}
        ver = [s.get("verified") for s in self.states.values() if "verified" in s]
        if ver:
            out["verified"] = sum(1 for v in ver if v)
            out["drift_states"] = sum(1 for v in ver if not v)
        if self.frames:
            hyp = [e for e in self.edges if e.get("why")]
            by: dict[str, dict] = {}
            for e in hyp:
                b = by.setdefault(e["why"], {o: 0 for o in OUTCOMES})
                b[e["outcome"]] += 1
            out["hypotheses"] = {"frames": len(self.frames.get("frames") or []), "sha256": self.frames.get("sha256"),
                                 "ids": [f["id"] for f in self.frames.get("frames") or []], "edges": len(hyp), "by_frame": by}
        return out

    def write(self, out: Path) -> dict:
        out.mkdir(parents=True, exist_ok=True)
        states = sorted(self.states.values(), key=lambda s: (s["depth"], s["key"]))
        graph = {"cmd": self.cmd, "setup": self.setup, "keys": self.keys,
                 "states": [{k: v for k, v in s.items() if k not in ("journey", "keys", "expanded", "raw")} for s in states],
                 **({"env": dict(self.env)} if self.env else {}),   # what the oracle's process was given besides the explorer's environment
                 "edges": self.edges, "drift": self.drift, "summary": self.summary()}
        if self.frames:   # the corpus itself is kept beside the graph; the graph carries its identity and the checks
            graph["hypotheses"] = {**{k: v for k, v in self.frames.items() if k != "frames"},
                                   "ids": [f["id"] for f in self.frames.get("frames") or []]}
            (out / "frames.json").write_text(json.dumps(self.frames, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (out / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=1), encoding="utf-8")
        with open(out / "journeys.jsonl", "w", encoding="utf-8") as f:
            for s in states:
                o = s["obs"]
                f.write(json.dumps({"id": s["id"], "depth": s["depth"], "setup": self.setup, "inputs": s["journey"],
                                    "keys": s["keys"], "verified": s.get("verified"), "title": o.get("title"),
                                    "state": o.get("state"), "symbol": (o.get("oracle") or {}).get("symbol")}, ensure_ascii=False) + "\n")
        (out / "summary.json").write_text(json.dumps(self.summary(), ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "report.md").write_text(report(self), encoding="utf-8")
        return graph["summary"]


def _first_diff(seen: list[str], expect: list[str]) -> str:
    at = next((i for i, (a, b) in enumerate(zip(seen, expect)) if a != b), min(len(seen), len(expect)))
    return f"the recording differs at step {at}"


def report(x: Explorer) -> str:
    s = x.summary()
    prefix = " ".join("%s=%s" % kv for kv in sorted(x.env.items())) + " " if x.env else ""   # the oracle's own variables, as given
    lines = [f"# Exploration of {Path(x.cmd[0]).name}", "", f"Command: `{prefix}{' '.join(x.cmd)}`", "",
             f"- states: **{s['states']}** (depth reached {s['depth_reached']}, unexpanded {s['unexpanded']}, "
             f"terminal {s['terminal']})",
             f"- screens (a state symbol and its title, once): **{s['screens']}**",
             f"- edges tried: **{s['edges']}** in {s['boots']} boots, {s['seconds']} s",
             "- by outcome: " + ", ".join(f"{k} {v}" for k, v in s["by_outcome"].items() if v)]
    if "verified" in s:
        lines.append(f"- two recordings: {s['verified']} states verified, {s['drift_states']} drift")
    if s["stopped_by"]:
        lines.append("- stopped by: " + ", ".join(s["stopped_by"]))
    lines += ["", "## States", "", "| depth | state | upstream state | title | note | controls | symbol |",
              "|---|---|---|---|---|---|---|"]
    for st in sorted(x.states.values(), key=lambda s: (s["depth"], s["key"])):
        o = st["obs"]
        lines.append(f"| {st['depth']} | `{st['id'][:8]}` | {(o.get('state') or '')[:34]} | {(o.get('title') or '')[:36]} | "
                     f"{(o.get('note') or '')[:26]} | {', '.join((o.get('buttons') or [])[:6])[:70]} | "
                     f"{(o.get('oracle') or {}).get('symbol') or ''} |")
    odd = [e for e in x.edges if e["outcome"] != "ok"]
    lines += ["", f"## Edges that are not a transition ({len(odd)})", "", "| from | input | outcome | error |", "|---|---|---|---|"]
    for e in odd[:300]:
        lines.append(f"| `{e['from'][:8]}` | {name_of(e['input']) if e.get('input') else ''} | {e['outcome']} | {(e.get('error') or '')[:90]} |")
    if x.drift:
        lines += ["", "## Drift", ""] + [f"- `{d['state'][:8]}`: {d['what']}" for d in x.drift[:50]]
    hyp = [e for e in x.edges if e.get("why")]
    if hyp:
        lines += ["", f"## Hypothesis edges ({len(hyp)})", "",
                  f"Frames: `{', '.join((x.frames.get('ids') or [])[:14])}` — sha256 `{(x.frames.get('sha256') or '')[:16]}` "
                  f"(frames.json beside this report).", "", "| frame | tried | ok | refused | other | what the oracle answered (first two) |",
                  "|---|---|---|---|---|---|"]
        seen: dict[str, list] = {}
        for e in hyp:
            seen.setdefault(e["why"], []).append(e)
        for fid, es in sorted(seen.items()):
            other = sum(1 for e in es if e["outcome"] not in ("ok", "refused"))
            errs = list(dict.fromkeys((e.get("error") or "")[:70] for e in es if e.get("error")))[:2]
            lines.append(f"| {fid} | {len(es)} | {sum(1 for e in es if e['outcome'] == 'ok')} | "
                         f"{sum(1 for e in es if e['outcome'] == 'refused')} | {other} | {'; '.join(errs)} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--setup", action="append", default=[], help="NAME=JSON list of commands run before every journey; "
                    "the name is a label (several setups are not run in one exploration)")
    p.add_argument("--keys", default="PRESS,KEY1,KEY2", help="the buttons of the device, by name")
    p.add_argument("--no-click", action="store_true", help="try the buttons only, not the rows by their label")
    p.add_argument("--depth", type=int, default=10)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--budget", type=float, default=1800.0, help="seconds before no state is expanded again")
    p.add_argument("--timeout", type=float, default=60.0, help="seconds an oracle has to answer one command")
    p.add_argument("--max-states", type=int, default=5000)
    p.add_argument("--max-edges", type=int, default=20000)
    p.add_argument("--stderr", default=None, help="a file every oracle's stderr is appended to (default: discarded)")
    p.add_argument("--verify", action="store_true", help="replay every shortest journey a second time")
    p.add_argument("--hypotheses", action="store_true",
                   help="at every open scan offer prepared frames (a PSBT for the loaded key, for another key, garbage…): "
                        "tools/wallets/oracles/hypotheses.py on the frame corpus of frames.py")
    p.add_argument("--frames", default=None,
                   help="the frame corpus as JSON; default (with --hypotheses): built once by the oracle's own interpreter "
                        "from its checkout and kept in --out/frames.json; an existing file is loaded, not rebuilt")
    p.add_argument("--frames-per-state", type=int, default=6, help="how many frames one open scan is offered (default 6)")
    p.add_argument("--env", action="append", default=[], metavar="NAME=VALUE",
                   help="a variable of the oracle's environment (repeatable): the command line of --cmd is run as it is "
                        "given, so a dependency the oracle must take from another place than its interpreter's own "
                        "site-packages goes here (Krux: PYTHONPATH=<checkout>/vendor/embit/src, the embit of its pin)")
    p.add_argument("--cmd", nargs=argparse.REMAINDER, required=True, help="the oracle's command line, last")
    a = p.parse_args()
    if not a.cmd or a.cmd[0].startswith("--"):
        p.error("--cmd needs the oracle's command line, and it is the last option")
    env = {}
    for e in a.env:
        name, sep, value = e.partition("=")
        if not sep or not name or any(ch in name for ch in " \t=") or name.startswith("-"):
            p.error("--env takes NAME=VALUE, not `%s`" % e)
        env[name] = value
    setup = []
    for s in a.setup:
        name, _, body = s.partition("=")
        try:
            cmds = json.loads(body) if body.strip() else []
        except ValueError as e:
            p.error(f"--setup {name}: {e}")
        if not isinstance(cmds, list) or not all(isinstance(c, dict) for c in cmds):
            p.error(f"--setup {name}: a JSON list of commands")
        setup += cmds
    err = open(a.stderr, "ab") if a.stderr else None
    frames, extra = None, None
    if a.hypotheses:
        import frames
        import hypotheses

        frames = frames.build(a.cmd, a.frames or os.path.join(a.out, "frames.json"))
        wallet = frames["wallet"]
        extra = hypotheses.load(wallet, frames, a.frames_per_state)
        print(json.dumps({"hypotheses": {"wallet": wallet, "frames": len(frames["frames"]), "sha256": frames["sha256"],
                                         "ids": [f["id"] for f in frames["frames"]], "per_state": a.frames_per_state,
                                         "embit": frames.get("embit")}}, ensure_ascii=False), file=sys.stderr, flush=True)
    x = Explorer(a.cmd, setup, [k for k in a.keys.split(",") if k], a.depth, a.jobs, a.budget, a.timeout, a.max_states,
                 a.max_edges, env=env or None, stderr=err, click=not a.no_click, extra=extra, frames=frames)
    x.run()
    if a.verify:
        x.verify()
    print(json.dumps(x.write(Path(a.out)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
