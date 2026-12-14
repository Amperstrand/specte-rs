#!/usr/bin/env python3
"""Supervisor of the unattended phase: one agent lane per work unit, gates are the only judge.

  python3 tools/supervisor.py --dry-run                       # show the queue and exit
  python3 tools/supervisor.py --once --lanes 1                # one unit, then exit (proof run)
  systemd-run --user --unit=specte-supervisor --property=Restart=on-failure \\
      --setenv=HOME=/root --working-directory=/root/rewrite/specte-rs \\
      /usr/bin/python3 tools/supervisor.py --until 2026-12-06T14:30:00Z --lanes 2

A work unit is either a recorded path that the spec model does not replay but the
legacy firmware does (the work list in build/crawl/legacy_sim/mismatches.json,
screened by tools/replay_on_firmware.py) or, once that list is drained,
a screen template with widget types the panel's renderer (`specte-render`) does not draw yet.

Per unit: a fresh git worktree on a branch from origin/main, one bounded
`opencode run` with the brief docs/prompts/supervisor-brief.md, then the FULL
gate inside the worktree. A green unit is rebased onto origin/main and pushed
to main (fast-forward only); a red unit keeps its branch for inspection. After
a green merge the recorded stories are regenerated from the crawl recording so
paths that now replay join the suite and leave the work list. Every step is a
line in build/supervisor/ledger.jsonl; the closeout goes to
build/supervisor/closeout.md and to the window notes in docs/windows/.

Agents never commit, never push and never run the gates. The supervisor never
trusts an agent's summary: it reads the working tree and the gate output.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "supervisor"
LEDGER = OUT / "ledger.jsonl"
LOGS = OUT / "logs"
BRIEFS = OUT / "briefs"
WORKTREES = Path("/root/src/worktrees")
OPENCODE = "/root/.opencode/bin/opencode"
BRIEF_TEMPLATE = ROOT / "docs" / "prompts" / "supervisor-brief.md"
RUNBOOK_GLOB = "docs/windows/*-unattended.md"
MISMATCHES = ROOT / "build" / "crawl" / "legacy_sim" / "mismatches.json"
CRAWL_RECORDING = MISMATCHES.with_name("crawl.json")
# IMP-021: which stories of the work list the legacy firmware replays, by id. A unit is
# built only for a story with "ok": true; a story without a verdict is never queued.
VERDICTS = OUT / "firmware_verdicts.json"
VERDICT_FORMAT = 1
REPLAY_TIMEOUT = 300        # one story on the simulator, seconds
REPLAY_CHUNK = 10           # stories per run of the replay

# paths an agent may change; everything else in its diff makes the unit red
ALLOWED_PREFIXES = ("spec/", "python/specter_harness/", "rust/", "tools/", "docs/", "port/", "tests/baselines/")
# regenerated files (rust/model/spec.json, tests/robot/) are rewritten by design and checked by
# the staleness gates; a hand edit cannot be told from a regeneration, so they are not listed
NEVER_TOUCH = (
    "docs/playbook/", "spec/stories/",
    "tools/gate.sh", "tools/supervisor.py", "tools/validate_spec.py", "tools/compile_spec.py",
    "tools/gen_robot.py", "tools/coverage.py", "tools/status.py", "tools/crawl_legacy.py", "tools/ab_report.py",
    "python/specter_harness/keywords.py", "python/specter_harness/expectations.py",
    "python/specter_harness/device.py", "python/specter_harness/legacy_sim.py",
    "python/specter_harness/spec_driver.py",
    "port/map.json", "port/rendered.json", "README.md", "docs/prompts/", "docs/windows/",
)
AGENT_TIMEOUT = 1500      # one agent run, seconds
GATE_TIMEOUT = 2400       # one full gate, seconds
MAX_ATTEMPTS = 3
PARK_FILE = OUT / "park_until"   # ISO instant: no dispatches before it (provider usage limit)
LOOPBACK_BIN = Path("x86_64-unknown-linux-gnu") / "debug" / "examples" / "loopback"
NIGHTLY_STORIES = ("spec/stories/recorded_edges.json", "spec/stories/research.json")
# The slow tests of the tools (#342; the owner's word of 2026-12-13: "the slow suites (the
# 200-second USB-wire one and the like) in the nightly"): one line each, with the seconds of a
# run alone on 2026-12-14, and never a glob. A file is the gate's (tools/gate.sh, the list
# tools_tests) while the worst of three runs alone is under the gate's TOOLS_TEST_SECONDS.
NIGHTLY_TOOLS = (
    "rust/board/tools/test_usb_wire.py",      # 194.5 s, 198.2 s, 199.7 s on main, 2026-12-14
    "rust/board/tools/test_scanner_sign.py",  # 35.5 s, 34.5 s, 30.6 s
    "tools/research/test_mutate_model.py",    # 56.9 s, 51.1 s, 65.1 s
)
NIGHTLY_TOOLS_TIMEOUT = 900  # one file of the nightly tools, seconds


def utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg: str) -> None:
    print(f"[{utc()}] {msg}", flush=True)


def ledger(**row) -> None:
    row["ts"] = utc()
    OUT.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()]


def git(*args: str, cwd: Path = ROOT, check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=check)


def sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50]


def systemd_ok() -> bool:
    try:
        return sh(["systemctl", "--user", "show", "--property=Version", "--value"], ROOT, 10).returncode == 0
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------- queue
def root_cause(err: str) -> str:
    """One key per cause. Recorded paths that fail for the same reason are one unit:
    19 paths were 8 causes, and every unit spent its first minutes on rediscovery."""
    m = re.search(r"no transition for \{[^}]*\} in state '([^']+)'", err)
    if m:
        return f"transition@{m.group(1)}"
    m = re.search(r"button '([^']+)' missing", err)
    if m:
        return f"button:{m.group(1)}"
    m = re.search(r"device shows '\{\{(\w+)\}\}'", err)
    if m:
        return f"var:{m.group(1)}"
    m = re.search(r"(?:title|note|screen|message): expected '[^']*', device shows '([^']*)'", err)
    if m:
        return f"text:{m.group(1)[:40]}"
    return "other:" + err[:60]


def worklist_signature() -> str:
    """Changes when the work list or the recording changes: then every verdict is computed again."""
    h = hashlib.sha256()
    for p in (MISMATCHES, CRAWL_RECORDING):
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def replay_on_firmware(ids: list[str]) -> dict[str, dict]:
    """What tools/replay_on_firmware.py says about these story ids. Ten stories per run, so that
    one run that hangs costs ten verdicts and an hour at most, not all of them; what a run does
    not answer is simply absent."""
    out: dict[str, dict] = {}
    for i in range(0, len(ids), REPLAY_CHUNK):
        chunk = ids[i:i + REPLAY_CHUNK]
        try:
            p = subprocess.run(["tools/netns-exec", ".venv/bin/python", "tools/replay_on_firmware.py", *chunk], cwd=ROOT,
                               capture_output=True, text=True, timeout=REPLAY_TIMEOUT * len(chunk) + 120,
                               env={**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
                                    "PYTHONDONTWRITEBYTECODE": "1"})
        except (OSError, subprocess.TimeoutExpired) as e:
            log(f"replay on the firmware did not answer for {len(chunk)} stories: {type(e).__name__}")
            continue
        line = next((l for l in reversed(p.stdout.splitlines()) if l.startswith('{"stories": ')), None)
        if line is None:
            log(f"replay on the firmware gave no verdict for {chunk[0]} .. {chunk[-1]} (exit {p.returncode}): "
                f"{p.stderr.strip()[-200:]}")
            continue
        try:
            out.update(json.loads(line)["stories"])
        except (ValueError, KeyError, TypeError):
            continue
    return out


_tried_in_this_run: set[str] = set()   # a story that got no verdict is replayed once per supervisor run


def firmware_verdicts(replay: bool = True) -> tuple[dict[str, dict], list[str]]:
    """(verdict by story id, work-list stories without one).

    A recorded story is a valid oracle only if the firmware still does what was recorded
    (IMP-021). tools/replay_on_firmware.py answers that, one boot of the legacy simulator
    per story, so the answers are kept until the work list or the recording changes. A
    dry run only reads them: it starts no simulator.
    """
    if not MISMATCHES.exists():
        return {}, []
    ids = [it["id"] for it in json.loads(MISMATCHES.read_text())]
    cache: dict = {}
    if VERDICTS.exists():
        try:
            cache = json.loads(VERDICTS.read_text())
        except (OSError, ValueError):
            cache = {}
    if cache.get("format") != VERDICT_FORMAT or cache.get("signature") != worklist_signature():
        cache = {}
    verdicts: dict[str, dict] = dict(cache.get("stories") or {})
    wanted = [i for i in ids if verdicts.get(i, {}).get("ok") is not True and i not in _tried_in_this_run]
    if wanted and replay:
        _tried_in_this_run.update(wanted)
        fresh = replay_on_firmware(wanted)
        verdicts.update({k: v for k, v in fresh.items() if v.get("ok") is not None})   # no verdict: not kept
        OUT.mkdir(parents=True, exist_ok=True)
        VERDICTS.write_text(json.dumps({"format": VERDICT_FORMAT, "signature": worklist_signature(), "ts": utc(),
                                        "stories": verdicts}, indent=1, ensure_ascii=False) + "\n")
        log(f"firmware replays {sum(1 for v in fresh.values() if v.get('ok') is True)} of {len(fresh)} "
            f"work-list stories just replayed")
    missing = [i for i in ids if i not in verdicts]
    return verdicts, missing


def units_from_worklist(replay: bool = True) -> list[dict]:
    """One unit per cause over the stories of the work list that the legacy firmware replays.

    A story the firmware does not replay is a wrong story: a unit sent on it can turn green
    only without making anything right, and two did (IMP-021). A story without a verdict is
    not queued either: nothing is proven for it.
    """
    verdicts, _ = firmware_verdicts(replay)
    groups: dict[str, dict] = {}
    for it in json.loads(MISMATCHES.read_text()) if MISMATCHES.exists() else []:
        if verdicts.get(it["id"], {}).get("ok") is not True:
            continue
        errs = it.get("errors", [])
        cause = root_cause(errs[0]) if errs else "other:no error text"
        unit = groups.setdefault(cause, {
            "key": f"divergence:{slug(cause)}", "kind": "divergence", "story": it["id"],
            "cause": cause, "stories": [], "errors": [],
        })
        unit["stories"].append(it["id"])
        unit["errors"].append(f"{it['id']}: {errs[0] if errs else 'no error text'}"
                              + (f"   (also: {errs[1][:110]})" if len(errs) > 1 else ""))
    return list(groups.values())


def units_from_widgets() -> list[dict]:
    screens = json.loads((ROOT / "spec" / "screens.json").read_text())["screens"]
    # what the panel draws of each template: port/rendered.json, written by the test `rendered` of
    # specte-render (tools/rendered.py --write). A template the file does not know yet is one to draw
    drawn = json.loads((ROOT / "port/rendered.json").read_text(encoding="utf-8"))["templates"]
    stories = [s for f in sorted((ROOT / "spec" / "stories").glob("*.json")) for s in json.loads(f.read_text()).get("stories", [])]
    out = []
    for tid, t in sorted(screens.items()):
        pending = list(drawn[tid]["pending"]) if tid in drawn else sorted({w["type"] for w in t.get("widgets", [])})
        if not pending:
            continue
        visitors = [s["id"] for s in stories if any((st.get("expect") or {}).get("screen") == tid for st in s["steps"])]
        out.append({"key": f"widget:{tid}", "kind": "widget", "template": tid, "pending": pending,
                    "visitors": visitors[:6], "legacy": t.get("source")})
    out.sort(key=lambda u: -len(u["visitors"]))
    return out


def pending_units(rows: list[dict], replay: bool = True) -> list[dict]:
    """Units not green and not stuck yet, in order; each with its attempt count."""
    done = {r["unit"] for r in rows if r.get("outcome") == "green"}
    attempts: dict[str, int] = {}
    for r in rows:
        if r.get("outcome") in ("red", "no-change") and "agent_rc" in r:   # the agent actually ran
            attempts[r["unit"]] = attempts.get(r["unit"], 0) + 1
    queue = []
    for u in units_from_worklist(replay=replay) or []:
        if u["key"] not in done and attempts.get(u["key"], 0) < MAX_ATTEMPTS:
            queue.append({**u, "attempt": attempts.get(u["key"], 0) + 1})
    if not any(u["kind"] == "divergence" for u in queue):
        for u in units_from_widgets():
            if u["key"] not in done and attempts.get(u["key"], 0) < MAX_ATTEMPTS:
                queue.append({**u, "attempt": attempts.get(u["key"], 0) + 1})
    return queue


# ------------------------------------------------------------------- brief
def task_text(unit: dict) -> tuple[str, str]:
    if unit["kind"] == "divergence":
        errs = "\n".join(f"- {e}" for e in unit["errors"][:6])
        paths = ", ".join(f"`{s}`" for s in unit.get("stories", [unit["story"]])[:8])
        task = (f"Make these recorded stories replay in the spec model WITHOUT changing the stories: {paths}.\n"
                f"They fail for one shared cause (`{unit.get('cause', '')}`): fix the cause once, not one path at a time.\n"
                f"The spec model shows, where the story expects what the firmware did:\n{errs}\n\n"
                "The context packs at the end of this brief show, per path, the recorded screen at the first diverging step,\n"
                "what the model shows instead, the state, its transitions, the guard variables and the legacy sources.\n"
                "Start there; regenerate them with `.venv/bin/python tools/divergence_context.py <story ids>` after a change.\n\n"
                "Fix the spec: the states, transitions or menus in spec/flows/*.json and spec/menus.json, or the\n"
                "spec model python/specter_harness/spec.py when the model logic itself is wrong (a return depth, a\n"
                "missing template function, a guard). When the difference comes from absent hardware (no SD card,\n"
                "no camera), model the behaviour the firmware shows without that hardware and cite the legacy source\n"
                "that produces it. Then run `.venv/bin/python tools/compile_spec.py` so rust/model/spec.json is\n"
                "regenerated, and confirm with `.venv/bin/python tools/validate_spec.py` (0 failures over all stories).")
        return task, f"spec/stories/recorded.json (story {unit['story']}), spec/flows/*.json, python/specter_harness/spec.py"
    task = (f"Render the pending widget types {unit['pending']} of the screen template `{unit['template']}` "
            f"(spec/screens.json, legacy: {unit['legacy']}) in the port.\n"
            "Extend the toolkit-neutral view model `specte_model::snapshot_widgets` in rust/model/src/lib.rs where the widget is\n"
            "missing, and the renderer of the panel, `specte-render` (rust/board/render/src/): one function per kind of the view\n"
            "model in draw.rs, its text in text.rs. Data-driven only: no screen strings and no theme values in the renderer;\n"
            f"geometry and styles come from the compiled spec. Stories that visit this template: {unit['visitors']}.\n"
            "They must still pass: `cd rust && cargo test` and `.venv/bin/python tools/validate_spec.py` report 0 failures,\n"
            "and in rust/board `cargo test --target x86_64-unknown-linux-gnu -p specte-render` passes. The tests that prove a\n"
            "widget is drawn are in rust/board/render/tests/screens.rs, which draws every template on the host: give the template\n"
            "a screen there and assert its pixels. Keypad presses arrive through the existing protocol commands (pin, digits, key).")
    return task, ("spec/screens.json (template " + unit["template"] + "), rust/model/src/lib.rs, rust/board/render/src/draw.rs, "
                  "rust/board/render/tests/screens.rs")


def previous_summary(key: str) -> str:
    """The last agent summary recorded for a unit: what a retry can build on."""
    out = ""
    if (OUT / "ledger.jsonl").exists():
        for line in (OUT / "ledger.jsonl").read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("unit") == key and r.get("agent_tail"):
                out = r["agent_tail"]
    return out


def context_packs(unit: dict, wt: Path) -> str:
    """Generated context for a divergence unit: the discovery an agent would otherwise
    repeat, printed by tools/divergence_context.py in the unit's own worktree."""
    if unit.get("kind") != "divergence" or not (ROOT / "tools/divergence_context.py").exists():
        return ""
    try:
        r = sh([".venv/bin/python", "tools/divergence_context.py", *unit.get("stories", [unit["story"]])[:4]], wt, 240)
        if not r.stdout.strip():
            return f"(context packs unavailable: {r.stderr[-300:]})\n"
        return ("## Context packs (generated: recorded screen, the model's answer, state, transitions, "
                "guard variables, legacy sources)\n\n" + r.stdout[-9000:].rstrip() + "\n\n")
    except Exception as e:  # noqa: BLE001 - a brief is written even without its context
        return f"(context packs unavailable: {type(e).__name__}: {e})\n"


def render_brief(unit: dict, wt: Path, branch: str, resume: bool = False) -> str:
    task, files = task_text(unit)
    text = BRIEF_TEMPLATE.read_text()
    prev = ""
    if resume:
        prev = ("\n## Previous attempt\n\nA previous attempt left committed changes in this worktree "
                "(`git log`, `git diff origin/main`) and ended with this summary:\n\n" + previous_summary(unit["key"]) +
                "\n\nRead that diff first, then continue from it: re-check its claims against the legacy source "
                "and the recordings, finish what is missing, run the checks. Start over only if the diff is wrong.\n")
    subs = {"__UNIT__": unit["key"], "__ATTEMPT__": str(unit["attempt"]), "__WORKTREE__": str(wt), "__BRANCH__": branch,
            "__TASK__": task, "__FILES__": files, "__PREV__": prev,
            "__CONTEXT__": context_packs(unit, wt)}
    for k, v in subs.items():
        text = text.replace(k, v)
    return text


# ------------------------------------------------------------------- one unit
def classify_agent_log(log_path: Path) -> str:
    tail = log_path.read_text(errors="replace")[-4000:] if log_path.exists() else ""
    if "Usage limit reached" in tail or "limit will reset" in tail:
        return "usage-limit"
    if "Rate limit reached" in tail:
        return "rate-limit"
    return "ok"


ACTIVE_SCOPES: list[str] = []


SELF_HASH = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def reload_if_changed() -> None:
    """A supervisor fixed while it runs takes effect at the next unit boundary:
    this process is replaced by the new file between units (same pid, lock held)."""
    try:
        if ACTIVE_SCOPES:
            return   # another lane's agent is running
        if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != SELF_HASH:
            log("tools/supervisor.py changed on disk: restarting the supervisor between units")
            os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
    except Exception as e:  # noqa: BLE001
        log(f"could not reload the supervisor: {e}")


def link_venv(wt: Path) -> None:
    """The worktree runs on the main checkout's virtualenv through a symlink.
    Test the link itself, never follow it: on 2026-12-06 a link committed to main
    (git add -A in a worktree) was checked out everywhere as a self-referencing
    loop, `.exists()` was False, and fast-forwarding the main checkout let git
    delete the real (ignored) virtualenv under it."""
    link = wt / ".venv"
    if link.is_symlink():
        if os.path.realpath(link) == os.path.realpath(ROOT / ".venv") and not os.path.islink(ROOT / ".venv"):
            return
        os.unlink(link)
    elif link.exists():
        raise RuntimeError(f"{link} exists and is not a symlink; refusing to touch it")
    if os.path.islink(ROOT / ".venv") or not (ROOT / ".venv/bin/python").exists():
        raise RuntimeError(f"{ROOT / '.venv'} is not a virtualenv")
    os.symlink(ROOT / ".venv", link)


def bank(wt: Path, key: str, attempt: int) -> None:
    """Commit the agent's working tree to its branch before any classification.
    The venv link is ignored so `add -A` skips it; naming it in the pathspec instead
    made git refuse the whole add ('paths are ignored by .gitignore', exit 1) and an
    agent's 21 minutes stayed uncommitted. It is unstaged again for an older checkout
    that ignores directories only, and pushable() refuses a symlink regardless."""
    git("add", "-A", cwd=wt)
    sh(["git", "reset", "-q", "--", ".venv"], wt, 30)
    git("-c", "user.name=specte-agent", "-c", "user.email=agent@amperstrand.local",
        "commit", "-q", "-m", f"agent: {key} (attempt {attempt})", cwd=wt)


def recover_dirty(wt: Path, key: str) -> None:
    """A worktree left by a killed or failed run may hold uncommitted agent work.
    It is committed to its branch before the worktree is replaced, so the retry
    resumes from it instead of repeating the work."""
    try:
        if wt.exists() and sh(["git", "status", "--porcelain"], wt, 30).stdout.strip():
            bank(wt, key, 0)
            log(f"{key}: uncommitted work found in {wt.name}, committed to its branch")
    except Exception as e:  # noqa: BLE001
        log(f"{key}: could not bank the work left in {wt.name}: {e}")


def restore_worklist() -> None:
    """A unit that did not land must not leave its own work list behind: an agent that
    regenerated the stories inside the unit rewrote the shared mismatches.json against
    its unmerged spec. The copy taken before the agent ran is put back."""
    before = OUT / "mismatches.before.json"
    if before.exists() and MISMATCHES.exists():
        shutil.copy(before, MISMATCHES)


def record_infra(key: str, lane: int, attempt: int, note: str, **extra) -> None:
    """An infrastructure failure is not an attempt: the unit keeps its attempts.
    Three in a row mean the loop itself is broken, so dispatch parks for half an
    hour instead of grinding through agents."""
    streak = 0
    for r in reversed(read_ledger()):
        if r.get("outcome") == "infra":
            streak += 1
        else:
            break
    if streak >= 2:
        until = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
        PARK_FILE.write_text(until)
        note += f"; {streak + 1} in a row, dispatch parked until {until}"
    ledger(unit=key, outcome="infra", lane=lane, attempt=attempt, note=note, **extra)
    log(f"lane {lane}: {key}: {note}")


def stop_active_scopes() -> None:
    """Agents run in user scopes so that a memory cap holds; they outlive this
    process unless stopped, so every exit path comes through here."""
    for unit in list(ACTIVE_SCOPES):
        sh(["systemctl", "--user", "stop", unit], ROOT, 60)
    ACTIVE_SCOPES.clear()


def _on_term(signum, frame):  # noqa: ANN001
    stop_active_scopes()
    os._exit(0)


def run_agent(brief: str, wt: Path, log_path: Path, title: str) -> int:
    cmd = [OPENCODE, "run", "--title", title]
    if systemd_ok():
        ACTIVE_SCOPES.append(f"specte-lane-{slug(title)}.scope")
        cmd = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=6G", "-p", "MemorySwapMax=0",
               f"--unit=specte-lane-{slug(title)}", *cmd]
    env = dict(os.environ, HOME="/root", TERM="dumb", NO_COLOR="1")
    with open(log_path, "wb") as logf:
        p = subprocess.Popen(cmd, cwd=wt, stdin=subprocess.PIPE, stdout=logf, stderr=subprocess.STDOUT,
                             env=env, start_new_session=True)
        try:
            p.communicate(input=brief.encode(), timeout=AGENT_TIMEOUT)
            return p.returncode
        except subprocess.TimeoutExpired:
            log(f"agent {title}: timeout after {AGENT_TIMEOUT}s, killing")
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            return -9


def loopback_binary(wt: Path) -> Path:
    """The loopback example built by tools/gate.sh in `wt` (same lookup as verify_tier.loopback_binary)."""
    named = os.environ.get("SPECTER_LOOPBACK")
    if named and Path(named).is_file() and os.access(named, os.X_OK):
        return Path(named)
    candidates: list[Path] = []
    try:
        env = {k: v for k, v in os.environ.items() if k != "RUSTUP_TOOLCHAIN"}
        said = subprocess.run(["cargo", "metadata", "--format-version", "1", "--no-deps"],
                              cwd=wt / "rust" / "board", env=env,
                              capture_output=True, text=True, timeout=20, check=False).stdout
        target = json.loads(said).get("target_directory")
        if target:
            candidates.append(Path(target) / LOOPBACK_BIN)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        pass
    candidates.append(wt / "rust" / "board" / "target" / LOOPBACK_BIN)
    for c in candidates:
        if c.is_file() and os.access(c, os.X_OK):
            return c
    raise RuntimeError("specte-device loopback binary not found in worktree")


def _parse_robot_summary(stdout: str) -> tuple[int, int, int, int] | None:
    matches = re.findall(r"^(\d+) tests?, (\d+) passed, (\d+) failed(?:, (\d+) skipped)?$", stdout, re.M)
    if not matches:
        return None
    total, passed, failed, skipped = matches[-1]
    return int(total), int(passed), int(failed), int(skipped or 0)


def _parse_loopback_total(stdout: str) -> tuple[int, int, int, int] | None:
    """The TOTAL row of the tool's table, read by the names of its columns as tools/gate.sh reads
    it: (stories, lb_pass, lb_skip, lb_fail; lb_fail counts what was not judged). None when the
    table is not there."""
    cols: dict[str, int] = {}
    for line in stdout.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0] == "file" and "stories" in parts:
            cols = {name: i for i, name in enumerate(parts)}
        elif cols and parts and parts[0] == "TOTAL":
            try:
                ran, passed, skipped, failed = (int(parts[c]) for c in
                                                (cols["stories"], cols["lb_pass"], cols["lb_skip"], cols["lb_fail"]))
            except (KeyError, IndexError, ValueError):
                return None
            return ran, passed, skipped, failed
    return None


def _nightly_spec(wt: Path) -> tuple[bool, str]:
    shutil.rmtree(wt / "build" / "robot-nightly-spec", ignore_errors=True)
    try:
        r = sh([".venv/bin/robot", "--pythonpath", "python", "--log", "NONE", "--report", "NONE",
                "--outputdir", "build/robot-nightly-spec", "--variable", "SPECTER_TARGET:spec",
                "tests/robot/nightly"], wt, 300)
    except subprocess.TimeoutExpired:
        return False, "nightly spec timed out"
    counts = _parse_robot_summary(r.stdout)
    if counts is None:
        return False, f"nightly spec: no summary (rc={r.returncode})"
    total, passed, failed, skipped = counts
    text = f"nightly spec: {total} tests, {passed} passed, {failed} failed" + (f", {skipped} skipped" if skipped else "")
    ok = r.returncode == 0 and total >= 1 and passed == total and failed == 0 and skipped == 0
    return ok, text


def _nightly_loopback(wt: Path) -> tuple[bool, str]:
    """The nightly stories on the loopback, with no verdict of the gate beside them (--no-gate:
    the gate judges the generated suites, not these files). Judged as the gate's step "Loopback:"
    judges its run: the exit status of the tool, then its TOTAL row: at least one story ran,
    every story it ran passed, none was skipped or failed."""
    try:
        lb = loopback_binary(wt)
    except RuntimeError as e:
        return False, f"nightly loopback: {e}"
    nightly_out = wt / "build" / "loopback-nightly"
    shutil.rmtree(nightly_out, ignore_errors=True)
    nightly_out.mkdir(parents=True, exist_ok=True)
    card_rel = "build/loopback-nightly/sd.img"
    try:
        card = sh([".venv/bin/python", "rust/board/tools/sdcard.py", "make", card_rel, "--size", "8"], wt, 120)
    except subprocess.TimeoutExpired:
        return False, "nightly loopback: sdcard.py make timed out"
    if card.returncode != 0:
        return False, f"nightly loopback: sdcard.py make rc={card.returncode}"
    shards = os.environ.get("GATE_LOOPBACKS", "4")
    try:
        r = sh(["tools/netns-exec", ".venv/bin/python", "rust/board/tools/loopback_shadow.py",
                "--loopback", str(lb), "--sd", card_rel, "--no-gate",
                "--stories", *NIGHTLY_STORIES, "--shards", shards,
                "--pacing", "events", "--out", "build/loopback-nightly"], wt, 900)
    except subprocess.TimeoutExpired:
        return False, "nightly loopback timed out"
    counts = _parse_loopback_total(r.stdout)
    if counts is None:
        return False, f"nightly loopback: no summary (rc={r.returncode})"
    ran, passed, skipped, failed = counts
    text = (f"nightly loopback: {ran} tests, {passed} passed"
            + (f", {skipped} skipped" if skipped else "")
            + f", {failed} failed")
    ok = r.returncode == 0 and ran >= 1 and passed == ran and skipped == 0 and failed == 0
    return ok, text


def _parse_unittest_summary(out: str) -> tuple[int, int, int] | None:
    """What unittest said of one file, as the step "tools tests" of tools/gate.sh reads it:
    (ran, failed, skipped) from its last "Ran N tests" line and the last line it printed
    (OK, OK (skipped=N), FAILED (failures=F, errors=E, skipped=S)). None when it said neither."""
    ran = re.findall(r"^Ran (\d+) tests? in [0-9.]+s$", out, re.M)
    said = [line.strip() for line in out.splitlines() if line.strip()]
    if not ran or not said:
        return None
    failed = 0
    ok = re.fullmatch(r"OK(?: \(skipped=(\d+)\))?", said[-1])
    if ok is None:
        bad = re.fullmatch(r"FAILED \((?:failures=(\d+))?,? ?(?:errors=(\d+))?,? ?(?:skipped=(\d+))?\)", said[-1])
        if bad is None:
            return None
        failed = int(bad.group(1) or 0) + int(bad.group(2) or 0)
        skipped = int(bad.group(3) or 0)
    else:
        skipped = int(ok.group(1) or 0)
    return int(ran[-1]), failed, skipped


def _nightly_tools(wt: Path) -> tuple[bool, str]:
    """The slow tests of the tools, each alone with the loopback the gate built, judged as the
    step "tools tests" of tools/gate.sh judges a file: the exit status of unittest, at least one
    test ran, and none failed or was skipped."""
    try:
        lb = loopback_binary(wt)
    except RuntimeError as e:
        return False, f"nightly tools: {e}"
    env = {**os.environ, "SPECTE_LOOPBACK": str(lb), "PYTHONDONTWRITEBYTECODE": "1"}
    files = tests = passed = 0
    bad: list[str] = []
    for name in NIGHTLY_TOOLS:
        try:
            r = sh([".venv/bin/python", name, "-v"], wt, NIGHTLY_TOOLS_TIMEOUT, env=env)
        except subprocess.TimeoutExpired:
            bad.append(f"{name}: timed out after {NIGHTLY_TOOLS_TIMEOUT}s")
            continue
        counts = _parse_unittest_summary(r.stdout + "\n" + r.stderr)
        if r.returncode != 0:
            bad.append(f"{name}: exit status {r.returncode}")
        elif counts is None:
            bad.append(f"{name}: no summary")
        else:
            files += 1
            ran, failed, skipped = counts
            tests += ran
            passed += ran - failed - skipped
            if ran < 1:
                bad.append(f"{name}: no test ran")
            if failed:
                bad.append(f"{name}: {failed} failed")
            if skipped:
                bad.append(f"{name}: {skipped} skipped")
    text = f"nightly tools: {files} files, {tests} tests, {passed} passed"
    return (not bad), text + (f"; {', '.join(bad)}" if bad else "")


def gate(wt: Path) -> tuple[bool, str, list[str]]:
    """The full gate in the worktree, then the nightly stories on the spec model and
    on the loopback, then the slow tests of the tools: the gate suite keeps one story
    per screen, the nightly tier guards the rest of the paths. Returns (pass, summary
    lines, names of failed gates)."""
    try:
        r = sh(["tools/gate.sh"], wt, GATE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "gate timed out", ["timeout"]
    lines = [l for l in r.stdout.splitlines() if re.match(r"^\d+ tests, ", l) or l.startswith(("== gate result", "GATE FAILED"))]
    ok = r.returncode == 0 and any("gate result: PASS" in l for l in lines)
    summary = " | ".join(lines[-8:])
    fails = [l.replace("GATE FAILED:", "").strip() for l in lines if l.startswith("GATE FAILED")]
    if ok:
        spec_ok, spec_summary = _nightly_spec(wt)
        summary += " | " + spec_summary
        if not spec_ok:
            fails.append("nightly spec")
        lb_ok, lb_summary = _nightly_loopback(wt)
        summary += " | " + lb_summary
        if not lb_ok:
            fails.append("nightly loopback")
        if not (spec_ok and lb_ok):
            return False, summary, fails
        tools_ok, tools_summary = _nightly_tools(wt)
        summary += " | " + tools_summary
        if not tools_ok:
            fails.append("nightly tools")
            ok = False
    return ok, summary, fails


def integrate(wt: Path, msg_if_dirty: str) -> tuple[bool, str]:
    """Rebase the worktree HEAD onto origin/main and push it as a fast-forward to main."""
    try:
        git("fetch", "origin", cwd=wt)
        git("rebase", "origin/main", cwd=wt)
    except subprocess.CalledProcessError as e:
        git("rebase", "--abort", cwd=wt, check=False)
        return False, f"rebase conflict: {e.stderr[-300:]}"
    # a rebase can invalidate the result: re-run the fast checks on the rebased tree
    v = sh([".venv/bin/python", "tools/validate_spec.py"], wt, 300)
    if v.returncode != 0 or "stories failed: 0/" not in v.stdout:
        return False, f"validator failed after rebase: {v.stdout[-300:]}"
    c = sh(["cargo", "test", "-q"], wt / "rust", 600)
    if c.returncode != 0:
        return False, "cargo test failed after rebase"
    ok, why = pushable(wt)
    if not ok:
        return False, why
    p = subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=wt, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        return False, f"push rejected: {p.stderr[-300:]}"
    # best effort, but heard: a checkout that cannot take the fast-forward is logged, not assumed
    ff = subprocess.run(["git", "merge", "--ff-only", "origin/main"], cwd=ROOT, capture_output=True, text=True)
    if ff.returncode != 0:
        log(f"main checkout did not fast-forward: {ff.stderr.strip().splitlines()[-1:] }")
    return True, p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "pushed"


def pushable(wt: Path) -> tuple[bool, str]:
    """What a unit may land: only allowed paths, never a symlink. Checked on the
    rebased tree, right before the push: the first green unit pushed a committed
    .venv link to main, and every later worktree inherited it."""
    names = [n for n in sh(["git", "diff", "--name-only", "origin/main...HEAD"], wt, 30).stdout.split("\n") if n]
    outside = [n for n in names if not any(n.startswith(p) for p in ALLOWED_PREFIXES)]
    raw = sh(["git", "diff", "--raw", "--no-renames", "origin/main...HEAD"], wt, 30).stdout.splitlines()
    links = [l.split("\t")[-1] for l in raw if l.startswith(":") and l.split("\t")[0].split(" ")[1] == "120000"]
    if outside or links:
        return False, f"refusing to push: outside the allowed prefixes {outside[:5]}, symlinks {links[:5]}"
    return True, ""


def reconcile_recorded_stories() -> int:
    """After a spec fix, paths recorded from the firmware may replay now: regenerate the
    recorded stories on a clean checkout of origin/main and commit them. The crawl
    recording (build/crawl/legacy_sim) is shared with the main checkout, so the work
    list there is refreshed by the same run. Returns stories added, or -1 on failure."""
    wt = WORKTREES / "specte-rs-reconcile"
    try:
        git("fetch", "origin")
        git("worktree", "remove", "--force", str(wt), check=False)
        git("worktree", "add", "--detach", str(wt), "origin/main")
        link_venv(wt)
        (wt / "build" / "crawl").mkdir(parents=True, exist_ok=True)
        os.symlink(ROOT / "build" / "crawl" / "legacy_sim", wt / "build" / "crawl" / "legacy_sim")
        before = len(json.loads((wt / "spec/stories/recorded.json").read_text()).get("stories", []))
        sh([".venv/bin/python", "tools/crawl_legacy.py", "stories", "--max", "40"], wt, 300)
        after = len(json.loads((wt / "spec/stories/recorded.json").read_text()).get("stories", []))
        if not sh(["git", "status", "--porcelain"], wt, 30).stdout.strip():
            return 0
        sh([".venv/bin/python", "tools/compile_spec.py"], wt, 120)
        sh([".venv/bin/python", "tools/gen_robot.py"], wt, 120)
        # the legacy map lists the stories that prove each item: it changes with them
        sh([".venv/bin/python", "tools/legacy_map.py", "--write"], wt, 120)
        git("add", "spec/stories", "tests/robot", "rust/model/spec.json", "port/rendered.json", "spec/legacy-map.json", cwd=wt)
        git("-c", "user.name=specte-supervisor", "-c", "user.email=supervisor@amperstrand.local",
            "commit", "-q", "-m", f"supervisor: recorded stories that replay after the latest spec fixes ({after - len(json.loads((ROOT / 'spec/stories/recorded.json').read_text()).get('stories', [])):+d} on this base)", cwd=wt)
        p = subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=wt, capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            ledger(unit="reconcile", outcome="red", note=f"push rejected: {p.stderr[-200:]}")
            return -1
        subprocess.run(["git", "merge", "--ff-only", "origin/main"], cwd=ROOT, capture_output=True, text=True)
        return max(0, after - before)
    except Exception as e:  # noqa: BLE001
        ledger(unit="reconcile", outcome="red", note=f"{type(e).__name__}: {e}")
        return -1
    finally:
        git("worktree", "remove", "--force", str(wt), check=False)


def run_unit(unit: dict, lane: int, state: dict) -> str:
    key = unit["key"]
    branch = f"agent/{slug(key)}"
    wt = WORKTREES / f"specte-rs-{slug(key)}"
    LOGS.mkdir(parents=True, exist_ok=True)
    BRIEFS.mkdir(parents=True, exist_ok=True)
    log_path = LOGS / f"{slug(key)}-a{unit['attempt']}.log"
    n = 2
    while log_path.exists():   # a retry under the same attempt number never overwrites evidence
        log_path = LOGS / f"{slug(key)}-a{unit['attempt']}-{n}.log"
        n += 1
    started = time.time()
    try:
        git("fetch", "origin")
        recover_dirty(wt, key)
        # a branch that survived a red attempt carries that attempt's banked commit: the retry
        # replays it on current main instead of paying for the same discovery again
        tip = sh(["git", "rev-parse", "--verify", "-q", branch], ROOT, 30).stdout.strip()
        subject = sh(["git", "log", "-1", "--format=%s", branch], ROOT, 30).stdout.strip() if tip else ""
        ahead = sh(["git", "rev-list", "--count", "origin/main.." + branch], ROOT, 30).stdout.strip() if tip else "0"
        resume = bool(tip) and ahead not in ("", "0") and subject.startswith("agent: ")
        git("worktree", "remove", "--force", str(wt), check=False)
        git("branch", "-D", branch, check=False)
        git("worktree", "add", "-B", branch, str(wt), "origin/main")
        if resume:
            if sh(["git", "cherry-pick", tip], wt, 120).returncode != 0:
                sh(["git", "cherry-pick", "--abort"], wt, 60)
                resume = False
                log(f"lane {lane}: {key}: the banked work does not apply on main, starting over")
            else:
                log(f"lane {lane}: {key}: resuming from the work the previous attempt banked")
        link_venv(wt)
        (wt / "build" / "crawl").mkdir(parents=True, exist_ok=True)
        if not (wt / "build" / "crawl" / "legacy_sim").exists():
            os.symlink(ROOT / "build" / "crawl" / "legacy_sim", wt / "build" / "crawl" / "legacy_sim")
        if MISMATCHES.exists():   # a story regeneration inside the unit rewrites the shared work list
            shutil.copy(MISMATCHES, OUT / "mismatches.before.json")
    except Exception as e:  # noqa: BLE001
        record_infra(key, lane, unit["attempt"], f"worktree setup failed: {e}")
        return "red"
    brief = render_brief(unit, wt, branch, resume)
    (BRIEFS / f"{slug(key)}-a{unit['attempt']}.md").write_text(brief)
    log(f"lane {lane}: unit {key} attempt {unit['attempt']} -> agent (log {log_path.name})")
    rc = run_agent(brief, wt, log_path, f"specte-{slug(key)}")
    sig = classify_agent_log(log_path)
    if sig != "ok":
        git("worktree", "remove", "--force", str(wt), check=False)
        if sig == "usage-limit":
            until = (datetime.now(timezone.utc) + timedelta(minutes=60)).isoformat(timespec="seconds")
            PARK_FILE.write_text(until)
            log(f"provider usage limit: no dispatches before {until}")
        else:
            n = state.get(f"ratelimits_lane_{lane}", 0) + 1
            state[f"ratelimits_lane_{lane}"] = n
            wait = min(3600, 600 * 2 ** (n - 1))   # 10, 20, 40, 60 minutes
            state[f"backoff_lane_{lane}"] = time.time() + wait
            log(f"lane {lane}: request rate limit ({n}. time), waiting {wait // 60} min")
        ledger(unit=key, outcome="parked", lane=lane, attempt=unit["attempt"], agent_rc=rc, note=sig, log=str(log_path))
        return "parked"
    changed = [l[3:].strip() for l in sh(["git", "status", "--porcelain"], wt, 30).stdout.splitlines() if l.strip()]
    changed = [c for c in changed if not c.startswith(".venv")]   # our symlink, not the agent's
    tail = log_path.read_text(errors="replace")[-1500:] if log_path.exists() else ""
    if not changed:
        ledger(unit=key, outcome="no-change", lane=lane, attempt=unit["attempt"], agent_rc=rc, log=str(log_path),
               note="agent left no changes", agent_tail=tail[-600:])
        git("worktree", "remove", "--force", str(wt), check=False)
        restore_worklist()
        return "no-change"
    # bank the work on the branch FIRST: whatever the classification below says, nothing is lost
    sh([".venv/bin/python", "tools/compile_spec.py"], wt, 120)
    sh([".venv/bin/python", "tools/gen_robot.py"], wt, 120)
    bank(wt, key, unit["attempt"])
    forbidden = [c for c in changed if any(c.startswith(p) for p in NEVER_TOUCH)
                 or not any(c.startswith(p) for p in ALLOWED_PREFIXES)]
    if forbidden:
        ledger(unit=key, outcome="red", lane=lane, attempt=unit["attempt"], agent_rc=rc, log=str(log_path), branch=branch,
               note=f"touched protected paths: {forbidden[:6]} (kept on the branch)", changed=changed[:30], agent_tail=tail[-600:])
        git("worktree", "remove", "--force", str(wt), check=False)
        restore_worklist()
        return "red"
    ok, summary, fails = gate(wt)
    if not ok and fails and set(fails) <= {"gen_port_map --check", "port_map --check"}:
        # both maps are generated from the spec and from what a gate run proves; a spec fix
        # makes them stale, so regenerate them from the run that just finished and gate again
        log(f"lane {lane}: {key}: only the generated maps are stale, regenerating and gating again")
        sh([".venv/bin/python", "tools/gen_port_map.py"], wt, 300)
        sh([".venv/bin/python", "tools/legacy_map.py", "--write"], wt, 300)
        git("add", "-A", cwd=wt)
        sh(["git", "reset", "-q", "--", ".venv"], wt, 30)
        git("-c", "user.name=specte-agent", "-c", "user.email=agent@amperstrand.local",
            "commit", "-q", "--amend", "--no-edit", cwd=wt)
        ok, summary, fails = gate(wt)
    duration = int(time.time() - started)
    if not ok:
        ledger(unit=key, outcome="red", lane=lane, attempt=unit["attempt"], agent_rc=rc, gate=summary,
               branch=branch, log=str(log_path), duration_s=duration, changed=changed[:30])
        git("worktree", "remove", "--force", str(wt), check=False)   # the branch keeps the work
        restore_worklist()
        return "red"
    merged, note = integrate(wt, f"agent: {key}")
    if not merged:
        ledger(unit=key, outcome="red", lane=lane, attempt=unit["attempt"], agent_rc=rc, gate="PASS", note=note,
               branch=branch, log=str(log_path), duration_s=duration)
        git("worktree", "remove", "--force", str(wt), check=False)
        restore_worklist()
        return "red"
    head = git("rev-parse", "--short", "HEAD", cwd=wt).stdout.strip()
    ledger(unit=key, outcome="green", lane=lane, attempt=unit["attempt"], agent_rc=rc, gate=summary, commit=head,
           branch=branch, log=str(log_path), duration_s=duration, changed=changed[:30])
    git("worktree", "remove", "--force", str(wt), check=False)
    git("branch", "-D", branch, check=False)
    if unit["kind"] == "divergence":
        state["reconcile"] = True
    return "green"


# ------------------------------------------------------------------- loop
def parked_until() -> float:
    try:
        return datetime.fromisoformat(PARK_FILE.read_text().strip()).timestamp()
    except Exception:  # noqa: BLE001
        return 0.0


def closeout(args, reason: str) -> None:
    rows = read_ledger()
    mine = [r for r in rows if r.get("unit") not in ("reconcile",) and r.get("ts", "") >= args.started]
    green = sorted({r["unit"] for r in mine if r.get("outcome") == "green"})
    red = sorted({r["unit"] for r in mine if r.get("outcome") == "red"})
    parked = sorted({r["unit"] for r in mine if r.get("outcome") == "parked"})
    head = subprocess.run(["git", "log", "--oneline", "-8", "origin/main"], cwd=ROOT, capture_output=True, text=True).stdout
    queue = pending_units(rows)
    head_q = "\n".join(f"- {q['key']} (attempt {q['attempt']})" for q in queue[:30]) or "- (empty)"
    text = (f"# Closeout of the unattended window ({reason})\n\nWritten {utc()} from live state: ledger, origin/main, the work list.\n\n"
            f"## Outcome\n\n- units green and merged: {len(green)} {green}\n- units red (branch kept): {len(red)} {red}\n"
            f"- units parked on provider limits: {len(parked)} {parked}\n\n"
            f"## State\n\norigin/main:\n```\n{head}```\n"
            f"Full gate: run `tools/status.py` in the repo (last run per target).\n\n"
            f"## Validation\n\nEvery green unit passed the full gate in its worktree before the fast-forward push "
            f"(spec model, Rust model, loopback, legacy firmware) and the validator again after rebase.\n\n"
            f"## Blockers\n\n- {reason}\n\n"
            f"## Next\n\nRemaining queue at closeout:\n{head_q}\n"
            f"First steps: `.venv/bin/python tools/status.py`; inspect red branches with "
            f"`git log --oneline origin/main..agent/<unit>`; re-arm with the systemd-run command in tools/supervisor.py.\n")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "closeout.md").write_text(text)
    notes = sorted(ROOT.glob(RUNBOOK_GLOB))
    if notes:
        with notes[-1].open("a") as f:
            f.write(f"\n\n## Closeout ({utc()})\n\n{text.split(chr(10), 1)[1]}")
    log(f"closeout written to {OUT / 'closeout.md'}")


def check_worklist(rows: list[dict]) -> int:
    """The firmware's verdict on every story of the work list and the queue they give (IMP-021).
    Replays the stories that have no verdict yet and keeps the answers. No unit starts."""
    if not MISMATCHES.exists():
        print("work list: none")
        return 0
    held = False
    lock = None
    if OUT.exists():
        lock = (OUT / "lock").open("w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            held = True   # a supervisor runs in this checkout: read its answers, start no simulator
    verdicts, _ = firmware_verdicts(replay=not held)
    print(f"work list: {MISMATCHES} ({utc()}), verdicts kept in {VERDICTS.name}" + (", read only: a supervisor runs" if held else ""))
    for it in json.loads(MISMATCHES.read_text()):
        v = verdicts.get(it["id"])
        if v is None:
            print(f"  - {it['id']}: no verdict: the replay did not answer; not queued")
        elif v.get("ok") is True:
            print(f"  - {it['id']}: the firmware replays it")
        else:
            print(f"  - {it['id']}: the firmware does NOT replay it: step {v.get('step')} shows {v.get('shown')}"
                  f", the story expects {json.dumps(v.get('expect'), ensure_ascii=False)[:110]}")
    queue = pending_units(rows, replay=False)
    print("queue:")
    for q in queue:
        print(f"  - {q['key']} attempt {q['attempt']} ({q['kind']})")
    if not queue:
        print("  (empty)")
    if lock is not None:
        lock.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", help="ISO instant (UTC) when the window ends; no new unit starts in the last 80 minutes")
    ap.add_argument("--hours", type=float, help="alternative to --until: window length from now")
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--once", action="store_true", help="one unit per lane, then exit")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check-worklist", action="store_true",
                    help="replay the stories of the work list on the firmware and keep the verdicts; no unit starts")
    args = ap.parse_args()
    args.started = utc()
    now = datetime.now(timezone.utc)
    if args.until:
        end = datetime.fromisoformat(args.until.replace("Z", "+00:00"))
    else:
        end = now + timedelta(hours=args.hours or 8)   # default window: 8 hours
    rows = read_ledger()
    if args.check_worklist:
        return check_worklist(rows)
    queue = pending_units(rows, replay=not args.dry_run)
    print(f"window: now {utc()} until {end.isoformat()}; lanes {args.lanes}")
    print("queue:")
    for q in queue:
        print(f"  - {q['key']} attempt {q['attempt']} ({q['kind']})")
    if not queue:
        print("  (empty)")
    if args.dry_run:
        _, missing = firmware_verdicts(replay=False)
        if missing:
            print(f"  ({len(missing)} work-list story(ies) without a firmware verdict, not queued: "
                  f"{', '.join(missing[:8])}. `tools/supervisor.py --check-worklist` replays them)")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGINT, _on_term)
    lock = (OUT / "lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another supervisor is running (build/supervisor/lock)")
        return 2
    state: dict = {"stop": False}
    results: list[str] = []
    lock_q = threading.Lock()

    def worker(lane: int) -> None:
        if lane > 1:
            time.sleep(150)  # stagger: boot-time bursts hit the provider's request rate limit
        while not state["stop"]:
            if lane == 1:
                reload_if_changed()
            if not args.once and datetime.now(timezone.utc) + timedelta(minutes=80) > end:
                log(f"lane {lane}: inside the last 80 minutes, no new unit")
                break
            park = parked_until()
            if park > time.time():
                log(f"lane {lane}: parked until {PARK_FILE.read_text().strip()}")
                break
            back = state.get(f"backoff_lane_{lane}", 0)
            if back > time.time():
                time.sleep(min(60, back - time.time()))
                continue
            with lock_q:
                if state.get("reconcile"):
                    state["reconcile"] = False
                    n = reconcile_recorded_stories()
                    log(f"lane {lane}: reconcile recorded stories -> {n}")
                queue = pending_units(read_ledger())
                claimed = state.setdefault("claimed", set())
                unit = next((q for q in queue if q["key"] not in claimed), None)
                if unit is None:
                    state["stop"] = True
                    log(f"lane {lane}: queue empty")
                    break
                claimed.add(unit["key"])
            try:
                outcome = run_unit(unit, lane, state)
            except Exception as e:  # noqa: BLE001
                lp = LOGS / f"{slug(unit['key'])}-a{unit['attempt']}.log"
                record_infra(unit["key"], lane, unit["attempt"], f"supervisor error: {type(e).__name__}: {e}",
                             log=str(lp), branch=f"agent/{slug(unit['key'])}",
                             agent_tail=lp.read_text(errors="replace")[-600:] if lp.exists() else "")
                outcome = "red"
            state[f"ratelimits_lane_{lane}"] = 0
            results.append(f"{unit['key']}={outcome}")
            log(f"lane {lane}: {unit['key']} -> {outcome}")
            state["claimed"].discard(unit["key"])
            if args.once:
                break

    threads = [threading.Thread(target=worker, args=(i + 1,), daemon=True) for i in range(args.lanes)]
    for t in threads:
        t.start()
    deadline = time.time() + max(0, (end - datetime.now(timezone.utc)).total_seconds()) + 1800
    for t in threads:
        t.join(timeout=max(1, deadline - time.time()))
    stop_active_scopes()
    closeout(args, "window ended" if not args.once else "single proof run")
    log("summary: " + ", ".join(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
