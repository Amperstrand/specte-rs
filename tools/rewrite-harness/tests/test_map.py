"""The migration map: generated from the ledger, declared only through annotations."""

import json

import pytest

from rewrite.config import load_config
from rewrite.ledger import Ledger
from rewrite.map import (DECLARABLE, build_map, check_map, load_annotations, load_map_spec,
                         render_map)
from rewrite.pipeline import discover

SRC = ("import unittest\n\n\nclass T(unittest.TestCase):\n"
       "    def test_{name}(self):\n        self.assertEqual(1 + 1, 2)\n")
ROBOT = "*** Settings ***\nLibrary    Collections\n\n*** Test Cases ***\nAdd\n    Should Be Equal    ${2}    ${2}\n"


@pytest.fixture
def world(tmp_path):
    old = tmp_path / "old"
    (old / "tests").mkdir(parents=True)
    for name in ("a", "b", "c"):
        (old / "tests" / f"test_{name}.py").write_text(SRC.format(name=name))
    (old / "lib.py").write_text("def f():\n    return 1\n")
    new = tmp_path / "new"
    (new / "rust").mkdir(parents=True)
    (new / "rust" / "a.rs").write_text("pub fn f() {}\n")
    cfg = old / "rw.toml"
    cfg.write_text(f'root = "{old}"\nstate_dir = "{tmp_path}/state"\ninclude = ["tests/test_*.py"]\n',
                   encoding="utf-8")
    (tmp_path / "map.toml").write_text(
        f'source_repo = "org/old"\nsource_root = "{old}"\ntarget_repo = "org/new"\n'
        f'target_root = "{new}"\nannotations = "notes.toml"\nout = "migration-map.json"\n\n'
        f'[[axis]]\nname = "tests"\nconfig = "{cfg}"\n', encoding="utf-8")
    (tmp_path / "notes.toml").write_text(
        '[[entry]]\nlegacy = "tests/test_b.py"\naxis = "tests"\nstatus = "stubbed"\n'
        'target = "rust/b.rs"\n\n'
        '[[entry]]\nlegacy = "lib.py::f"\nstatus = "blocked"\nnote = "needs a decision"\n',
        encoding="utf-8")
    return tmp_path


def _record(tmp_path, name, verdict, gate_ok=True):
    """One unit's history in the ledger: a gate row and a verdict."""
    cfg = load_config(tmp_path / "old" / "rw.toml")
    unit, = [u for u in discover(cfg)[0] if u.rel.endswith(f"test_{name}.py")]
    ledger = Ledger(cfg.resolved_state_dir() / "ledger.jsonl")
    ledger.append({"kind": "gate", "unit": unit.id, "label": "one", "attempt": 0, "gate": "run",
                   "ok": gate_ok, "summary": "migrated suite passes" if gate_ok else "migrated suite did not pass",
                   "violations": [] if gate_ok else ["test 'Add': boom"], "warnings": []})
    ledger.append({"kind": "verdict", "unit": unit.id, "label": "one", "verdict": verdict,
                   "attempt": 0, "rel": unit.rel, "out_rel": unit.out_rel, "reason": None})
    if verdict == "done":
        target = cfg.resolved_state_dir() / "out" / unit.out_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(ROBOT, encoding="utf-8")
    return cfg.resolved_state_dir()


def _entry(doc, path):
    return [e for e in doc["entries"] if e["legacy"]["path"] == path][0]


def test_status_comes_from_the_ledger_and_from_annotations(world):
    state = _record(world, "a", "done")
    _record(world, "c", "stuck", gate_ok=False)
    (world / "new" / "rust" / "b.rs").write_text("// stub\n", encoding="utf-8")
    doc = build_map(load_map_spec(world / "map.toml"))
    assert [_entry(doc, f"tests/test_{n}.py")["status"] for n in "abc"] == ["generated", "stubbed", "stuck"]
    assert _entry(doc, "lib.py")["status"] == "blocked" and _entry(doc, "lib.py")["kind"] == "feature"
    generated = _entry(doc, "tests/test_a.py")
    assert generated["status_source"] == "ledger"
    assert generated["artifact"]["exists"] and generated["target"]["path"] == "tests/test_a.robot"
    assert (state / "out" / "tests" / "test_a.robot").exists()
    assert _entry(doc, "tests/test_c.py")["evidence"]["last"]["failing"] == {
        "gate": "run", "summary": "migrated suite did not pass", "violations": ["test 'Add': boom"]}


def test_summary_and_render(world):
    _record(world, "a", "done")
    doc = build_map(load_map_spec(world / "map.toml"))
    s = doc["summary"]
    assert s["entries"] == 4
    assert {k: v for k, v in s["by_status"].items() if v} == {"generated": 1, "stubbed": 1, "blocked": 1, "not-started": 1}
    assert s["by_axis"]["tests"]["entries"] == 3 and s["by_axis"]["tests"]["tests"] == 3
    text = render_map(doc)
    assert "generated (1)" in text and "tests/test_a.py" in text and "label=one attempts=1 gates=run" in text
    assert "not-started (1)" not in text  # listed only on request
    assert "not-started (1)" in render_map(doc, show_all=True)
    assert "blocked (1)" in render_map(doc, only="blocked")
    assert json.loads(json.dumps(doc))["schema_version"] == 1


def test_map_is_deterministic(world):
    _record(world, "a", "done")
    spec = load_map_spec(world / "map.toml")
    assert json.dumps(build_map(spec)) == json.dumps(build_map(spec))


def test_check_reports_a_map_that_contradicts_the_repos(world):
    _record(world, "a", "done")
    problems = check_map(build_map(load_map_spec(world / "map.toml")))
    # rust/b.rs is named as the placeholder but does not exist in the new repo
    assert [p for p in problems if "rust/b.rs" in p and "does not exist" in p]
    assert problems == [p for p in problems if "rust/b.rs" in p]
    (world / "new" / "rust" / "b.rs").write_text("// stub\n", encoding="utf-8")
    assert check_map(build_map(load_map_spec(world / "map.toml"))) == []


def test_check_reports_a_generated_artifact_that_is_gone(world):
    _record(world, "a", "done")
    spec = load_map_spec(world / "map.toml")
    doc = build_map(spec)
    _entry(doc, "tests/test_a.py")["artifact"]["exists"] = False
    assert any("artifact" in p for p in check_map(doc))


def test_declarations_are_validated(world):
    notes = world / "notes.toml"
    notes.write_text('[[entry]]\nlegacy = "tests/test_a.py"\nstatus = "generated"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="can declare"):
        load_annotations(notes)
    notes.write_text('[[entry]]\nlegacy = "tests/nope.py"\naxis = "tests"\nstatus = "done"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="no unit"):
        build_map(load_map_spec(world / "map.toml"))
    notes.write_text('[[entry]]\nlegacy = "lib.py::f"\nstatus = "done"\n', encoding="utf-8")
    assert any("names no target" in p for p in check_map(build_map(load_map_spec(world / "map.toml"))))
    notes.write_text('[[entry]]\nlegacy = "lib.py::f"\nstatus = "skipped"\n', encoding="utf-8")
    assert any("without a note" in p for p in check_map(build_map(load_map_spec(world / "map.toml"))))
    assert DECLARABLE == ("done", "stubbed", "skipped", "blocked")


def test_a_target_can_be_a_row_of_the_new_repos_port_map(world):
    (world / "new" / "port").mkdir()
    (world / "new" / "port" / "map.json").write_text(
        '{"commands": {"sign": {"rust": "rust/model", "ui": "none", "tests": ["sign-story"]}}}', encoding="utf-8")
    notes = world / "notes.toml"
    notes.write_text(
        '[[entry]]\nlegacy = "lib.py::sign"\nstatus = "stubbed"\ntarget = "spec:commands:sign"\n\n'
        '[[entry]]\nlegacy = "lib.py::h"\nstatus = "done"\ntarget = "spec:commands:nope"\n\n'
        '[[entry]]\nlegacy = "lib.py::k"\nstatus = "stubbed"\ntarget = "spec:sign"\n', encoding="utf-8")
    doc = build_map(load_map_spec(world / "map.toml"))
    sign = [e for e in doc["entries"] if e["legacy"].get("symbol") == "sign"][0]
    assert sign["target"]["exists_in_new_repo"] and sign["target"]["port_map"]["rust"] == "rust/model"
    problems = check_map(doc)
    assert any("spec:commands:nope" in p and "port map of the new repo has no such row" in p for p in problems)
    assert any("spec:sign" in p for p in problems)


def test_a_unit_no_verdict_mentions_is_not_started(world):
    doc = build_map(load_map_spec(world / "map.toml"))
    e = _entry(doc, "tests/test_a.py")
    assert e["status"] == "not-started" and e["status_source"] == "discovery"
    assert e["evidence"] == {"last": None, "best_done": None, "history": []}
