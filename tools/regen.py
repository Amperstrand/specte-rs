#!/usr/bin/env python3
"""Run or check the generated-file chain in its single canonical order.

Canonical order:
  spec -> rendered -> robot -> gate run -> port map -> legacy map -> obligations

Usage:
  .venv/bin/python tools/regen.py --check
  .venv/bin/python tools/regen.py --write
  .venv/bin/python tools/regen.py --write --require-port-map
  .venv/bin/python tools/regen.py --write --journal --accept-additions
  .venv/bin/python tools/regen.py --dry-run --write

Without a mode flag, --check is the default.

Rendered reading:
  port/rendered.json is written by the test `rendered` of specte-render: what the panel draws
  of every template of the spec, read from the code that draws. tools/rendered.py runs that
  test with cargo on the host target (rust/board/target, or CARGO_TARGET_DIR when the
  environment sets it); --check runs it too, so on a shared build host wrap this command
  with `heavy`. The port map and the legacy map read the file.

Port map evidence:
  port/map.json is proven only by a full gate run (tools/gate.sh all), which
  writes build/robot-{spec,legacy}/output.xml and build/loopback-shadow/result.json.
  In default --write mode, if one of them is absent, tools/gen_port_map.py is skipped with a warning
  and the rest of the chain runs. Pass --require-port-map (e.g. in the gate
  worktree after tools/gate.sh all) to refuse with exit code 2 when gate
  evidence is absent, or --skip-port-map to leave port/map.json untouched even
  when build/ holds prior gate outputs.

Stand-in journal:
  --journal forwards --journal to tools/obligations.py, which runs
  `cargo test -p specte-model --test stories` using CARGO_TARGET_DIR if set
  (otherwise build/cargo-target). On a shared build host, wrap the command
  with `heavy` when running alongside other cargo builds.
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]

GATE_EVIDENCE: tuple[str, ...] = (
    "build/robot-spec/output.xml",
    "build/robot-legacy/output.xml",
    "build/loopback-shadow/result.json",
)


@dataclass(frozen=True)
class ChainLink:
    name: str
    outputs: str
    write_script: str | None = None
    write_args: tuple[str, ...] = ()
    check_script: str | None = None
    check_args: tuple[str, ...] = ()
    gate_check_script: str | None = None
    gate_check_args: tuple[str, ...] = ()
    needs_gate: bool = False
    in_summary: bool = True


CHAIN: tuple[ChainLink, ...] = (
    ChainLink("spec", "rust/model/spec.json", "tools/compile_spec.py", (), "tools/compile_spec.py", ("--check",)),
    ChainLink("rendered", "port/rendered.json", "tools/rendered.py", ("--write",), "tools/rendered.py", ("--check",)),
    ChainLink("robot", "tests/robot/", "tools/gen_robot.py", (), "tools/gen_robot.py", ("--check",)),
    ChainLink("gate run", "build/robot-{spec,legacy}/output.xml, build/loopback-shadow/result.json"),
    ChainLink(
        "port map", "port/map.json", "tools/gen_port_map.py", (),
        "tools/port_map.py", ("--check",), "tools/gen_port_map.py", ("--check",), needs_gate=True,
    ),
    ChainLink("legacy map", "spec/legacy-map.json", "tools/legacy_map.py", ("--write",), "tools/legacy_map.py", ("--check",)),
    ChainLink(
        "obligations", "port/obligations.json, docs/coordination/OBLIGATIONS.md",
        "tools/obligations.py", ("--write",), "tools/obligations.py", ("--check",),
    ),
    ChainLink(
        "host session matrix", "docs/research/experiments/2026-12-10-host-session-matrix/python-spec-model.md",
        check_script="tools/host_session_matrix.py", check_args=("--check",), in_summary=False,
    ),
)

CHAIN_ORDER: str = " -> ".join(link.name for link in CHAIN if link.in_summary)


class Refused(Exception):
    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Step:
    phase: str
    name: str
    script: str
    args: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    steps: tuple[Step, ...]
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


Runner = Callable[[list[str], Path], RunResult]


def missing_gate_evidence(root: Path) -> list[str]:
    return [rel for rel in GATE_EVIDENCE if not (root / rel).is_file()]


def resolve_python(root: Path) -> str:
    venv_python = root / ".venv" / "bin" / "python"
    return str(venv_python) if venv_python.is_file() else sys.executable


def display_python(python: str, root: Path) -> str:
    try:
        return str(Path(python).relative_to(root))
    except ValueError:
        return python


def format_cmd(python: str, step: Step, root: Path) -> str:
    return shlex.join([display_python(python, root), step.script, *step.args])


def default_runner(cmd: list[str], cwd: Path) -> RunResult:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return RunResult(proc.returncode, proc.stdout, proc.stderr)


def build_plan(
    root: Path,
    *,
    write: bool = False,
    journal: bool = False,
    accept_additions: bool = False,
    require_port_map: bool = False,
    skip_port_map: bool = False,
) -> Plan:
    missing = missing_gate_evidence(root)
    gate_present = not missing
    if require_port_map and not gate_present:
        raise Refused(
            "gate evidence under build/ is absent "
            f"(missing: {', '.join(missing)}); run `tools/gate.sh all` first so "
            "port/map.json can be proven and checked.",
            code=2,
        )

    steps: list[Step] = []
    notes: list[str] = []

    if write:
        for link in CHAIN:
            if link.write_script is None:
                continue
            if link.needs_gate:
                if skip_port_map:
                    notes.append("skipping tools/gen_port_map.py (--skip-port-map); port/map.json left unchanged.")
                    continue
                if not gate_present:
                    notes.append(
                        "skipping tools/gen_port_map.py: gate evidence under build/ "
                        f"is absent (missing: {', '.join(missing)}). Continuing with legacy_map and obligations. "
                        "If stories or states changed, run `tools/gate.sh all` in the gate worktree and re-run "
                        "`tools/regen.py --write --require-port-map` to update port/map.json."
                    )
                    continue
            w_args = list(link.write_args)
            if link.name == "obligations":
                w_args = []
                if journal:
                    w_args.append("--journal")
                    target_dir = os.environ.get("CARGO_TARGET_DIR")
                    if target_dir:
                        notes.append(f"--journal enabled: obligations.py runs cargo test using CARGO_TARGET_DIR={target_dir}.")
                    else:
                        notes.append(
                            "--journal enabled: obligations.py runs cargo test using build/cargo-target "
                            "(set CARGO_TARGET_DIR or wrap with `heavy` on a shared build host)."
                        )
                w_args.extend(link.write_args)
                if accept_additions:
                    w_args.append("--accept-additions")
            steps.append(Step("write", link.name, link.write_script, tuple(w_args)))

    for link in CHAIN:
        if link.check_script:
            steps.append(Step("check", link.name, link.check_script, link.check_args))
        if link.gate_check_script and gate_present and not skip_port_map:
            steps.append(Step("check", f"{link.name} (gate evidence)", link.gate_check_script, link.gate_check_args))

    return Plan(steps=tuple(steps), notes=tuple(notes))


def _emit(stream, text: str) -> None:
    if text:
        stream.write(text if text.endswith("\n") else text + "\n")


def run_plan(
    plan: Plan,
    root: Path,
    python: str,
    *,
    dry_run: bool = False,
    accept_additions: bool = False,
    runner: Runner = default_runner,
) -> int:
    for note in plan.notes:
        print(f"note: {note}")
    if dry_run:
        print(f"chain: {CHAIN_ORDER}")
        for i, step in enumerate(plan.steps, 1):
            print(f"{i}. [{step.phase}] {format_cmd(python, step, root)}")
        return 0

    check_failures: list[tuple[Step, int]] = []
    check_count = 0

    for step in plan.steps:
        cmd = [python, step.script, *step.args]
        shown = format_cmd(python, step, root)
        print(f"== [{step.phase}] {step.name}: {shown}")
        res = runner(cmd, root)
        _emit(sys.stdout, res.stdout)
        _emit(sys.stderr, res.stderr)

        if step.phase == "write":
            if res.returncode != 0:
                print(f"regen: FAILED at write step '{step.name}' ({shown}, exit {res.returncode})", file=sys.stderr)
                if step.script == "tools/obligations.py":
                    if not accept_additions and (res.returncode == 1 or "--accept-additions" in res.stderr):
                        print(
                            "regen: obligations.py refused new obligations; inspect the additions "
                            "above and re-run with --accept-additions if they are intentional.",
                            file=sys.stderr,
                        )
                    elif "--journal" in res.stderr:
                        print(
                            "regen: obligations.py refused the stand-in journal; re-run with "
                            "--write --journal to record it again.",
                            file=sys.stderr,
                        )
                print(f"regen: canonical chain order: {CHAIN_ORDER}", file=sys.stderr)
                return res.returncode
        else:
            check_count += 1
            if res.returncode != 0:
                check_failures.append((step, res.returncode))

    if check_failures:
        failed = ", ".join(f"{step.name} (exit {rc})" for step, rc in check_failures)
        print(f"regen: FAILED check step(s): {failed}", file=sys.stderr)
        print(f"regen: canonical chain order: {CHAIN_ORDER}", file=sys.stderr)
        return check_failures[0][1]

    print(f"regen: OK ({check_count} checks passed; chain: {CHAIN_ORDER})")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=f"Regenerate or verify the generated-file chain in canonical order: {CHAIN_ORDER}."
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="run all checks in canonical order without modifying files (default)")
    mode.add_argument("--write", action="store_true", help="run generators in canonical order, then run all checks")
    ap.add_argument("--dry-run", action="store_true", help="print the exact commands that would run without executing them")
    port_map = ap.add_mutually_exclusive_group()
    port_map.add_argument("--require-port-map", action="store_true", help="refuse with exit code 2 if a file of the gate evidence under build/ is absent")
    port_map.add_argument("--skip-port-map", action="store_true", help="skip tools/gen_port_map.py even if gate evidence exists under build/")
    ap.add_argument("--journal", action="store_true", help="forward --journal to tools/obligations.py during --write (runs cargo test)")
    ap.add_argument("--accept-additions", action="store_true", help="forward --accept-additions to tools/obligations.py during --write (never implicit)")
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root directory (default: checkout containing this script)")
    args = ap.parse_args(argv)
    if not args.write:
        if args.journal:
            ap.error("--journal requires --write")
        if args.accept_additions:
            ap.error("--accept-additions requires --write")
    return args


def main(argv: list[str] | None = None, *, runner: Runner = default_runner) -> int:
    args = parse_args(argv)
    root = args.root.resolve()
    python = resolve_python(root)
    try:
        plan = build_plan(
            root,
            write=args.write,
            journal=args.journal,
            accept_additions=args.accept_additions,
            require_port_map=args.require_port_map,
            skip_port_map=args.skip_port_map,
        )
    except Refused as err:
        print(f"regen: refused: {err}", file=sys.stderr)
        print(f"regen: canonical chain order: {CHAIN_ORDER}", file=sys.stderr)
        return err.code
    return run_plan(plan, root, python, dry_run=args.dry_run, accept_additions=args.accept_additions, runner=runner)


if __name__ == "__main__":
    sys.exit(main())
