"""Gates for a software port into Rust. Each returns a GateResult; none call a model."""

from __future__ import annotations

import re
import subprocess

from .contracts_rs import check_port_parity, parse_rust
from .extract import extract_rust
from .gates import GateResult
from .rustcrate import cargo, crate_dir, write_crate
from . import vectors

ERROR_LINE = re.compile(r": error(?:\[E\d+\])?:|^error(?:\[E\d+\])?:|\berror\[\w+\]")
FAILED_TEST = re.compile(r"^test (\S+) \.\.\. FAILED\s*$", re.M)
RESULT_LINE = re.compile(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored")


def _tail(proc, n: int = 1500) -> str:
    return ((proc.stdout or "") + "\n" + (proc.stderr or ""))[-n:]


def _run_cargo(args, cfg, timeout):
    try:
        return cargo(args, crate_dir(cfg), cfg, timeout), None
    except FileNotFoundError as e:
        return None, f"cargo not runnable: {e}"
    except subprocess.TimeoutExpired:
        return None, f"cargo {args[0]} timed out after {timeout}s"


class RustCompileGate:
    """`cargo check` on a scratch crate whose lib is the candidate. The compiler's own
    messages, with line and column, are the repair prompt."""

    name = "rust_compile"

    def run(self, port, text, cfg) -> GateResult:
        clean, why = extract_rust(text)
        if clean is None:
            return GateResult(self.name, False, f"no Rust file: {why}", [why])
        write_crate(crate_dir(cfg), clean, cfg)
        proc, problem = _run_cargo(["check", "-q", "--message-format=short"], cfg, cfg.rust_timeout)
        if proc is None:
            return GateResult(self.name, False, problem, [problem])
        if proc.returncode == 0:
            return GateResult(self.name, True, "cargo check clean")
        errors = []
        for ln in (proc.stdout + "\n" + proc.stderr).splitlines():
            ln = re.sub(r"\x1b\[[0-9;]*m", "", ln).strip()
            if ERROR_LINE.search(ln) and ln not in errors:
                errors.append(ln[:300])
        if not errors:
            errors = [_tail(proc).strip()[-400:]]
        return GateResult(self.name, False, f"cargo check reported {len(errors)} error(s)", errors[:25],
                          excerpt=_tail(proc))


class PortContractGate:
    """Every function, class and constant of the module has a counterpart with the same
    name; every test is ported or declared omitted with a reason."""

    name = "contract"

    def run(self, port, text, cfg) -> GateResult:
        clean, why = extract_rust(text)
        if clean is None:
            return GateResult(self.name, False, f"no Rust file: {why}", [why])
        rust = parse_rust(clean)
        vs = check_port_parity(port, rust, clean)
        errors = [v for v in vs if v.severity == "error"]
        warnings = [v.line() for v in vs if v.severity == "warning"]
        return GateResult(self.name, not errors, "contract preserved" if not errors
                          else f"{len(errors)} contract violation(s)", [v.line() for v in errors][:25], warnings[:15])


class RustTestGate:
    """`cargo test`: the ported tests must pass. Fails with each test's own panic message."""

    name = "rust_test"
    requires = "rust_compile"

    def run(self, port, text, cfg) -> GateResult:
        clean, why = extract_rust(text)
        if clean is None:
            return GateResult(self.name, False, f"no Rust file: {why}", [why])
        write_crate(crate_dir(cfg), clean, cfg)
        proc, problem = _run_cargo(["test"], cfg, cfg.rust_timeout)
        if proc is None:
            return GateResult(self.name, False, problem, [problem])
        out = proc.stdout + "\n" + proc.stderr
        failed = FAILED_TEST.findall(out)
        if proc.returncode == 0:
            return GateResult(self.name, True, "cargo test passes")
        violations = []
        for name in failed[:20]:
            m = re.search(r"---- " + re.escape(name) + r" stdout ----\n(.*?)(?:\nnote:|\nfailures:|\Z)", out, re.S)
            message = ""
            if m:
                lines = [ln.strip() for ln in m.group(1).splitlines() if ln.strip()]
                for i, ln in enumerate(lines):
                    if "panicked at" in ln:
                        message = " | ".join([ln.split("panicked at", 1)[1].strip(" :")] + lines[i + 1:i + 4])
                        break
                if not message:
                    message = " | ".join(lines[:3])
            violations.append(f"test '{name}' FAILED: {message}"[:400])
        if not violations:
            violations = [ln.strip()[:300] for ln in out.splitlines() if ERROR_LINE.search(ln)][:10] or \
                         [_tail(proc).strip()[-400:]]
        return GateResult(self.name, False, f"{len(failed) or len(violations)} failing test(s)", violations,
                          excerpt=_tail(proc))


class DifferentialGate:
    """Replays calls recorded from the legacy Python module against the port. The
    recordings come from the legacy implementation only; the model never saw them."""

    name = "differential"
    requires = "rust_compile"

    def run(self, port, text, cfg) -> GateResult:
        clean, why = extract_rust(text)
        if clean is None:
            return GateResult(self.name, False, f"no Rust file: {why}", [why])
        try:
            ok, violations, warnings, summary = vectors.compare(cfg, port, clean)
        except Exception as e:  # a harness bug must become a recorded failure, not a lost run
            return GateResult(self.name, False, f"differential gate crashed: {type(e).__name__}: {e}",
                              [f"differential gate crashed: {type(e).__name__}: {e}"])
        return GateResult(self.name, ok, summary, violations, warnings[:15])
