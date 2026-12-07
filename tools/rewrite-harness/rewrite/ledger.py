"""Append-only JSONL ledger. Resume and A/B comparisons read only this."""

from __future__ import annotations

import fcntl
import json
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z"


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, event: dict) -> None:
        event = {"ts": _now(), **event}
        line = json.dumps(event, ensure_ascii=False, default=str)
        with open(self.path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.write(line + "\n")
            f.flush()
            fcntl.flock(f, fcntl.LOCK_UN)

    def events(self):
        if not self.path.exists():
            return
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue

    def done_units(self, label: str | None = None) -> dict[str, dict]:
        """unit -> latest 'done' verdict (optionally restricted to one label)."""
        out: dict[str, dict] = {}
        for e in self.events():
            if e.get("kind") == "verdict" and e.get("verdict") == "done":
                if label is not None and e.get("label") != label:
                    continue
                out[e["unit"]] = e
        return out

    def stuck_units(self, label: str | None = None) -> dict[str, dict]:
        """units whose LATEST verdict is stuck (optionally restricted to one label)."""
        latest: dict[str, dict] = {}
        for e in self.events():
            if e.get("kind") == "verdict":
                if label is not None and e.get("label") != label:
                    continue
                latest[e["unit"]] = e
        return {u: e for u, e in latest.items() if e.get("verdict") == "stuck"}

    def violations_of(self, unit: str) -> list[dict]:
        """All failing gate events for a unit (used to build a repair prompt)."""
        out = []
        for e in self.events():
            if e.get("unit") == unit and e.get("kind") == "gate" and not e.get("ok"):
                out.append(e)
        return out


@dataclass
class Status:
    total: int
    by_verdict: Counter
    by_label: dict[str, Counter]
    by_gate: dict[str, Counter]
    by_difficulty: Counter
    repairs: Counter
    tokens: dict[str, int]
    seconds: dict[str, float]

    def table(self) -> str:
        out = [f"units with a verdict: {self.total}"]
        out.append("verdicts: " + ", ".join(f"{k}={v}" for k, v in sorted(self.by_verdict.items())))
        for label, c in sorted(self.by_label.items()):
            out.append(f"label={label}: " + ", ".join(f"{k}={v}" for k, v in sorted(c.items()))
                       + f"; tokens={self.tokens.get(label, 0)}; model-seconds={self.seconds.get(label, 0.0):.0f}")
            gates = self.by_gate.get(label)
            if gates:
                out.append("   final failing gate: " + ", ".join(f"{k}={v}" for k, v in sorted(gates.items())))
        if self.by_difficulty:
            out.append("difficulty: " + ", ".join(f"{k}={v}" for k, v in sorted(self.by_difficulty.items())))
        if self.repairs:
            out.append("repairs needed (units): " + ", ".join(f"{k}={v}" for k, v in sorted(self.repairs.items())))
        return "\n".join(out)

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "by_verdict": dict(self.by_verdict),
            "by_label": {k: dict(v) for k, v in self.by_label.items()},
            "by_gate": {k: dict(v) for k, v in self.by_gate.items()},
            "by_difficulty": dict(self.by_difficulty),
            "repairs": dict(self.repairs),
            "tokens": self.tokens,
            "seconds": self.seconds,
        }


def summarize(ledger: Ledger, label: str | None = None) -> Status:
    inv_diff: dict[str, str] = {}
    gen_tokens: dict[tuple[str, int], int] = {}
    gen_secs: dict[tuple[str, int], float] = {}
    first_fail: dict[tuple[str, int], str] = {}
    verdicts: dict[str, dict] = {}

    for e in ledger.events():
        k = e.get("kind")
        if k == "inventory":
            inv_diff[e["unit"]] = e.get("difficulty", "?")
        elif k == "generate":
            key = (e["unit"], int(e.get("attempt", 0) or 0))
            gen_tokens[key] = int(e.get("tokens_in", 0) or 0) + int(e.get("tokens_out", 0) or 0)
            gen_secs[key] = float(e.get("seconds", 0) or 0)
        elif k == "gate" and not e.get("ok"):
            first_fail.setdefault((e["unit"], int(e.get("attempt", 0) or 0)), e.get("gate", "?"))
        elif k == "verdict":
            if label is not None and e.get("label") != label:
                continue
            verdicts[e["unit"]] = e

    by_verdict: Counter = Counter()
    by_label: dict[str, Counter] = defaultdict(Counter)
    by_gate: dict[str, Counter] = defaultdict(Counter)
    by_diff: Counter = Counter()
    repairs: Counter = Counter()
    tokens: dict[str, int] = defaultdict(int)
    seconds: dict[str, float] = defaultdict(float)
    for unit, e in verdicts.items():
        lab = e.get("label") or "-"
        by_verdict[e["verdict"]] += 1
        by_label[lab][e["verdict"]] += 1
        diff = e.get("difficulty") or inv_diff.get(unit)
        if diff:
            by_diff[diff] += 1
        n = int(e.get("attempt", 0) or 0)
        repairs[n] += 1
        for a in range(n + 1):
            tokens[lab] += gen_tokens.get((unit, a), 0)
            seconds[lab] += gen_secs.get((unit, a), 0.0)
        if e["verdict"] != "done":
            g = first_fail.get((unit, n))
            if g:
                by_gate[lab][g] += 1
    return Status(total=len(verdicts), by_verdict=by_verdict, by_label=by_label, by_gate=by_gate,
                  by_difficulty=by_diff, repairs=repairs, tokens=dict(tokens), seconds=dict(seconds))
