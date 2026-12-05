import pytest

from rewrite.contracts import extract_source
from rewrite.extract import extract_robot
from rewrite.gates import ContractGate, DryRunGate, RunGate

from conftest import GOLDEN, ROOT

GOLDEN_TEXT = (GOLDEN / "test_calc.robot").read_text(encoding="utf-8")


def test_extract_from_fence_with_prose():
    reply = ("Sure! Here is the file:\n\n```robotframework\n" + GOLDEN_TEXT + "```\nHope this helps.")
    clean, why = extract_robot(reply)
    assert why == "ok" and clean.startswith("*** Settings ***") and "Hope" not in clean


def test_extract_raw_with_prose_before():
    clean, why = extract_robot("Here you go:\n" + GOLDEN_TEXT)
    assert why == "ok" and clean.startswith("*** Settings ***")


def test_extract_rejects_no_header():
    clean, why = extract_robot("I cannot do that. ```python\nprint(1)\n```")
    assert clean is None and "no Robot section header" in why


def test_extract_rejects_empty():
    assert extract_robot("   \n")[0] is None


def test_dryrun_gate_passes_golden(cfg):
    r = DryRunGate().run(extract_source(GOLDEN / "test_calc.py"), GOLDEN_TEXT, cfg)
    assert r.ok, r.violations


def test_dryrun_gate_flags_hallucinated_keyword(cfg):
    bad = GOLDEN_TEXT.replace("${sum}=    Add    ${2}    ${3}", "${sum}=    Verify Add    ${2}    ${3}")
    r = DryRunGate().run(extract_source(GOLDEN / "test_calc.py"), bad, cfg)
    assert not r.ok
    assert any("No keyword with name 'Verify Add'" in v for v in r.violations), r.violations


def test_dryrun_gate_flags_uninstalled_library(cfg):
    bad = "*** Settings ***\nLibrary    SeleniumLibrary\n\n" + GOLDEN_TEXT.split("\n", 1)[1]
    r = DryRunGate().run(extract_source(GOLDEN / "test_calc.py"), bad, cfg)
    assert not r.ok and any("SeleniumLibrary" in v for v in r.violations), r.violations


def test_contract_gate_passes_golden(cfg):
    r = ContractGate().run(extract_source(GOLDEN / "test_calc.py"), GOLDEN_TEXT, cfg)
    assert r.ok, r.violations


def test_contract_gate_reports_violations(cfg):
    bad = GOLDEN_TEXT.replace("    Should Be Equal    ${sum}    ${5}\n", "")
    r = ContractGate().run(extract_source(GOLDEN / "test_calc.py"), bad, cfg)
    assert not r.ok
    assert any("weakened_asserts" in v for v in r.violations)


@pytest.mark.parametrize("name_transform", ["title", "identity"])
def test_contract_gate_respects_config(cfg, name_transform):
    cfg.name_transform = name_transform
    r = ContractGate().run(extract_source(GOLDEN / "test_calc.py"), GOLDEN_TEXT, cfg)
    assert r.ok == (name_transform == "title")


def test_dryrun_warnings_do_not_fail(cfg):
    deprecated = GOLDEN_TEXT + "\n*** Keywords ***\nOld Style\n    [Return]    ${None}\n"
    r = DryRunGate().run(extract_source(GOLDEN / "test_calc.py"), deprecated, cfg)
    assert r.ok, r.violations
    assert any("deprecated" in w for w in r.warnings)


def _run_cfg(cfg, source="test_calc.py"):
    cfg.run_cmd = [str(ROOT / ".venv" / "bin" / "robot"), "--log", "NONE", "--report", "NONE", "{file}"]
    cfg.current_source_path = str(GOLDEN / source)  # the pipeline sets this before gating
    return cfg


def test_run_gate_passes_golden(cfg):
    r = RunGate().run(extract_source(GOLDEN / "test_calc.py"), GOLDEN_TEXT, _run_cfg(cfg))
    assert r.ok, r.violations
    assert (cfg.resolved_state_dir() / "run" / "examples" / "golden" / "test_calc.robot").exists()
    r2 = RunGate().run(extract_source(GOLDEN / "test_strutil.py"),
                       (GOLDEN / "test_strutil.robot").read_text(), _run_cfg(cfg, "test_strutil.py"))
    assert r2.ok, r2.violations


def test_run_gate_reports_the_failing_test_message(cfg):
    bad = GOLDEN_TEXT.replace("Should Be Equal    ${sum}    ${5}", "Should Be Equal    ${sum}    ${6}")
    r = RunGate().run(extract_source(GOLDEN / "test_calc.py"), bad, _run_cfg(cfg))
    assert not r.ok
    assert any("test 'Add Two Numbers'" in v and "6" in v for v in r.violations), r.violations


def test_run_gate_verdict_parity_with_source(cfg):
    cfg = _run_cfg(cfg)
    cfg.source_run_cmd = ["/bin/sh", "-c", "exit 1", "{path}"]
    r = RunGate().run(extract_source(GOLDEN / "test_calc.py"), GOLDEN_TEXT, cfg)
    assert not r.ok and "verdicts differ" in r.summary
    cfg.source_run_cmd = ["/bin/sh", "-c", "exit 0", "{path}"]
    assert RunGate().run(extract_source(GOLDEN / "test_calc.py"), GOLDEN_TEXT, cfg).ok
