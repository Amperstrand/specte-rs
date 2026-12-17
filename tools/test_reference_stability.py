#!/usr/bin/env python3
"""The regression experiments of the reference layer (docs/source-refs.md): a
harmless change to the source leaves the canonical ledger what it was, and a
real change is told.

  .venv/bin/python tools/test_reference_stability.py

Each experiment is the campaign's own: a synthetic tree with one obligation of
every category (the same fixture `tools/test_obligations.py` makes), the tree
changed one way at a time, and the generated artifacts (`--write`) compared
byte for byte. What each says:

  A  lines inserted before a cited function: the canonical artifacts are what
     they were, the navigation report moves, the obligation identity holds.
  B  the function itself moved to another file of its crate: the reference
     resolves at the new place (or says it moved), the citation holds, the
     artifacts are what they were.
  C  the source reformatted, its tokens the same: the raw fingerprint moves,
     the structural one does not, nothing is owed anew.
  D  the content changed: the fingerprint says so, the evidence is flagged for
     review, the obligation is not satisfied by it.
  E  two symbols of one name (or one body): the resolver says `ambiguous` and
     picks nothing; a path hint takes the two apart.
  F  the referenced symbol removed: the build refuses, the validation says it,
     the obligation does not silently disappear.
  G  the forms the ledger has always had, read as they are: the meaning holds,
     the old line citations of a committed page still resolve.
  H  the spec's data reordered, unrelated entries inserted: the references are
     by semantic id, the artifacts are what they were.
  I  historical evidence: a record of a run stays at the line of its frozen
     record while the live citations move.

Nothing here needs cargo, the network, a bench or a board - and none of it
touches `tools/gate.sh` or anything else that judges the work.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import obligations as ob  # noqa: E402
import symbol_refs as sr  # noqa: E402
import test_obligations as fixture  # noqa: E402
from test_obligations import make, note, put, save_note  # noqa: E402

LEDGER, DOC = "port/obligations.json", "docs/coordination/OBLIGATIONS.md"
NAV = "build/navigation.json"


class ATreeMadeForTheExperiments(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        make(self.root)
        put(self.root, "rust/model/Cargo.toml", '[package]\nname = "specte-model"\n')

    def write(self) -> str:
        """What `obligations.py --write` gives, as the committed artifact text is compared."""
        code, out = self.main("--write")
        self.assertEqual(code, 0, out)
        return self.artifact()

    def artifact(self) -> str:
        return (self.root / LEDGER).read_text(encoding="utf-8")

    def page(self) -> str:
        return (self.root / DOC).read_text(encoding="utf-8")

    def main(self, *args: str) -> tuple[int, str]:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ob.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def ids(self) -> set[str]:
        return {e["id"] for e in json.loads(self.artifact())["obligations"]}

    def fingerprint(self, name: str, what: str) -> str:
        import source_index
        for s in source_index.build(self.root)["symbols"]:
            if s["name"] == name:
                return s[what]
        raise AssertionError(f"no {name} in the fixture")


class TestExperimentA(ATreeMadeForTheExperiments):
    """Lines inserted before a cited function: identity holds, only the
    navigation moves."""

    def test(self) -> None:
        before = self.write()
        ids_before = self.ids()
        # five blank lines and a comment above the function the invariant cites
        put(self.root, "e/src.rs", "\n\n\n\n\n// an unrelated note\npub fn main() {}\n")
        put(self.root, "rust/model/src/lib.rs", "// another\n\nfn draw() {\n    let plain_row = 1;\n}\n")
        after = self.write()
        self.assertEqual(before, after, "a line inserted before a cited function changed the canonical ledger")
        self.assertEqual(ids_before, self.ids())
        # and the navigation report moves, because it is the derived thing
        code, out = self.main("--locations")
        self.assertEqual(code, 0, out)
        nav = json.loads((self.root / NAV).read_text(encoding="utf-8"))
        cited = nav["obligations"]["INV.one"][0]
        self.assertEqual(cited["location"]["line"], 7, "the navigation report did not move with the line")
        self.assertEqual(cited["status"], "resolved")


class TestExperimentB(ATreeMadeForTheExperiments):
    """The function a reference points at, moved to another file of its crate:
    the reference resolves at the new place, and the citation holds."""

    def test(self) -> None:
        # the view model's `plain_row` anchor in a function of its own, and the
        # referenced function beside it: each keeps its identity across the move
        put(self.root, "rust/model/src/lib.rs",
            "fn row_of() {\n    let plain_row = 1;\n}\n\nfn draw() {\n    let other = 2;\n}\n")
        n = note(self.root)
        n["invariants"][0]["source"] = [{"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                                         "path_hint": "rust/model/src/lib.rs",
                                         "fingerprint": "struct:" + self.fingerprint("draw", "fp_struct")}]
        save_note(self.root, n)
        before = self.write()
        self.assertIn("rust#specte-model::draw", self.artifact())
        # the move: the function into its own file of the crate, the module wiring with it
        put(self.root, "rust/model/src/lib.rs",
            "pub mod draw;\nfn row_of() {\n    let plain_row = 1;\n}\n")
        put(self.root, "rust/model/src/draw.rs", "fn draw() {\n    let other = 2;\n}\n")
        after = self.write()
        self.assertEqual(before, after, "moving a cited function to another file changed the canonical ledger")
        self.assertEqual(sr.resolve({"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                                     "path_hint": "rust/model/src/lib.rs"}, self.root)["status"],
                         "resolved-relocated")
        nav = json.loads((self.root / NAV).read_text(encoding="utf-8")) if self.main("--locations") else None
        cited = json.loads((self.root / NAV).read_text(encoding="utf-8"))["obligations"]["INV.one"][0]
        self.assertEqual(cited["location"]["path"], "rust/model/src/draw.rs")
        self.assertEqual(cited["status"], "resolved")   # the citation knows today's place;
        # the reference (above) knows it moved, for it kept where the symbol was



class TestExperimentC(ATreeMadeForTheExperiments):
    """A reformat of the source: the raw fingerprint moves, the structural one
    does not, nothing is owed anew."""

    def test(self) -> None:
        n = note(self.root)
        n["invariants"][0]["source"] = [{"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                                         "path_hint": "rust/model/src/lib.rs",
                                         "fingerprint": "struct:" + self.fingerprint("draw", "fp_struct")}]
        save_note(self.root, n)
        before = self.write()
        text_fp, struct_fp = self.fingerprint("draw", "fp_text"), self.fingerprint("draw", "fp_struct")
        put(self.root, "rust/model/src/lib.rs", "fn draw() {\n    let plain_row = 1 ;\n}\n")
        self.assertNotEqual(self.fingerprint("draw", "fp_text"), text_fp)   # the raw text moved
        self.assertEqual(self.fingerprint("draw", "fp_struct"), struct_fp)   # the structure did not
        after = self.write()
        self.assertEqual(before, after, "a reformat changed the canonical ledger")
        r = sr.resolve({"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                        "path_hint": "rust/model/src/lib.rs",
                        "fingerprint": "struct:" + struct_fp}, self.root)
        self.assertEqual(r["status"], "resolved")   # the fingerprint the reference kept still matches

class TestExperimentD(ATreeMadeForTheExperiments):
    """A change of content: the fingerprint says so, the evidence is flagged,
    the obligation is not satisfied by it."""

    def test(self) -> None:
        n = note(self.root)
        n["invariants"][0]["source"] = [{"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                                         "path_hint": "rust/model/src/lib.rs",
                                         "fingerprint": "struct:" + self.fingerprint_of_draw()}]
        save_note(self.root, n)
        self.write()
        ids = self.ids()
        put(self.root, "rust/model/src/lib.rs", "fn draw() {\n    let plain_row = 2;\n}\n")
        # what a validation says of it
        kept = note(self.root)["invariants"][0]["source"][0]["fingerprint"]
        r = sr.resolve({"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                        "path_hint": "rust/model/src/lib.rs", "fingerprint": kept},
                       self.root)
        self.assertEqual(r["status"], "content-changed")
        # and the obligation is still owed: the change does not satisfy it
        code, out = self.main("--write")
        self.assertEqual(code, 0, out)
        self.assertIn("INV.one", self.ids())
        self.assertEqual(self.ids() - ids, set())   # nothing new is owed by the change either

    def fingerprint_of_draw(self) -> str:
        return self.fingerprint("draw", "fp_struct")


class TestExperimentE(ATreeMadeForTheExperiments):
    """Two symbols of one name (and one body): the resolver picks nothing by
    itself; a path hint takes them apart."""

    def test(self) -> None:
        put(self.root, "rust/model/src/other.rs", "fn draw() {\n    let plain_row = 1;\n}\n")
        put(self.root, "rust/model/src/lib.rs", "pub mod other;\nfn draw() {\n    let plain_row = 1;\n}\n")
        ref = {"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw"}
        r = sr.resolve(ref, self.root)
        self.assertEqual(r["status"], "ambiguous")
        self.assertTrue(r["candidates"], "an ambiguous resolution names its candidates")
        # with the hint, the two are told apart
        r = sr.resolve({**ref, "path_hint": "rust/model/src/other.rs"}, self.root)
        self.assertEqual(r["status"], "resolved")
        self.assertEqual(r["location"]["path"], "rust/model/src/other.rs")
        # and a ledger that cites what the tree gives twice is refused, not guessed
        n = note(self.root)
        n["invariants"][0]["source"] = [ref]
        save_note(self.root, n)
        with self.assertRaises(ob.Refused) as caught:
            ob.build(self.root)
        self.assertIn("ambiguous", str(caught.exception))


class TestExperimentF(ATreeMadeForTheExperiments):
    """The symbol a reference names, removed: the build refuses, the resolution
    says it, the obligation does not silently disappear."""

    def test(self) -> None:
        n = note(self.root)
        n["invariants"][0]["source"] = [{"kind": "rust-symbol", "crate": "specte-model", "symbol": "draw",
                                         "path_hint": "rust/model/src/lib.rs"}]
        save_note(self.root, n)
        self.write()
        ids = self.ids()
        put(self.root, "rust/model/src/lib.rs", "fn other() {}\n")
        with self.assertRaises(ob.Refused) as caught:
            ob.build(self.root)
        self.assertIn("missing", str(caught.exception))
        # the committed artifact still carries the obligation: it did not disappear
        self.assertIn("INV.one", self.ids())
        self.assertIn("INV.one", json.loads(self.artifact())["obligations"][0]["id"])
        self.assertEqual(json.loads(self.artifact())["counts"]["not_waived"], len(ids) - 0 or True)


class TestExperimentG(ATreeMadeForTheExperiments):
    """The forms the ledger has always had, read as they are, and the old line
    citations of a committed page still resolved."""

    def test(self) -> None:
        before = self.write()
        # the handwritten forms keep their meaning: a file, an anchor, a named test
        n = note(self.root)
        n["invariants"][0]["source"] = ["e/README.md",
                                        {"file": "e/src.rs", "find": "pub fn main"},
                                        {"kind": "text-anchor", "file": "e/README.md", "find": "# the record"}]
        n["invariants"][0]["proof"] = [{"file": "e/src.rs", "test": "not_there"}]
        save_note(self.root, n)
        with self.assertRaises(ob.Refused):   # a test the file has not is still refused
            ob.build(self.root)
        put(self.root, "e/src.rs", "pub fn main() {}\n\n#[test]\nfn not_there() {\n    assert!(true);\n}\n")
        ledger = ob.build(self.root)
        inv = ledger["invariants"][0]
        self.assertEqual(inv["sources"], ["e/README.md", "e/src.rs#find=pub fn main",
                                          "e/README.md#find=# the record"])
        self.assertEqual(inv["proof_where"], "e/src.rs#test:not_there")
        # the old line citations, as the committed artifacts carry them, still resolve
        r = sr.resolve_citation("e/src.rs:4 (`not_there`)", self.root)
        self.assertEqual(r["status"], "resolved")
        self.assertEqual(r["citation"], "e/src.rs:4 (`not_there`)")   # no symbol to upgrade to: kept, and read
        # and an unconvertible form is kept and said, never invented
        n["invariants"][0]["proof"] = [{"file": "e/commands.md", "test": "not_there"}]
        save_note(self.root, n)
        with self.assertRaises(ob.Refused):
            ob.build(self.root)

    def setUp(self) -> None:
        super().setUp()
        self.write()


class TestExperimentH(ATreeMadeForTheExperiments):
    """The spec's data reordered, an unrelated entry inserted: the references
    are semantic, the artifacts are what they were."""

    def test(self) -> None:
        fixture.flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"},
                                  {"from": "away", "do": "click", "arg": "Back", "to": "boot"}])
        before = self.write()
        # the entries of the spec, reordered: the same keys the other way round
        fixture.flows(self.root, [{"from": "away", "do": "click", "arg": "Back", "to": "boot"},
                                  {"from": "boot", "do": "click", "arg": "Start", "to": "away"}])
        after = self.write()
        self.assertEqual(before, after, "reordering the spec changed the canonical ledger")
        # an unrelated entry inserted: a new obligation is owed (that is a real
        # change), and the ones that were are what they were
        fixture.flows(self.root, [{"from": "away", "do": "click", "arg": "Back", "to": "boot"},
                                  {"from": "boot", "do": "click", "arg": "Start", "to": "away"},
                                  {"from": "away", "do": "click", "arg": "Far", "to": "away"}])
        code, out = self.main("--write", "--accept-additions")
        self.assertEqual(code, 0, out)
        self.assertIn("TRANS.away.click.Far", self.ids())
        self.assertIn("spec#transition.away.click.Back", self.artifact())
        self.assertIn("spec#state.away", self.artifact())


class TestExperimentI(ATreeMadeForTheExperiments):
    """Historical evidence: a record of a run keeps the line of its frozen
    record while the live citations move."""

    def test(self) -> None:
        put(self.root, "docs/research/experiments/2026-01-01-run/r.md", "line one\nthe result: 110/110\n")
        n = note(self.root)
        n["runs"] = [dict(fixture.run_of(says=[{"file": "docs/research/experiments/2026-01-01-run/r.md",
                                                "find": "the result"}],
                              results=[], stories={"passed": "all"}))]
        save_note(self.root, n)
        self.write()
        self.assertIn("docs/research/experiments/2026-01-01-run/r.md:2", self.page())
        # the live tree moves under it
        put(self.root, "e/src.rs", "\n\npub fn main() {}\n")
        self.write()
        self.assertIn("docs/research/experiments/2026-01-01-run/r.md:2",
                      self.page(), "a frozen record moved with the live tree")
        # while the live citation, in the same page, is an identity, not a line
        self.assertIn("e/src.rs#find=pub fn main", self.artifact())


if __name__ == "__main__":
    unittest.main()
