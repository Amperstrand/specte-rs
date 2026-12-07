#!/usr/bin/env python3
"""Reachability headroom: rows the tables define that no story reaches, and what would reach them.

Part A (the harness). A subclass of the interpreter routes three places through the tables where
the interpreter answers by itself (the digits of numeric screens; the setlabel and slip77
prompts; the signing stages, chosen by a scenario variable instead of prose guards), and the
search of explore.py runs with it. Rows reached with and without the subclass are compared.

Part B (the setup). E2 reached some rows only from setups other than a fresh device. For every
guard variable that a story setup can set (flags and the network), the search starts from a
setup that differs from the default in that one variable. The rows gained over the fresh
device are listed per setup.

Nothing of the harness is changed: the subclass lives here.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import explore  # noqa: E402
from common import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "python"))
from specter_harness.spec import DEFAULT_VARS, SpecError, eval_expr, load_spec  # noqa: E402

FRESH = {"first_boot": True, "network": "regtest", "pin_set": False}
SIGN_STAGES = {"prompt.sighash": "sighash", "prompt.already_signed": "already_signed",
               "prompt.unknown_wallet": "unknown_wallet"}
PROMPTS = ("prompt.sighash", "prompt.already_signed", "prompt.unknown_wallet", "tx.confirm")


class HeadroomModel(explore.Recording):
    """The interpreter with three places routed through the tables."""

    def act(self, action):
        if action.get("do") == "digits":
            typed = {"do": "text", "value": action.get("value", "")}
            t = self._find_transition(typed)
            if t is not None:
                self._apply_set(t.get("set"), typed, t.get("_flags", {}))
                self._enter(t["to"], t.get("_flags", {}))
                return self.trace[-1]
        return super().act(action)

    def _start_pipeline(self, name: str) -> None:
        pipe = self.spec["pipelines"][name]
        case = self.vars.get("sign_case") or "default"
        stages = []
        for st in pipe["stages"]:
            mine = SIGN_STAGES.get(st["state"])
            if mine is not None:
                ok = case == mine
            else:
                ok = st.get("when", "always") == "always" or eval_expr(st["when"], self.vars, {})
            if ok:
                stages.append(st["state"])
        self.pipeline_stages = stages
        self.state = self.pipeline_stages.pop(0) if self.pipeline_stages else "tx.confirm"
        self._emit()
        if case == "qr":
            self.pipeline_after = "alert.tx_signed"

    def _host(self, action: dict):
        request = action.get("request", "")
        prefix = request.split(" ", 1)[0]
        stepwise = prefix in ("sign", "setlabel", "slip77") or prefix.startswith(("cHNi", "UR:"))
        if action.get("stop_at_prompt") or not stepwise:
            return super()._host(action)
        snap = super()._host(dict(action, stop_at_prompt=True))
        confirm = action.get("confirm") or "Confirm"
        if prefix in ("setlabel", "slip77"):
            if self.in_host_request:
                self._answer_prompt(confirm, "Confirm", "Cancel")
            self.pending_confirm = None
            return snap
        # the signing stages, one click each, through the table
        for _ in range(8):
            if not self.in_host_request or self.state not in PROMPTS:
                break
            buttons = [b["text"] for b in self.snapshot().get("buttons") or []]
            if confirm == "Cancel":
                label = "Cancel" if "Cancel" in buttons else confirm
            else:   # the "yes" button of the stage, whatever it is called
                label = confirm if confirm in buttons else next((b for b in buttons if "Cancel" not in b), confirm)
            self.act({"do": "click", "label": label})
        if self.state == "alert.tx_signed" and (self.vars.get("sign_case") or "default") != "qr":
            self.host_result = self.spec["commands"]["sign"]["example"]["response"]   # the USB answer
            self._enter("$pop")
        self.pending_confirm = None
        return self.trace[-1]


def reached(a: dict) -> set:
    return set(explore.rows_only(a["first"]))


def run(spec: dict, variables: dict, max_states: int = 200000) -> dict:
    t0 = time.time()
    a = explore.explore(spec, dict(variables), host=True, legacy=False, max_states=max_states)
    a["seconds"] = round(time.time() - t0, 1)
    print(f"  {json.dumps({k: v for k, v in variables.items() if k not in FRESH or k != 'first_boot'})}: "
          f"{len(explore.rows_only(a['first']))} rows, {a['seconds']} s", flush=True)
    return a


def part_a(spec: dict, log) -> dict:
    out = {"runs": []}
    explore.MODEL = explore.Recording
    base = run(spec, FRESH)
    base_rows = reached(base)
    out["runs"].append({"name": "interpreter as it is", "rows": len(base_rows), "seconds": base["seconds"],
                        "dead_ends": len(base["errors"]), "stopped": base["stopped"]})
    explore.MODEL = HeadroomModel
    hr_rows = set(base_rows)
    hr_errors: dict = {}
    for case in ("default", "sighash", "already_signed", "unknown_wallet", "qr"):
        a = run(spec, dict(FRESH, sign_case=case))
        rows = reached(a)
        hr_rows |= rows
        for k, e in a["errors"].items():
            hr_errors.setdefault(k, e)
        out["runs"].append({"name": f"tables consulted, sign case {case}", "rows": len(rows),
                            "new": sorted(rows - base_rows), "seconds": a["seconds"],
                            "dead_ends": len(a["errors"]), "stopped": a["stopped"]})
    explore.MODEL = explore.Recording
    new_err = {k: v for k, v in hr_errors.items() if k not in base["errors"]}
    out["gained"] = sorted(hr_rows - base_rows)
    out["lost"] = sorted(base_rows - hr_rows)
    out["new_dead_ends"] = [{"state": e["state"], "action": e["action"], "error": e["error"]} for e in new_err.values()]
    return out


def candidates(spec: dict) -> list:
    """Setups that differ from the default in one guard variable."""
    names = set()
    for a in explore.guard_atoms(spec):
        if a[0] == "var":
            names.add(a[1])
        elif a[0] in explore.CMPS and a[1] == ["var", "network"]:
            names.add("network")
    out = []
    for n in sorted(names):
        if n in ("pin", "test_mnemonic", "first_boot", "network"):
            continue
        d = DEFAULT_VARS.get(n)
        if isinstance(d, bool):
            out.append((n, not d))
        elif isinstance(d, str) and d == "":
            out.append((n, "x"))
    out += [("network", net) for net in ("liquidv1", "liquidtestnet", "elementsregtest")]
    out += [("first_boot", False), ("pin_set", True)]
    return out


def part_b(spec: dict, log, max_states: int) -> dict:
    explore.MODEL = explore.Recording
    base = run(spec, FRESH, max_states=max_states)
    base_rows = reached(base)
    out = {"base_rows": len(base_rows), "base_seconds": base["seconds"], "setups": []}
    union = set(base_rows)
    for name, value in candidates(spec):
        a = run(spec, dict(FRESH, **{name: value}), max_states=max_states)
        rows = reached(a)
        union |= rows
        out["setups"].append({"variable": name, "value": value, "rows": len(rows),
                              "new": sorted(rows - base_rows), "lost": sorted(base_rows - rows),
                              "seconds": a["seconds"]})
    out["union_rows"] = len(union)
    out["union_new"] = sorted(union - base_rows)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="ab", help="a, b or ab")
    ap.add_argument("--json")
    ap.add_argument("--max-states", type=int, default=40000, help="search limit of part b")
    args = ap.parse_args()
    spec = load_spec()
    rows = spec["transitions"]

    def lab(i: int) -> str:
        t = rows[i]
        return f"{Path(t['file']).stem}:{i} {t['from']} {json.dumps(t.get('arg'))[:34]} -> {t.get('to')}"

    def log(msg: str) -> None:
        print(msg, flush=True)

    result = {}
    if "a" in args.part:
        t0 = time.time()
        a = part_a(spec, log)
        result["a"] = a
        print(f"\npart A: {round(time.time() - t0, 1)} s")
        for r in a["runs"]:
            print(f"  {r['name']:<42} rows {r['rows']:>4}  dead ends {r['dead_ends']:>3}  {r['seconds']:>6} s")
        print(f"  gained with the tables consulted: {len(a['gained'])}")
        for i in a["gained"]:
            print(f"    {lab(i)}")
        print(f"  lost: {len(a['lost'])}")
        for i in a["lost"]:
            print(f"    {lab(i)}")
        print(f"  dead ends that appear only once the table is asked: {len(a['new_dead_ends'])}")
        for e in a["new_dead_ends"]:
            act = e["action"]
            what = act.get("label") or act.get("value") or act.get("request", "")
            print(f"    {e['state']}: {str(what)[:40]!r}: {e['error'][:110]}")
    if "b" in args.part:
        b = part_b(spec, log, args.max_states)
        result["b"] = b
        print(f"\npart B: fresh device reaches {b['base_rows']} rows in {b['base_seconds']} s")
        for s in sorted(b["setups"], key=lambda s: (-len(s["new"]), s["variable"])):
            if s["new"] or s["lost"]:
                print(f"  {s['variable']} = {s['value']!r:<16} rows {s['rows']:>4}  new {len(s['new'])}  lost {len(s['lost'])}  {s['seconds']} s")
        print(f"  union of one-variable setups: {b['union_rows']} rows, {len(b['union_new'])} more than a fresh device")
        for i in b["union_new"]:
            who = [f"{s['variable']}={s['value']!r}" for s in b["setups"] if i in s["new"]]
            print(f"    {lab(i)}   <- {', '.join(who[:3])}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
