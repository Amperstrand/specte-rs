#!/usr/bin/env python3
"""What the source index and the reference resolver say of a small tree made for
the test: every symbol the tree has, the fingerprints a reformat keeps and a
change does not, every status a resolution can give, and the agent's commands
(context, symbol, tests, gaps, validate, nav) over the same tree.

  .venv/bin/python tools/test_source_refs.py

The stability experiments (`tools/test_reference_stability.py`) hold what the
generated ledger does under a change of the source; this one holds the layer
underneath it. Nothing here needs cargo, the network, a bench or a board.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import port as port_cli  # noqa: E402
import source_index as si  # noqa: E402
import symbol_refs as sr  # noqa: E402

LIB = '''//! the crate's root
#[cfg(feature = "wallet")]
pub fn wallet_answer(q: &str) -> u32 { 40 + 2 }

pub struct Session { n: u8 }

impl Session {
    pub fn slide(&mut self) -> bool {
        let one = 1;               // a comment inside
        self.n == one
    }
}

impl super_of::Board for Session {
    fn status(&mut self) -> u8 { self.n }
}

#[test]
fn a_slide_works() {
    assert!(Session { n: 1 }.slide());
}
'''
CRYPTO = 'pub fn refused(reason: &str) {}\n'


class ATreeMadeForTheTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        (self.root / "rust/device/src/session").mkdir(parents=True)
        (self.root / "rust/device/src").mkdir(parents=True, exist_ok=True)
        (self.root / "rust/device/tests").mkdir(parents=True)
        (self.root / "rust/device/Cargo.toml").write_text('[package]\nname = "specte-device"\n', encoding="utf-8")
        (self.root / "rust/device/src/lib.rs").write_text(LIB, encoding="utf-8")
        (self.root / "rust/device/src/session.rs").write_text(
            "impl Session {\n    pub fn other(&self) {}\n}\n", encoding="utf-8")
        (self.root / "rust/device/tests/review.rs").write_text(
            "#[test]\nfn a_slide_works() {\n    assert!(true);\n}\n", encoding="utf-8")
        (self.root / "rust/crypto/src/lib.rs").parent.mkdir(parents=True, exist_ok=True)
        (self.root / "rust/crypto/src/lib.rs").write_text(CRYPTO, encoding="utf-8")
        (self.root / "e/doc.md").parent.mkdir(parents=True, exist_ok=True)
        (self.root / "e/doc.md").write_text("# the record\na thing is said here\n", encoding="utf-8")

    def put(self, rel: str, text: str) -> None:
        (self.root / rel).write_text(text, encoding="utf-8")

    def symbol(self, name: str) -> dict:
        idx = si.build(self.root)
        for s in idx["symbols"]:
            if s["name"] == name:
                return s
        raise AssertionError(f"no {name} in the index")


class TestTheIndex(ATreeMadeForTheTest):
    def test_every_symbol_the_tree_has(self) -> None:
        idx = si.build(self.root)
        by = {s["id"]: s for s in idx["symbols"]}
        self.assertIn("specte-device::Session", by)
        self.assertIn("specte-device::Session::slide", by)
        self.assertIn("specte-device::session::Session::other", by)
        self.assertIn("specte-device::Session::status", by)   # the trait impl: qualified by its type
        self.assertEqual(by["specte-device::Session::status"]["traits"], ["super_of::Board"])
        self.assertIn("specte-device::tests::review::a_slide_works", by)
        self.assertEqual(by["specte-device::wallet_answer"]["cfg"], ["wallet"])
        self.assertEqual(by["specte-device::tests::review::a_slide_works"]["kind"], "test")

    def test_deterministic(self) -> None:
        self.assertEqual(si.render(si.build(self.root)), si.render(si.build(self.root)))

    def test_fingerprints(self) -> None:
        before = self.symbol("slide")
        # a reformat: whitespace and comments only
        self.put("rust/device/src/lib.rs",
                 'impl Session {\n    pub fn slide(&mut self) -> bool {\n        let   one   =   1;\n        self.n == one\n    }\n}\n'
                 .replace("impl Session", "pub struct Session { n: u8 }\n\nimpl Session"))
        after = self.symbol("slide")
        self.assertNotEqual(before["fp_text"], after["fp_text"])
        self.assertEqual(before["fp_struct"], after["fp_struct"])
        # a change of content
        self.put("rust/device/src/lib.rs", 'pub struct Session { n: u8 }\n\nimpl Session {\n    pub fn slide(&mut self) -> bool {\n        let one = 2;\n        self.n == one\n    }\n}\n')
        changed = self.symbol("slide")
        self.assertNotEqual(changed["fp_struct"], after["fp_struct"])

    def test_strings_are_kept_by_the_structure(self) -> None:
        self.put("rust/device/src/lib.rs", 'pub fn said() -> &\'static str { "a b c" }\n')
        a = self.symbol("said")["fp_struct"]
        self.put("rust/device/src/lib.rs", 'pub fn said() -> &\'static str { "abc" }\n')
        b = self.symbol("said")["fp_struct"]
        self.assertNotEqual(a, b, "a change inside a string is a change of content")


class TestTheResolver(ATreeMadeForTheTest):
    def test_statuses(self) -> None:
        resolved = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "Session::slide"}, self.root)
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(resolved["location"]["path"], "rust/device/src/lib.rs")
        relocated = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "Session::slide",
                                "path_hint": "rust/device/src/session.rs"}, self.root)
        self.assertEqual(relocated["status"], "resolved-relocated")
        # the other impl of Session: the hint tells the two apart
        at_other = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "Session::other",
                               "path_hint": "rust/device/src/session.rs"}, self.root)
        self.assertEqual(at_other["status"], "resolved")
        # a test by its crate and target
        test = sr.resolve({"kind": "rust-test", "crate": "specte-device", "target": "review",
                           "symbol": "a_slide_works"}, self.root)
        self.assertEqual(test["status"], "resolved")
        self.assertEqual(test["citation"], "rust#specte-device::tests::review::a_slide_works")
        # missing, and the legacy forms
        self.assertEqual(sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "nope"},
                                    self.root)["status"], "missing")
        self.assertEqual(sr.resolve({"file": "e/doc.md", "find": "a thing is said here"}, self.root)["status"],
                         "resolved")
        self.assertEqual(sr.resolve("e/doc.md", self.root)["status"], "resolved")
        self.assertEqual(sr.resolve({"file": "e/doc.md", "find": "not there"}, self.root)["status"], "missing")
        self.assertEqual(sr.resolve_citation("e/doc.md#find=not there at all", self.root)["status"], "missing")

    def test_ambiguous_is_never_chosen(self) -> None:
        # two symbols of one name, in one crate
        self.put("rust/device/src/session.rs", "impl Session {\n    pub fn other(&self) {}\n}\n\nfn helper() {}\n")
        self.put("rust/device/src/lib.rs", LIB + "\nfn helper() {}\n")
        r = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "helper"}, self.root)
        self.assertEqual(r["status"], "ambiguous")
        self.assertTrue(r["candidates"])
        r = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "helper",
                        "path_hint": "rust/device/src/session.rs"}, self.root)
        self.assertEqual(r["status"], "resolved")

    def test_content_changed_and_the_citations(self) -> None:
        kept = self.symbol("slide")["fp_struct"]
        self.put("rust/device/src/lib.rs",
                 'pub struct Session { n: u8 }\n\nimpl Session {\n    pub fn slide(&mut self) -> bool { false }\n}\n')
        r = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "Session::slide",
                        "fingerprint": "struct:" + kept}, self.root)
        self.assertEqual(r["status"], "content-changed")
        # citations resolve back
        r = sr.resolve_citation("rust#specte-device::Session::slide", self.root)
        self.assertEqual((r["status"], r["location"]["path"]), ("resolved", "rust/device/src/lib.rs"))
        self.assertEqual(sr.resolve_citation("rust#nope::x", self.root)["status"], "missing")


class TestTheCommands(ATreeMadeForTheTest):
    """The agent's CLI over a tree that has no obligations (the ledger is not
    there): every command says so plainly, and the ones that need no ledger work."""

    def setUp(self) -> None:
        super().setUp()
        # a ledger with one obligation of every shape the context packet reads
        (self.root / "port").mkdir(exist_ok=True)
        (self.root / "port/obligations.json").write_text(json.dumps({
            "counts": {"not_waived": 1, "open": 1, "in_course": 0, "waived": 0,
                       "by_category": {"invariant": {"total": 1, "open": 1, "in_course": 0, "waived": 0}},
                       "stories": {}, "port_map": {"rows": 0, "done": 0, "done_on_a_stand_in": 0, "no_evidence": 0}},
            "categories": {"invariant": "a security invariant without a test"},
            "tiers": {}, "backlog": [{"n": 1, "title": "the test of: One thing holds.", "closes": ["INV.one"],
                                      "acceptance": "a test", "verification": "C", "tier": "C", "claimed": "#1"}],
            "obligations": [{"id": "INV.one", "category": "invariant", "title": "One thing holds.",
                             "status": "open", "tier": "C", "executors": ["loopback"],
                             "acceptance": "a test", "verification": "the tier the invariant names",
                             "dependencies": [], "source": "an invariant", "partial": "nothing tests it",
                             "evidence": ["rust#specte-device::Session::slide",
                                          "rust#specte-device::tests::review::a_slide_works",
                                          "e/doc.md#find=a thing is said here"]}],
            "stories": {}, "port_map_rows": {}, "invariants": [], "divergences": []}, indent=1) + "\n", encoding="utf-8")

    def run_cmd(self, *args: str) -> tuple[int, str]:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = port_cli.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def test_status_next_and_gaps(self) -> None:
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0)
        self.assertIn("1 owed", out)
        code, out = self.run_cmd("next")
        self.assertEqual(code, 0)
        self.assertIn("the test of: One thing holds.", out)
        code, out = self.run_cmd("gaps")
        self.assertEqual(code, 0)
        self.assertIn("INV.one", out)

    def test_context_is_compact_and_says_where_things_live(self) -> None:
        code, out = self.run_cmd("context", "INV.one")
        self.assertEqual(code, 0)
        self.assertIn("One thing holds.", out)
        self.assertIn("rust#specte-device::Session::slide", out)
        self.assertIn("rust/device/src/lib.rs", out)   # where it lives today
        self.assertIn("cargo test -p specte-device --test review a_slide_works", out)   # the exact command
        code, out = self.run_cmd("context", "INV.one", "--json")
        self.assertEqual(code, 0)
        packet = json.loads(out)
        self.assertEqual(packet["id"], "INV.one")
        self.assertEqual(packet["remaining"]["issue"], "#1")
        self.assertTrue(packet["tests"])
        code, out = self.run_cmd("context", "NOPE")
        self.assertEqual(code, 2)

    def test_symbol_tests_validate_and_nav(self) -> None:
        code, out = self.run_cmd("symbol", "Session::slide")
        self.assertEqual(code, 0)
        self.assertIn("specte-device::Session::slide", out)
        self.assertIn("cited by: INV.one", out)
        code, out = self.run_cmd("tests", "--symbol", "a_slide_works")
        self.assertEqual(code, 0)
        self.assertIn("cargo test -p specte-device --test review a_slide_works", out)
        code, out = self.run_cmd("validate")
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "port: 0 unresolved; every reference and "
                                                                    "citation of the ledger resolves"))
        code, out = self.run_cmd("nav", "--obligation", "INV.one")
        self.assertEqual(code, 0)
        self.assertIn("rust/device/tests/review.rs:2", out)

    def test_impact_needs_a_baseline_and_reads_one(self) -> None:
        baseline = self.root / "build/index-baseline.json"
        code, out = self.run_cmd("index", "--out", str(baseline))
        self.assertEqual(code, 0)
        self.assertTrue(baseline.is_file())
        code, out = self.run_cmd("impact", "--baseline", str(baseline))
        self.assertEqual(code, 0)
        said = json.loads(out)
        self.assertEqual(said["symbols"]["content_changed"], [])
        self.assertIn("cannot_see", said)   # what a syntax-level index cannot know is said
        # a change of content, and the obligation that cites it
        self.put("rust/device/src/lib.rs",
                 'pub struct Session { n: u8 }\n\nimpl Session {\n    pub fn slide(&mut self) -> bool { false }\n}\n')
        code, out = self.run_cmd("impact", "--baseline", str(baseline))
        said = json.loads(out)
        self.assertIn("specte-device::Session::slide", said["symbols"]["content_changed"])
        self.assertIn("INV.one", said["obligations_touched"])
        code, _ = self.run_cmd("impact")
        self.assertEqual(code, 2)   # no baseline, said so

    def test_convert_refs_reports_and_keeps_the_unconvertible(self) -> None:
        (self.root / "port/ledger.json").write_text(json.dumps({
            "invariants": [{"id": "INV.one", "statement": "One thing holds.", "tier": "C",
                            "executors": ["loopback"], "proof": "none",
                            "source": [{"file": "e/doc.md", "find": "a thing is said here"},
                                       {"file": "rust/device/src/lib.rs", "find": "pub fn slide"}]}],
            "divergences": [], "runs": [], "journeys": []}, indent=1) + "\n", encoding="utf-8")
        code, out = self.run_cmd("convert-refs")
        self.assertEqual(code, 0)
        self.assertIn("2 references: 1 in their structured form, 1 kept", out)


if __name__ == "__main__":
    unittest.main()
