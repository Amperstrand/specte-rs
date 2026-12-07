from pathlib import Path

from rewrite.backends import MockBackend
from rewrite.ledger import Ledger, summarize
from rewrite.pipeline import discover, run_unit, run_units, write_inventory

from conftest import GOLDEN

GOOD = (GOLDEN / "test_calc.robot").read_text(encoding="utf-8")
# A plausible cheap-model mistake: a hallucinated keyword and a dropped assertion.
BAD = GOOD.replace("${sum}=    Add    ${2}    ${3}", "${sum}=    Verify Add    ${2}    ${3}").replace(
    "    Should Be Equal    ${sum}    ${5}\n", "")


def _calc(cfg):
    units, skipped = discover(cfg)
    assert skipped == []
    return [u for u in units if u.rel.endswith("test_calc.py")][0]


def test_repair_loop_reaches_done(cfg):
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    be = MockBackend([BAD, GOOD])
    r = run_unit(unit, cfg, be, ledger, "main")
    assert r["verdict"] == "done" and r["attempt"] == 1
    assert len(be.calls) == 2
    first_system, first_user = be.calls[0]
    assert "*** Settings ***" in first_user and "Source contract" in first_user
    assert "test_calc.py" in first_user and "## Example 1" in first_user
    repair_system, repair_user = be.calls[1]
    assert "GATE robot_dryrun" in repair_user and "No keyword with name 'Verify Add'" in repair_user
    assert "weakened_asserts" in repair_user and "missing_literal" in repair_user
    state = cfg.resolved_state_dir()
    assert (state / "out" / "examples" / "golden" / "test_calc.robot").read_text() == GOOD
    assert (state / "attempts" / f"{unit.file_stem}.main.0.reply.txt").exists()
    assert (state / "attempts" / f"{unit.file_stem}.main.1.robot").exists()
    kinds = [e["kind"] for e in ledger.events()]
    assert kinds.count("generate") == 2 and kinds.count("verdict") == 1
    st = summarize(ledger)
    assert st.total == 1 and st.by_verdict["done"] == 1 and st.repairs[1] == 1
    assert st.by_difficulty["simple"] == 1


def test_stuck_after_max_repairs(cfg):
    cfg.max_repairs = 2
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    be = MockBackend([BAD])
    r = run_unit(unit, cfg, be, ledger, "main")
    assert r["verdict"] == "stuck" and r["attempt"] == 2 and len(be.calls) == 3
    assert ledger.stuck_units("main") == {unit.id: ledger.stuck_units("main")[unit.id]}
    assert ledger.stuck_units("other") == {}
    st = summarize(ledger)
    assert st.by_gate["main"]["robot_dryrun"] == 1


def test_model_failure_is_recorded_and_not_confused_with_success(cfg):
    cfg.max_repairs = 0
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    r = run_unit(unit, cfg, MockBackend([]), ledger, "main")
    assert r["verdict"] == "stuck" and r["results"][0].name == "generate"
    out = cfg.resolved_state_dir() / "out"
    assert not out.exists() or not any(out.rglob("*.robot"))


def test_two_failed_calls_in_a_row_stop_the_unit(cfg):
    # A systematic failure (output budget spent thinking, auth, rate limit) must not be
    # retried until the repair budget is gone.
    cfg.max_repairs = 3
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    be = MockBackend([])
    r = run_unit(unit, cfg, be, ledger, "main")
    assert r["verdict"] == "stuck" and len(be.calls) == 2
    verdicts = [e for e in ledger.events() if e["kind"] == "verdict"]
    assert verdicts[-1]["reason"] == "model call failed 2 times in a row"


def test_one_failed_call_does_not_stop_the_unit(cfg):
    cfg.max_repairs = 3
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    be = MockBackend(["", GOOD])  # an empty reply, then a good one
    r = run_unit(unit, cfg, be, ledger, "main")
    assert r["verdict"] == "done" and r["attempt"] == 1 and len(be.calls) == 2


def test_resume_and_inventory(cfg):
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    units, skipped = discover(cfg)
    write_inventory(cfg, units, skipped, ledger)
    write_inventory(cfg, units, skipped, ledger)  # idempotent
    inv = [e for e in ledger.events() if e["kind"] == "inventory"]
    assert len(inv) == 2 and {e["difficulty"] for e in inv} == {"simple"}
    run_unit(unit, cfg, MockBackend([GOOD]), ledger, "main")
    assert set(ledger.done_units("main")) == {unit.id}
    assert ledger.done_units("b") == {}


def test_run_unit_leaves_the_shared_config_untouched(cfg):
    """Regression: `jobs > 1` runs units in threads. A unit that wrote its source path into the
    shared config made another unit's gates import from the wrong directory and compare against
    the wrong source file, so the path belongs to a per-unit copy."""
    unit = _calc(cfg)
    assert cfg.current_source_path is None
    r = run_unit(unit, cfg, MockBackend([GOOD]), Ledger(cfg.resolved_state_dir() / "ledger.jsonl"), "main")
    assert r["verdict"] == "done"
    assert cfg.current_source_path is None


def test_parallel_units_each_gate_their_own_source(cfg, monkeypatch):
    """With jobs=2 every dryrun is handed the path of the very unit it is gating."""
    from rewrite.gates import DryRunGate

    strutil = (GOLDEN / "test_strutil.robot").read_text(encoding="utf-8")
    reply = MockBackend(fn=lambda system, user: strutil if "test_strutil.py" in user else GOOD)
    seen: list[tuple[str, str]] = []
    original = DryRunGate.run

    def spy(self, src, text, c):
        seen.append((Path(src.path).name, Path(c.current_source_path).name))
        return original(self, src, text, c)

    monkeypatch.setattr(DryRunGate, "run", spy)
    units, _ = discover(cfg)
    assert len(units) == 2
    run_units(units, cfg, reply, Ledger(cfg.resolved_state_dir() / "ledger.jsonl"), "main",
              jobs=2, quiet=True)
    assert seen and all(gated == handed for gated, handed in seen)
    assert {gated for gated, _ in seen} == {"test_calc.py", "test_strutil.py"}


def test_failed_rerun_does_not_overwrite_a_done_output(cfg):
    """`rw land` copies out/ by ledger verdict: a later run that fails must not replace a
    candidate that passed every gate with one that did not."""
    unit = _calc(cfg)
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    run_unit(unit, cfg, MockBackend([GOOD]), ledger, "main")
    out = cfg.resolved_state_dir() / "out" / "examples" / "golden" / "test_calc.robot"
    assert out.read_text(encoding="utf-8") == GOOD
    r = run_unit(unit, cfg, MockBackend([BAD]), ledger, "rerun")
    assert r["verdict"] == "stuck"
    assert out.read_text(encoding="utf-8") == GOOD
    # Attempt artifacts are kept per label: <stem>.<label>.<attempt>.robot
    names = sorted(p.name for p in (cfg.resolved_state_dir() / "attempts").glob("*.robot"))
    got = sorted((n.rsplit(".", 2)[0].rsplit(".", 1)[-1], n.rsplit(".", 2)[1]) for n in names)
    assert got == [("main", "0"), ("rerun", "0"), ("rerun", "1"), ("rerun", "2"), ("rerun", "3")]
