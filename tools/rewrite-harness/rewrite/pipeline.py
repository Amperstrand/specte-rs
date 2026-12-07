"""The loop: inventory -> generate -> gates -> repair -> verdict -> ledger.

Generic over the migration (see migration.py): the migration says what a unit is, what the
model is told, what is checked and how the artifact is extracted. Everything here is
bookkeeping that is the same for every rewrite."""

from __future__ import annotations

import concurrent.futures as cf
import copy
import hashlib
import re
from pathlib import Path

from .backends import Completion, make_backend
from .config import BackendConfig, Config
from .gates import GateResult
from .ledger import Ledger
from .migration import (Unit, context_block, count_asserts, count_tests, get_migration, golden_block)

_PLACEHOLDER = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #

def discover(cfg: Config) -> tuple[list[Unit], list[tuple[str, str]]]:
    """(units, skipped[(rel, reason)]) for the configured migration."""
    from pathlib import Path as _P
    return get_migration(cfg.migration).discover(_P(cfg.root).resolve(), cfg)


# --------------------------------------------------------------------------- #
# Prompts
# --------------------------------------------------------------------------- #

def render(template: str, variables: dict) -> str:
    """One pass: substituted text is never rescanned, so a source that itself contains
    `{{name}}` stays intact."""
    def sub(m):
        if m.group(1) not in variables:
            return m.group(0)
        value = variables[m.group(1)]
        return "" if value is None else str(value)
    return _PLACEHOLDER.sub(sub, template)


def load_template(cfg: Config, name: str) -> tuple[str, str]:
    p = get_migration(cfg.migration).template_path(cfg, name)
    text = p.read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def prompt_hash(cfg: Config, sys_h: str, mig_h: str, rep_h: str) -> str:
    blob = "|".join([sys_h, mig_h, rep_h, get_migration(cfg.migration).fingerprint(cfg)])
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def build_migrate(cfg: Config, unit: Unit, system_tpl: str, migrate_tpl: str) -> tuple[str, str]:
    m = get_migration(cfg.migration)
    system = render(system_tpl, m.system_vars(cfg, unit))
    variables = {
        "source_path": unit.rel,
        "source": unit.text,
        "contract": m.describe(unit),
        "context_block": context_block(cfg),
        "golden_block": golden_block(cfg),
        "extra_sources": m.extra_block(unit),
        **m.prompt_vars(cfg, unit),
    }
    return system, render(migrate_tpl, variables)


def build_repair(cfg: Config, unit: Unit, candidate: str, feedback: str, system_tpl: str,
                 repair_tpl: str) -> tuple[str, str]:
    m = get_migration(cfg.migration)
    system = render(system_tpl, m.system_vars(cfg, unit))
    variables = {
        "source_path": unit.rel,
        "feedback": feedback,
        "candidate": candidate,
        "source": unit.text,
        "contract": m.describe(unit),
        "extra_sources": m.extra_block(unit),
        **m.repair_vars(cfg, unit),
    }
    return system, render(repair_tpl, variables)


def format_feedback(results: list[GateResult], max_chars: int = 3500) -> str:
    lines: list[str] = []
    for r in results:
        if r.ok:
            continue
        lines.append(f"GATE {r.name}: {r.summary}")
        for v in r.violations[:25]:
            lines.append(f"- {v}")
        for w in r.warnings[:10]:
            lines.append(f"- (warning) {w}")
        if not r.violations and r.excerpt:
            lines.append(r.excerpt[:1500])
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n- [... truncated ...]"
    return text


# --------------------------------------------------------------------------- #
# The loop
# --------------------------------------------------------------------------- #

def _safe_label(label: str) -> str:
    """Label as a filename fragment, so A/B runs keep their attempt artifacts apart."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", label) or "main"


# Consecutive failed model calls after which a unit is given up on.
MAX_FAILED_CALLS = 2


def run_gates(unit: Unit, gates: list, text: str, cfg: Config) -> list[GateResult]:
    """Run the gates in order. A gate that declares `requires` is skipped (and counts as
    failed) when the gate it depends on did not pass."""
    results: list[GateResult] = []
    passed: dict[str, bool] = {}
    for g in gates:
        requires = getattr(g, "requires", None)
        if requires and not passed.get(requires, False):
            results.append(GateResult(g.name, False, f"skipped: gate '{requires}' did not pass", []))
            passed[g.name] = False
            continue
        try:
            r = g.run(unit.contract, text, cfg)
        except Exception as e:  # a gate bug must become a recorded failure, not a lost run
            r = GateResult(g.name, False, f"gate crashed: {type(e).__name__}: {e}",
                           [f"gate crashed: {type(e).__name__}: {e}"])
        results.append(r)
        passed[g.name] = r.ok
    return results


def run_unit(unit: Unit, cfg: Config, backend, ledger: Ledger, label: str, max_repairs: int | None = None) -> dict:
    max_repairs = cfg.max_repairs if max_repairs is None else max_repairs
    state = cfg.resolved_state_dir()
    out_dir, att_dir = state / "out", state / "attempts"
    out_dir.mkdir(parents=True, exist_ok=True)
    att_dir.mkdir(parents=True, exist_ok=True)
    # Gates read the unit's source path off the config. Units run in threads (jobs > 1), so the
    # path goes on a per-unit shallow copy: on the shared object one unit's gate saw another
    # unit's source file.
    cfg = copy.copy(cfg)
    cfg.current_source_path = str(unit.path)
    m = get_migration(cfg.migration)

    try:  # the oracle is recorded before anything is generated, from the legacy side only
        m.prepare(cfg, unit, ledger, label)
    except Exception as e:
        ledger.append({"kind": "oracle", "unit": unit.id, "label": label,
                       "error": f"{type(e).__name__}: {e}"})

    sys_tpl, sys_h = load_template(cfg, cfg.system_template)
    mig_tpl, mig_h = load_template(cfg, cfg.migrate_template)
    rep_tpl, rep_h = load_template(cfg, cfg.repair_template)
    thash = prompt_hash(cfg, sys_h, mig_h, rep_h)
    stem = f"{unit.file_stem}.{_safe_label(label)}"
    gates = m.gates(cfg)

    system, user = build_migrate(cfg, unit, sys_tpl, mig_tpl)
    attempt, candidate, results = 0, "", []
    verdict, reason = "stuck", None
    comp = Completion()
    last_gated = ("", [])  # the last reply that could be gated, with its gate results
    failed_calls = 0
    while True:
        if attempt > 0 and last_gated[0]:
            # repair: the gate output of the last real candidate, verbatim
            system, user = build_repair(cfg, unit, last_gated[0], format_feedback(last_gated[1]), sys_tpl, rep_tpl)
        elif attempt > 0:
            # the model call itself failed (timeout, empty reply): ask for the same task again
            system, user = build_migrate(cfg, unit, sys_tpl, mig_tpl)
        comp = backend.complete(system, user)
        ledger.append({"kind": "generate", "unit": unit.id, "label": label, "attempt": attempt,
                       "model": comp.model, "template": thash, "seconds": round(comp.seconds, 2),
                       "tokens_in": comp.tokens_in, "tokens_out": comp.tokens_out, "tools": comp.tools,
                       "error": comp.error})
        (att_dir / f"{stem}.{attempt}.reply.txt").write_text(
            f"# system\n{system}\n\n# user\n{user}\n\n# reply (error={comp.error})\n{comp.text}",
            encoding="utf-8")
        clean = None
        if not comp.ok:
            failed_calls += 1
            results = [GateResult("generate", False, f"model call failed: {comp.error or 'empty reply'}",
                                  [comp.error or "empty reply"])]
            if failed_calls >= MAX_FAILED_CALLS:
                # Two failed calls in a row are systematic (output budget spent thinking,
                # auth, rate limit): repeating the task burns the budget for nothing.
                verdict, reason = "stuck", f"model call failed {failed_calls} times in a row"
                break
        else:
            failed_calls = 0
            candidate = comp.text
            clean, why = m.extract(candidate)
            if clean is None:
                results = [GateResult("extract", False, f"reply did not contain a {unit.target_suffix} "
                                                        f"file: {why}", [why])]
            else:
                (att_dir / f"{stem}.{attempt}{unit.target_suffix}").write_text(clean, encoding="utf-8")
                results = run_gates(unit, gates, clean, cfg)
                last_gated = (candidate, results)
                for r in results:
                    ledger.append({"kind": "gate", "unit": unit.id, "label": label, "attempt": attempt,
                                   **r.to_dict()})
        if comp.ok and results and all(r.ok for r in results):
            verdict = "done"
            # Only a candidate that passed every gate is written to out/: `rw land` copies from
            # there by ledger verdict, so a later failing re-run must not replace a done file.
            # Every attempt, passing or not, stays under attempts/ for inspection.
            target = out_dir / unit.out_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(clean, encoding="utf-8")
            break
        if attempt >= max_repairs:
            verdict = "stuck"
            reason = results[0].name if results else "?"
            break
        attempt += 1

    ledger.append({"kind": "verdict", "unit": unit.id, "label": label, "verdict": verdict, "attempt": attempt,
                   "model": comp.model, "template": thash, "rel": unit.rel, "out_rel": unit.out_rel,
                   "migration": m.name, "difficulty": unit.difficulty,
                   "out": str(out_dir / unit.out_rel) if verdict == "done" else None, "reason": reason})
    return {"unit": unit, "verdict": verdict, "attempt": attempt, "results": results, "candidate": candidate}


def run_units(units: list[Unit], cfg: Config, backend, ledger: Ledger, label: str, jobs: int | None = None,
              quiet: bool = False) -> list[dict]:
    jobs = jobs or cfg.jobs
    results: list[dict] = []
    if jobs <= 1:
        for u in units:
            r = run_unit(u, cfg, backend, ledger, label)
            results.append(r)
            if not quiet:
                _print_result(r)
        return results
    with cf.ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = [ex.submit(run_unit, u, cfg, backend, ledger, label) for u in units]
        for f in cf.as_completed(futs):
            r = f.result()
            results.append(r)
            if not quiet:
                _print_result(r)
    return results


def _print_result(r: dict) -> None:
    u: Unit = r["unit"]
    tail = "" if r["verdict"] == "done" else " | " + "; ".join(x.summary for x in r["results"] if not x.ok)
    print(f"[{r['verdict']}] {u.rel} attempts={r['attempt'] + 1}{tail}", flush=True)


def write_inventory(cfg: Config, units: list[Unit], skipped: list[tuple[str, str]], ledger: Ledger) -> None:
    seen = {e["unit"] for e in ledger.events() if e.get("kind") == "inventory"}
    for u in units:
        if u.id not in seen:
            ledger.append({"kind": "inventory", "unit": u.id, "rel": u.rel, "label": None,
                           "difficulty": u.difficulty, "tests": count_tests(u.contract),
                           "asserts": count_asserts(u.contract), "reasons": u.reasons,
                           "migration": cfg.migration})
    for rel, why in skipped:
        if f"{rel}#{why}" not in seen:
            ledger.append({"kind": "skip", "unit": f"{rel}#{why}", "rel": rel, "label": None, "reason": why})


def backend_for(cfg: Config) -> tuple[object, str]:
    return make_backend(cfg.backend, cwd=str(cfg.root)), cfg.backend.name


def override_backend(cfg: Config, args) -> Config:
    """Apply CLI overrides (--backend/--model/--provider/--variant) to cfg.backend."""
    be: BackendConfig = BackendConfig(**{k: v for k, v in cfg.backend.__dict__.items()})
    if getattr(args, "backend", None):
        be.name = args.backend
    if getattr(args, "model", None):
        be.model = args.model
    if getattr(args, "provider", None):
        be.provider = args.provider
    if getattr(args, "variant", None):
        be.variant = args.variant
    cfg.backend = be
    return cfg
