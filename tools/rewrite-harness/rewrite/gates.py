"""Mechanical gates. Each returns a GateResult; none call a model."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .contracts import RobotContract, SourceContract, check_parity, parse_robot
from .extract import extract_robot


@dataclass
class GateResult:
    name: str
    ok: bool
    summary: str
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    excerpt: str = ""

    def to_dict(self) -> dict:
        return {"gate": self.name, "ok": self.ok, "summary": self.summary,
                "violations": self.violations, "warnings": self.warnings}


class Gate(Protocol):
    name: str

    def run(self, src: SourceContract, text: str, cfg) -> GateResult: ...


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def parse_robot_output(xml: Path) -> tuple[list[str], list[str]]:
    """(errors, warnings) from a Robot output.xml: ERROR/WARN messages and
    failed test cases with their failure text. The failure text is the most
    useful thing a repair prompt can contain."""
    errors: list[str] = []
    warnings: list[str] = []
    if not xml.exists():
        return errors, warnings
    try:
        root = ET.parse(xml).getroot()
    except ET.ParseError:
        return errors, warnings
    for msg in root.iter("msg"):
        text = (msg.text or "").strip().replace("\n", " | ")
        if msg.get("level") == "ERROR":
            errors.append(text[:400])
        elif msg.get("level") == "WARN":
            warnings.append(text[:300])
    for test in root.iter("test"):
        status = test.find("status")
        if status is not None and status.get("status") == "FAIL":
            text = (status.text or "").strip().replace("\n", " | ")
            errors.append(f"test '{test.get('name')}': {text}"[:500])
    return errors[:40], warnings[:20]


def _tail(proc, n: int = 1500) -> str:
    return ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-n:]


def _env(cfg) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("ROBOT_SYSLOG_FILE", "NONE")
    return env


def _pythonpath(cfg) -> list[str]:
    root = getattr(cfg, "root", None)
    out = []
    if getattr(cfg, "current_source_path", None):
        out.append(str(Path(cfg.current_source_path).parent))
    for p in cfg.robot_pythonpath:
        q = Path(p)
        out.append(str(q if q.is_absolute() or root is None else Path(root) / q))
    return out


# --------------------------------------------------------------------------- #
# Gates
# --------------------------------------------------------------------------- #

class DryRunGate:
    """`robot --dryrun`: syntax, imports and keyword resolution, which is
    exactly what a hallucinated keyword breaks. ERROR text is fed back
    verbatim to the model; deprecation warnings only warn."""

    name = "robot_dryrun"
    requires = None

    def run(self, src, text, cfg) -> GateResult:
        clean, reason = extract_robot(text)
        if clean is None:
            return GateResult(self.name, False, f"no Robot file: {reason}", [reason])
        with tempfile.TemporaryDirectory(prefix="rw-dryrun-") as td:
            robot_file = Path(td) / "candidate.robot"
            robot_file.write_text(clean, encoding="utf-8")
            out = Path(td) / "out"
            cmd = list(cfg.resolved_robot_cmd()) + [
                "--dryrun", "--outputdir", str(out), "--log", "NONE", "--report", "NONE",
                "--console", "none",
            ]
            for p in _pythonpath(cfg):
                cmd += ["--pythonpath", p]
            cmd.append(str(robot_file))
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg.gate_timeout,
                                      cwd=td, env=_env(cfg))
            except FileNotFoundError as e:
                return GateResult(self.name, False, f"robot not runnable: {e}", [str(e)])
            except subprocess.TimeoutExpired:
                return GateResult(self.name, False, f"dryrun timed out after {cfg.gate_timeout}s",
                                  ["dryrun timed out"])
            errors, warnings = parse_robot_output(out / "output.xml")
            if proc.returncode != 0 and not errors:
                tail = _tail(proc)
                errors = [f"robot exited with {proc.returncode}: {tail.strip()[-400:]}"]
        ok = proc.returncode == 0 and not errors
        return GateResult(self.name, ok, "dryrun clean" if ok else f"dryrun reported {len(errors)} error(s)",
                          errors, warnings)


class ContractGate:
    """Parity between the AST-derived source contract and the parsed Robot file."""

    name = "contract"

    def run(self, src, text, cfg) -> GateResult:
        clean, reason = extract_robot(text)
        if clean is None:
            return GateResult(self.name, False, f"no Robot file: {reason}", [reason])
        rc: RobotContract = parse_robot(clean, asserting_keywords=cfg.asserting_keywords)
        vs = check_parity(src, rc, name_transform=cfg.name_transform,
                          allow_extra_tests=cfg.allow_extra_tests)
        errors = [v for v in vs if v.severity == "error"]
        warnings = [v.line() for v in vs if v.severity == "warning"]
        return GateResult(self.name, not errors,
                          "contract preserved" if not errors else f"{len(errors)} contract violation(s)",
                          [v.line() for v in errors], warnings)


class RobotidyGate:
    name = "robotidy"

    def run(self, src, text, cfg) -> GateResult:
        clean, reason = extract_robot(text)
        if clean is None:
            return GateResult(self.name, False, f"no Robot file: {reason}", [reason])
        with tempfile.TemporaryDirectory(prefix="rw-tidy-") as td:
            f = Path(td) / "candidate.robot"
            f.write_text(clean, encoding="utf-8")
            cmd = list(cfg.resolved_robotidy_cmd()) + ["--check", "--no-color", str(f)]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg.gate_timeout, cwd=td)
            except FileNotFoundError as e:
                return GateResult(self.name, False, f"robotidy not runnable: {e}", [str(e)])
        if proc.returncode == 0:
            return GateResult(self.name, True, "robotidy clean")
        errs = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip()][:40]
        return GateResult(self.name, False, f"robotidy reported {len(errs)} issue(s)", errs,
                          excerpt=(proc.stderr or "")[-1500:])


class RunGate:
    """Optional behavioural gate: the migrated suite must pass, and if a source
    command is configured, both sides must agree on pass/fail.

    The candidate is written under <state>/run/<rel>.robot and executed with
    cwd=root, so relative paths in run_cmd resolve exactly as they do for a
    developer, and PYTHONPATH carries the source file's directory so a
    `Library    utils.py` import resolves. Robot's own output.xml supplies the
    per-test failure messages for the repair prompt."""

    name = "run"
    requires = "robot_dryrun"  # no point executing a file that does not even dryrun

    def run(self, src, text, cfg) -> GateResult:
        clean, reason = extract_robot(text)
        if clean is None:
            return GateResult(self.name, False, f"no Robot file: {reason}", [reason])
        root = Path(cfg.root).resolve()
        src_path = Path(cfg.current_source_path).resolve() if cfg.current_source_path else None
        try:
            rel = src_path.relative_to(root).with_suffix(".robot") if src_path else Path("candidate.robot")
        except ValueError:
            rel = Path("candidate.robot")
        target = cfg.resolved_state_dir() / "run" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(clean, encoding="utf-8")

        env = _env(cfg)
        pp = [p for p in _pythonpath(cfg) if p]
        if pp:
            env["PYTHONPATH"] = os.pathsep.join(pp + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        with tempfile.TemporaryDirectory(prefix="rw-run-") as td:
            # Robot reads default options from the environment; keeps output.xml out of the repo.
            env["ROBOT_OPTIONS"] = (env.get("ROBOT_OPTIONS", "") + f" --outputdir {td}").strip()
            cmd = [p.replace("{file}", str(target)) for p in cfg.run_cmd]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg.run_timeout,
                                      cwd=str(root), env=env)
            except FileNotFoundError as e:
                return GateResult(self.name, False, f"run_cmd not runnable: {e}", [str(e)])
            except subprocess.TimeoutExpired:
                return GateResult(self.name, False, f"migrated suite timed out after {cfg.run_timeout}s",
                                  ["run timed out"])
            errors, warnings = parse_robot_output(Path(td) / "output.xml")
        if proc.returncode != 0 and not errors:
            errors = [f"exit {proc.returncode}: {_tail(proc).strip()[-400:]}"]
        target_ok = proc.returncode == 0
        src_ok = None
        if cfg.source_run_cmd and src_path:
            scmd = [p.replace("{path}", str(src_path)) for p in cfg.source_run_cmd]
            try:
                sproc = subprocess.run(scmd, capture_output=True, text=True, timeout=cfg.run_timeout,
                                       cwd=str(root), env=env)
                src_ok = sproc.returncode == 0
            except (FileNotFoundError, subprocess.TimeoutExpired) as e:
                warnings.append(f"source run failed to execute: {e}")
        if not target_ok:
            return GateResult(self.name, False, "migrated suite did not pass", errors, warnings,
                              excerpt=_tail(proc))
        if src_ok is False:
            return GateResult(self.name, False,
                              "migrated suite passes but the source test fails; verdicts differ",
                              ["source fails, target passes"], warnings)
        return GateResult(self.name, True, "migrated suite passes", [], warnings)


DEFAULT_GATES = (DryRunGate, ContractGate)
