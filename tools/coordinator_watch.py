#!/usr/bin/env python3
"""The coordinator's watchdog: no model, no tokens.

    python3 tools/coordinator_watch.py status --pane w16:p41
    python3 tools/coordinator_watch.py watch --pane w16:p41 --until 2026-12-10T18:55:00Z
    python3 tools/coordinator_watch.py census

When the provider's plan runs out, every session on the host stops at once: the lanes and
the coordinator with them. A lane that stops is resumed by its runner or by the coordinator;
a coordinator that stops is resumed by nobody, and the gates, the merges and the board stand
still with it (2026-12-10: three hours and a half). This tool does that resume without a
model. It reads the coordinator's pane (herdr) and the session store of opencode; when the
coordinator has stopped on a refusal of the provider and the plan takes requests again (a
reset time passed, or another session moved since), it sends the coordinator one prompt that
names what to check and asserts nothing about the state of the repository. The coordinator's
own protocol does the rest.

It never prompts a coordinator that is working, it sends at most three prompts a `--retry`
apart, and it ends when the coordinator works again. `census` reads every OpenCode agent pane
of the workspace and says of each whether it works, waits, or stopped on a refusal of the
provider; it prompts nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = "file:/root/.local/share/opencode/opencode.db?mode=ro"
USAGE = re.compile(r"usage limit|hit your (?:usage |request )?limit|limit (?:will )?reset", re.I)
RATE = re.compile(r"rate limit reached", re.I)
RESET_AT = re.compile(
    r"reset(?:s)? at\s+(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)", re.I
)
LAST_LINES = 6
RESUME = (
    "The provider's plan is taking requests again: a watchdog read this pane and the session store, and "
    "sends this once. Resume your wake protocol from the ledger, asserting nothing about state: read "
    "`date -u`, the last checkpoint of the window note on origin/main, `labgrid-client who`, and the "
    "last claim of the integration point on #50; finish or release what you held; then continue the "
    "ledger's Next."
)


def stamp(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def when(text: str) -> float:
    """An ISO time in UTC; one without a zone is UTC."""
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def run(command: list[str], timeout: int = 30) -> str:
    out = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    return out.stdout + out.stderr


def status_of(pane: str) -> str | None:
    """working, idle or done, as herdr says of the agent in that pane; None when there is none."""
    data = json.loads(run(["herdr", "agent", "list"]))
    for agent in data.get("result", {}).get("agents", []):
        if agent.get("pane_id") == pane:
            return agent.get("agent_status")
    return None


def tail_of(pane: str) -> str:
    return run(["herdr", "agent", "read", pane])[-4000:]


def refusal(status: str | None, tail: str) -> str | None:
    """What stopped the coordinator: only when it is not working and the refusal is among its last lines."""
    if status == "working":
        return None
    lines = [line for line in tail.splitlines() if line.strip()]
    text = "\n".join(lines[-LAST_LINES:])
    if USAGE.search(text):
        return "usage"
    if RATE.search(text):
        return "rate"
    return None


def reset_epoch(tail: str) -> float | None:
    """The time the provider names for the reset, when its line is on the pane."""
    found = RESET_AT.search(tail)
    return when(found.group(1)) if found else None


def latest_update_ms(store: str = STORE) -> int | None:
    """The newest write to any session, in milliseconds; None when the store cannot be read."""
    try:
        with sqlite3.connect(store, uri=True, timeout=5) as db:
            row = db.execute("SELECT MAX(time_updated) FROM session").fetchone()
        return int(row[0]) if row and row[0] is not None else None
    except sqlite3.Error:
        return None


def send_prompt(pane: str, text: str) -> str:
    return run(["herdr", "agent", "prompt", pane, text], timeout=60)


def listing() -> list[dict]:
    """Every agent pane of the workspace, as herdr lists them."""
    return json.loads(run(["herdr", "agent", "list"])).get("result", {}).get("agents", [])


def census(panes: list[dict], tail_of_pane=tail_of) -> tuple[list[dict], dict[str, int]]:
    """The OpenCode agent panes of the workspace: the status of each, and what it stopped on.

    It reads; it prompts nothing. The second value is how many panes are in each state, as
    `status/stopped on`, so that it shows at a glance which lanes wait on the plan.
    """
    rows = []
    for pane in panes:
        if pane.get("agent") != "opencode":
            continue
        state = pane.get("agent_status")
        row = {"pane": pane.get("pane_id"), "status": state, "cwd": pane.get("cwd")}
        if state and state != "working":
            row["stopped_on"] = refusal(state, tail_of_pane(row["pane"]))
        rows.append(row)
    counted: dict[str, int] = {}
    for row in rows:
        key = "%s/%s" % (row["status"], row.get("stopped_on") or "-")
        counted[key] = counted.get(key, 0) + 1
    return rows, counted


class Watch:
    """One coordinator's pane, looked at again and again until it works after a stop."""

    def __init__(self, pane: str, *, status=status_of, tail=tail_of, latest=latest_update_ms,
                 send=send_prompt, note=print, clock=time.time, pause=time.sleep, dry_run=False,
                 retry=1200, patience=90, period=60, max_prompts=3) -> None:
        self.pane = pane
        self.status, self.tail, self.latest, self.send = status, tail, latest, send
        self.note, self.clock, self.pause, self.dry_run = note, clock, pause, dry_run
        self.retry, self.patience, self.period, self.max_prompts = retry, patience, period, max_prompts
        self.seen: float | None = None
        self.kind: str | None = None
        self.reset_at: float | None = None
        self.prompts = 0
        self.last_prompt = 0.0
        self.worked_again = False

    def say(self, event: str, **what) -> None:
        self.note(json.dumps({"at": stamp(self.clock()), "event": event, "pane": self.pane, **what}))

    def why_due(self, now: float) -> str | None:
        """Why a prompt is due: the reset time passed, the plan serves another session, or nothing came."""
        if self.reset_at is not None and now >= self.reset_at + self.patience:
            return "reset-passed"
        newest = self.latest()
        if newest is not None and self.seen is not None and newest > self.seen * 1000 + self.patience * 1000:
            return "another-session-moved"
        # with no signal at all, a stop on the usage limit gets one prompt a retry apart; a stop on
        # the request rate waits for a signal, because its line stays on a pane that recovered
        if self.kind == "usage" and self.seen is not None and now - self.seen >= self.retry:
            return "time"
        return None

    def tick(self) -> str:
        now = self.clock()
        status = self.status(self.pane)
        if status is None:
            self.say("pane-missing")
            return "pane-missing"
        tail = self.tail(self.pane)
        if status == "working":
            if self.seen is not None:
                self.worked_again = True
                self.say("working-again", after=self.prompts)
            self.seen = self.kind = self.reset_at = None
            return "alive"
        kind = refusal(status, tail)
        if kind is None:
            return "stopped"
        if self.seen is None:
            self.seen, self.kind = now, kind
            self.reset_at = reset_epoch(tail)
            self.say("refused", kind=kind, status=status, reset_at=stamp(self.reset_at) if self.reset_at else None)
            return "refused"
        why = self.why_due(now)
        if why is None:
            return "waiting"
        if self.prompts >= self.max_prompts:
            self.say("gave-up", prompts=self.prompts)
            return "gave-up"
        if self.prompts and now - self.last_prompt < self.retry:
            return "waiting"
        self.prompts += 1
        self.last_prompt = now
        if not self.dry_run:
            self.send(self.pane, RESUME)
        self.say("prompted", why=why, prompts=self.prompts)
        return "prompted"

    def watch(self, until: float) -> int:
        """0 when the coordinator works again after a prompt, 1 at the end of the window, 2 when it gave up."""
        self.say("armed", until=stamp(until), dry_run=self.dry_run)
        missing = 0
        while True:
            if self.clock() >= until:
                self.say("window-ended", prompts=self.prompts)
                return 1
            event = self.tick()
            if event == "alive" and self.worked_again:
                return 0
            if event == "gave-up":
                return 2
            missing = missing + 1 if event == "pane-missing" else 0
            if missing >= 5:
                return 3
            self.pause(self.period)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the coordinator's watchdog: no model, no tokens")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "watch", "prompt", "census"):
        sub = commands.add_parser(name)
        sub.add_argument("--pane", required=name != "census", help="the coordinator's pane, as herdr names it (w16:p41)")
        sub.add_argument("--log", type=Path, help="where every event is appended, as one JSON object a line")
        if name == "watch":
            sub.add_argument("--until", required=True, help="when the watch ends, ISO time in UTC")
            sub.add_argument("--retry", type=int, default=1200, help="seconds between two prompts")
            sub.add_argument("--dry-run", action="store_true", help="say what it would send and send nothing")
        if name == "prompt":
            sub.add_argument("--force", action="store_true", help="prompt a coordinator that is not stopped")
    args = parser.parse_args(argv)
    lines: list[str] = []

    def note(line: str) -> None:
        print(line, flush=True)
        lines.append(line)
        if args.log:
            args.log.parent.mkdir(parents=True, exist_ok=True)
            with args.log.open("a") as ledger:
                ledger.write(line + "\n")

    if args.command == "census":
        rows, counted = census(listing())
        for row in rows:
            note(json.dumps({"event": "pane", **row}))
        note(json.dumps({"at": stamp(time.time()), "event": "census", "panes": len(rows), "counted": counted}))
        return 0

    watch = Watch(args.pane, note=note, retry=getattr(args, "retry", 1200), dry_run=getattr(args, "dry_run", False))
    status = watch.status(args.pane)
    kind = refusal(status, watch.tail(args.pane)) if status else None
    if args.command == "status":
        note(json.dumps({"at": stamp(time.time()), "event": "status", "pane": args.pane, "status": status,
                         "stopped_on": kind, "latest_session_update_ms": watch.latest()}))
        return 0
    if args.command == "prompt":
        if kind is None and not args.force:
            note(json.dumps({"at": stamp(time.time()), "event": "not-stopped", "pane": args.pane, "status": status}))
            return 1
        watch.send(args.pane, RESUME)
        note(json.dumps({"at": stamp(time.time()), "event": "prompted", "pane": args.pane, "stopped_on": kind}))
        return 0
    return watch.watch(when(args.until))


if __name__ == "__main__":
    sys.exit(main())
