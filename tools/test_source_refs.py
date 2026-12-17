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
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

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

    def test_a_test_is_what_test_stands_above_and_an_item_is_never_called_mut(self) -> None:
        self.put("rust/device/tests/review.rs",
                 "static mut TAKEN: bool = false;\nstatic mut_thing: u8 = 3;\n\n"
                 "fn a_helper_of_the_tests() {}\n\n#[test]\nfn a_slide_works() {\n    assert!(true);\n}\n")
        kinds = {}
        for s in si.build(self.root)["symbols"]:
            kinds.setdefault(s["name"], []).append(s["kind"])
        self.assertEqual(kinds["a_slide_works"], ["test", "test"])   # the unit test, and the integration test
        self.assertEqual(kinds["a_helper_of_the_tests"], ["function"])   # beside the tests of a `tests/` file, not one
        self.assertEqual((kinds["TAKEN"], kinds["mut_thing"]), (["static"], ["static"]))   # `static mut X`: X is the item
        self.assertNotIn("mut", kinds)

    def test_nothing_is_read_out_of_a_build_a_target_or_a_venv(self) -> None:
        for d in (".venv/lib", "build", "rust/target/debug", "python/pkg/__pycache__"):
            self.put(f"{d}/x.py", "def not_a_symbol_of_the_tree(): pass\n")
        self.put("python/pkg/__init__.py", "")
        self.put("python/pkg/mod.py", "def kept(): pass\n")
        self.put("rust/device/build/inside.rs", "fn not_read_either() {}\n")
        names = {s["name"] for s in si.build(self.root)["symbols"]}
        self.assertIn("kept", names)
        self.assertFalse({"not_a_symbol_of_the_tree", "not_read_either"} & names)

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
        # a char literal is content too, and a quote inside one hides no string behind it
        one = 'pub fn said() -> char { \'a\' }\npub fn text() -> &\'static str { "one" }\n'
        self.put("rust/device/src/lib.rs", one)
        a, x = self.symbol("said")["fp_struct"], self.symbol("text")["fp_struct"]
        self.put("rust/device/src/lib.rs", one.replace("'a'", "'b'"))
        self.assertNotEqual(a, self.symbol("said")["fp_struct"])
        self.assertEqual(x, self.symbol("text")["fp_struct"])
        self.put("rust/device/src/lib.rs", one.replace('"one"', '"two"'))
        self.assertNotEqual(x, self.symbol("text")["fp_struct"])
        quote = "'\"'"   # the char literal `'"'`
        self.put("rust/device/src/lib.rs", one.replace("'a'", quote))
        x = self.symbol("text")["fp_struct"]
        self.put("rust/device/src/lib.rs", one.replace("'a'", quote).replace('"one"', '"two"'))
        self.assertNotEqual(x, self.symbol("text")["fp_struct"], "a quote inside a char literal begins no string")

    def test_the_semicolon_of_a_type_is_no_end_of_an_item(self) -> None:
        keys = "pub fn derive_keys(master: &[u8; 32]) -> [u8; 64] {\n    [0; 64]\n}\n\n"
        card = "pub trait Card {\n    fn keys(&self, seed: &[u8; 32]) -> [u8; 64];\n}\n\n"
        self.put("rust/device/src/lib.rs", keys + card + "pub fn g() {}\n")
        fn = self.symbol("derive_keys")
        self.assertEqual(fn["signature"], "pub fn derive_keys(master: &[u8; 32]) -> [u8; 64]")
        self.assertEqual(fn["end"], 3)   # the body is read: the item did not end at the type of its parameter
        declared = self.symbol("keys")
        self.assertEqual(declared["signature"], "fn keys(&self, seed: &[u8; 32]) -> [u8; 64]")   # a declaration ends where it does
        self.assertEqual(declared["end"], 6)
        self.assertEqual(declared["owner"], "Card")
        self.assertTrue(any(s["name"] == "g" for s in si.build(self.root)["symbols"]))   # nothing after it is lost
        self.put("rust/device/src/lib.rs", keys.replace("[0; 64]", "[1; 64]") + card + "pub fn g() {}\n")
        self.assertNotEqual(fn["fp_struct"], self.symbol("derive_keys")["fp_struct"])   # a change of the body is seen

    def test_the_braces_of_a_const_generic_are_no_body(self) -> None:
        head = "pub struct A;\npub fn f() -> A<{ 1 + 2 }> { A }\npub fn g() {}\n"
        self.put("rust/device/src/lib.rs", head)
        fn = self.symbol("f")
        self.assertEqual(fn["signature"], "pub fn f() -> A<{ 1 + 2 }>")
        self.assertEqual(fn["end"], 2)   # its body is its own, not the braces of the type
        self.assertTrue(any(s["name"] == "g" for s in si.build(self.root)["symbols"]))
        self.put("rust/device/src/lib.rs", head.replace("{ A }", "{ panic!() }"))
        self.assertNotEqual(fn["fp_struct"], self.symbol("f")["fp_struct"])

    def test_a_raw_string_ends_where_it_ends(self) -> None:
        self.put("rust/device/src/lib.rs",
                 'pub fn f() -> &\'static str { r"}" }\n\npub fn g() -> &\'static str { r##"##u"## }\n\npub fn h() {}\n')
        names = {s["name"] for s in si.build(self.root)["symbols"]}
        self.assertTrue({"f", "g", "h"} <= names, names)   # nothing after a raw string is lost
        self.assertEqual(self.symbol("g")["end"], 3)

    def test_the_initializer_of_a_const_is_the_item_whole(self) -> None:
        one = "pub const X: u32 = if false { 1 } else { 2 };\npub fn g() {}\n"
        self.put("rust/device/src/lib.rs", one)
        x = self.symbol("X")
        self.assertEqual(x["signature"], "pub const X: u32 = if false { 1 } else { 2 };")
        self.assertEqual((x["line"], x["end"]), (1, 1))
        self.put("rust/device/src/lib.rs", one.replace("else { 2 }", "else { 3 }"))
        self.assertNotEqual(x["fp_text"], self.symbol("X")["fp_text"], "a change behind the first block is seen")
        table = "pub const T: [u8; 2] = [\n    1,\n];\npub fn g() {}\n"
        self.put("rust/device/src/lib.rs", table)
        self.assertEqual((self.symbol("T")["line"], self.symbol("T")["end"]), (1, 3))   # through its `;`
        self.assertEqual(self.symbol("g")["line"], 4)

    def test_a_raw_byte_string_is_a_string(self) -> None:
        one = 'pub fn raw() -> &\'static [u8] { br#"{"a b":0}"# }\npub fn plain() -> u8 { 1 }\n'
        self.put("rust/device/src/lib.rs", one)
        a = self.symbol("raw")["fp_struct"]
        self.assertEqual(self.symbol("plain")["end"], 2)   # nothing behind the literal is lost
        self.put("rust/device/src/lib.rs", one.replace('"a b"', '"ab"'))
        self.assertNotEqual(a, self.symbol("raw")["fp_struct"], "a change inside a raw byte string is a change of content")
        # `rb"...\"` holds one backslash: its quote closes it, where a plain string would read an escape
        two = 'pub fn raw() -> &\'static [u8] { rb"\\" }\npub fn plain() -> u8 { 1 }\n'
        self.put("rust/device/src/lib.rs", two)
        self.assertEqual(self.symbol("plain")["end"], 2)
        self.put("rust/device/src/lib.rs", two.replace("u8 { 1 }", "u8 { 2 }"))
        self.assertEqual(self.symbol("plain")["end"], 2)

    def test_the_header_of_the_impl_a_method_stands_in_is_part_of_it(self) -> None:
        one = "pub struct S<T>(T);\nimpl S<u32> {\n    pub fn f(&self) -> u8 { 1 }\n}\n"
        self.put("rust/device/src/lib.rs", one)
        a = self.symbol("f")["fp_struct"]
        self.put("rust/device/src/lib.rs", one.replace("impl S<u32>", "impl S<u64>"))
        self.assertNotEqual(a, self.symbol("f")["fp_struct"])   # the method is for another type now
        self.put("rust/device/src/lib.rs", one.replace("impl S<u32> {", "impl S<u32> where T: Clone {"))
        self.assertNotEqual(a, self.symbol("f")["fp_struct"])

    def test_a_method_does_not_inherit_its_siblings(self) -> None:
        one = "pub struct S;\nimpl S {\n    pub fn f(&self) -> u8 { 1 }\n    pub fn g(&self) -> u8 { 2 }\n}\n"
        self.put("rust/device/src/lib.rs", one)
        a = self.symbol("f")["fp_struct"]
        self.put("rust/device/src/lib.rs", one.replace("u8 { 2 }", "u8 { 3 }"))
        self.assertEqual(a, self.symbol("f")["fp_struct"])   # a change in `g` is no change in `f`
        self.assertNotEqual(self.symbol("g")["fp_struct"], a)

    def test_the_attributes_of_a_modules_declaration_reach_its_file(self) -> None:
        self.put("rust/device/src/lib.rs", '#[cfg(feature = "one")]\nmod foo;\n')
        self.put("rust/device/src/foo.rs", "pub fn judge() -> bool { true }\n")
        fn = self.symbol("judge")
        self.assertEqual((fn["id"], fn["cfg"]), ("specte-device::foo::judge", ["one"]))
        a = fn["fp_struct"]
        self.put("rust/device/src/lib.rs", '#[cfg(feature = "two")]\nmod foo;\n')
        self.assertNotEqual(a, self.symbol("judge")["fp_struct"])   # whether the module stands at all

    def test_the_attributes_of_the_block_an_item_stands_in_are_part_of_it(self) -> None:
        one = '#[cfg(feature = "one")]\nimpl Chip {\n    pub fn fill(&self) -> bool { true }\n}\n'
        self.put("rust/device/src/lib.rs", one)
        a = self.symbol("fill")["fp_struct"]
        self.put("rust/device/src/lib.rs", one.replace('"one"', '"two"'))
        b = self.symbol("fill")["fp_struct"]
        self.assertNotEqual(a, b)   # whether the impl stands at all is part of what its method is

    def test_a_nested_definition_is_named_by_what_it_stands_in(self) -> None:
        self.put("python/pkg/m.py",
                 "def outer_a():\n    def helper():\n        return 1\n\n\n"
                 "def outer_b():\n    def helper():\n        return 2\n\n    class Inside:\n"
                 "        def run(self):\n            pass\n")
        said = si.build(self.root)
        self.assertEqual({s["id"] for s in said["symbols"] if s["lang"] == "python"},
                         {"python::pkg::m::outer_a", "python::pkg::m::outer_a::helper", "python::pkg::m::outer_b",
                          "python::pkg::m::outer_b::helper", "python::pkg::m::outer_b::Inside",
                          "python::pkg::m::outer_b::Inside::run"})   # the `helper` of one function is not the other's
        self.assertEqual([s["kind"] for s in said["symbols"] if s["id"].endswith("::run")], ["method"])
        symbols = sr.Symbols(said)
        anchor = sr.resolve({"file": "python/pkg/m.py", "find": "return 2"}, self.root, symbols)
        self.assertEqual(anchor["citation"], "py#python::pkg::m::outer_b::helper")
        back = sr.resolve_citation(anchor["citation"], self.root, symbols)
        self.assertEqual((back["status"], back["location"]["line"]), ("resolved", 7))   # reads back as the second

    def test_an_attribute_is_part_of_what_an_item_is(self) -> None:
        body = "fn t() {\n    assert!(true);\n}\n"
        self.put("rust/device/src/lib.rs", "#[test]\n" + body)
        a = self.symbol("t")
        self.assertEqual(a["kind"], "test")
        self.put("rust/device/src/lib.rs", "#[test]\n#[ignore]\n" + body)
        b = self.symbol("t")
        self.assertEqual(b["kind"], "test")
        self.assertNotEqual(a["fp_struct"], b["fp_struct"])   # it no longer runs with the others: a change of content
        self.put("rust/device/src/lib.rs", "#[test]\n" + body.replace("true", "false"))
        self.assertNotEqual(b["fp_struct"], self.symbol("t")["fp_struct"])

    def test_a_python_fingerprint_sees_what_stands_around_the_body(self) -> None:
        code = ('import functools\n\n\n'
                'def judge(x=1):\n'
                '    """Said in words."""\n'
                '    return x\n\n\n'
                '@functools.lru_cache(maxsize=1)\n'
                'def cached():\n'
                '    return 1\n\n\n'
                'class Screen:\n'
                '    def draw(self):\n'
                '        return 1\n')
        names = ("judge", "cached", "Screen")
        self.put("python/pkg/mod.py", code)
        before = {n: self.symbol(n)["fp_struct"] for n in names}
        # a reformat, and other words in a docstring: the structure is what it was
        self.put("python/pkg/mod.py",
                 code.replace("Said in words", "Other words").replace("    return x\n", "    return (x)   # a word\n"))
        self.assertEqual(before, {n: self.symbol(n)["fp_struct"] for n in names})
        # the arguments and their defaults, a decorator, the bases of a class: content, not formatting
        for was, now, the_one in (("x=1", "x=2", "judge"), ("maxsize=1", "maxsize=8", "cached"),
                                  ("class Screen:", "class Screen(object):", "Screen")):
            self.put("python/pkg/mod.py", code.replace(was, now))
            after = {n: self.symbol(n)["fp_struct"] for n in names}
            self.assertEqual([n for n in names if after[n] != before[n]], [the_one], (was, now))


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

    def test_several_citations_in_one_string_and_a_note_after_one(self) -> None:
        # the ledger joins several proofs with `; `, and notes a citation in parentheses after it
        both = sr.resolve_citation("rust#specte-device::Session::slide; e/doc.md#find=a thing is said here", self.root)
        self.assertEqual(both["status"], "resolved")
        self.assertEqual([p["citation"] for p in both["parts"]],
                         ["rust#specte-device::Session::slide", "e/doc.md#find=a thing is said here"])
        self.assertEqual([p["location"]["path"] for p in both["parts"]], ["rust/device/src/lib.rs", "e/doc.md"])
        one_gone = sr.resolve_citation("rust#specte-device::Session::slide; e/doc.md#find=not there", self.root)
        self.assertEqual((one_gone["status"], one_gone["detail"]),
                         ("missing", "e/doc.md#find=not there: missing: e/doc.md holds no line with 'not there'"))
        noted = sr.resolve_citation("rust#specte-device::Session::slide (`!status`: `sd` is false; `card` is true)", self.root)
        self.assertEqual((noted["status"], noted["citation"]), ("resolved", "rust#specte-device::Session::slide"))
        # a part that begins as a citation begins one; the note of a citation ends where the next part begins
        self.assertEqual(sr.split_citations("e/doc.md#find=a thing is said here; e/doc.md#find=Nothing; rust#specte-device::Session::slide (`a`; `b`)"),
                         ["e/doc.md#find=a thing is said here", "e/doc.md#find=Nothing", "rust#specte-device::Session::slide"])
        self.assertEqual(sr.split_citations("e/doc.md#find=a thing is said here"), ["e/doc.md#find=a thing is said here"])
        self.assertEqual(sr.split_citations("rust#specte-device::Session::slide (`!status`: `sd` is false; `card` is true)"),
                         ["rust#specte-device::Session::slide"])

    def test_a_name_two_symbols_answer_is_cited_by_its_qualified_one(self) -> None:
        self.put("rust/device/src/session.rs", "impl Session {\n    pub fn other(&self) {}\n}\n\nfn helper() {}\n")
        self.put("rust/device/src/lib.rs", LIB + "\nfn helper() {}\n")
        symbols = sr.Symbols(si.build(self.root))
        at_root = symbols.by_id["specte-device::helper"][0]
        in_session = symbols.by_id["specte-device::session::helper"][0]
        self.assertEqual((sr.cite_of(at_root), sr.cite_of(in_session)),
                         ("rust#specte-device::helper", "rust#specte-device::helper"))   # the short name: not an identity here
        self.assertEqual((sr.cite_of(at_root, symbols), sr.cite_of(in_session, symbols)),
                         ("rust#specte-device::helper", "rust#specte-device::session::helper"))
        for c in ("rust#specte-device::helper", "rust#specte-device::session::helper"):
            self.assertEqual(sr.resolve_citation(c, self.root, symbols)["status"], "resolved", c)

    def test_a_structured_reference_gives_the_citation_that_reads_back_as_what_it_selected(self) -> None:
        self.put("rust/device/src/session.rs", "impl Session {\n    pub fn other(&self) {}\n}\n\nfn helper() {}\n")
        self.put("rust/device/src/lib.rs", LIB + "\nfn helper() {}\n")
        symbols = sr.Symbols(si.build(self.root))
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "session::helper",
                           "path_hint": "rust/device/src/session.rs"}, self.root, symbols)
        self.assertEqual(said["status"], "resolved")
        self.assertEqual(said["citation"], "rust#specte-device::session::helper")   # qualified: two symbols answer the short name
        back = sr.resolve_citation(said["citation"], self.root, symbols)
        self.assertEqual((back["status"], back["location"]["symbol"]), ("resolved", "specte-device::session::helper"))

    def test_definitions_under_cfg_are_one_identity_and_two_identities_are_ambiguous(self) -> None:
        self.put("rust/device/src/lib.rs", LIB + '\n#[cfg(feature = "std")]\nfn helper() {}\n#[cfg(not(feature = "std"))]\nfn helper() {}\n')
        symbols = sr.Symbols(si.build(self.root))
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "helper"}, self.root, symbols)
        self.assertEqual(said["status"], "resolved")   # one identity, defined twice under cfg
        self.assertIn("defined 2 times", said["detail"])
        # and the citation of it reads back the same way: by its id, and by a short name its definitions answer
        back = sr.resolve_citation("rust#specte-device::helper", self.root, symbols)
        self.assertEqual((back["status"], back["location"]["path"]), ("resolved", "rust/device/src/lib.rs"))
        self.assertIn("defined 2 times", back["detail"])
        self.put("rust/device/src/session.rs",
                 "impl Session {\n    #[cfg(unix)]\n    pub fn other(&self) {}\n    #[cfg(not(unix))]\n"
                 "    pub fn other(&self) {}\n}\n")
        symbols = sr.Symbols(si.build(self.root))
        back = sr.resolve_citation("rust#specte-device::Session::other", self.root, symbols)
        self.assertEqual((back["status"], back["location"]["symbol"]), ("resolved", "specte-device::session::Session::other"))
        # another module defines the same short name: another identity - nothing is picked
        self.put("rust/device/src/session.rs",
                 "impl Session {\n    pub fn other(&self) {}\n}\n\nfn helper() {}\n")
        symbols = sr.Symbols(si.build(self.root))
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "helper"}, self.root, symbols)
        self.assertEqual(said["status"], "ambiguous")
        # ... and the path it was seen in tells the one that was meant
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "helper",
                           "path_hint": "rust/device/src/session.rs"}, self.root, symbols)
        self.assertEqual((said["status"], said["citation"]), ("resolved", "rust#specte-device::session::helper"))

    def test_a_short_name_is_a_module_s_and_an_owner_s_at_once(self) -> None:
        # a function `helper` of a module `a`, and a method `helper` of an owner `a` in another module
        self.put("rust/device/src/a.rs", "pub fn helper() {}\n")
        self.put("rust/device/src/lib.rs", LIB + "\nmod a;\n")
        self.put("rust/device/src/session.rs",
                 "pub struct a { n: u8 }\nimpl a {\n    pub fn helper(&self) {}\n}\n")
        symbols = sr.Symbols(si.build(self.root))
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "a::helper"}, self.root, symbols)
        self.assertEqual(said["status"], "ambiguous")   # nothing is picked between two identities
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "a::helper",
                           "path_hint": "rust/device/src/a.rs"}, self.root, symbols)
        self.assertEqual((said["status"], said["citation"]), ("resolved", "rust#specte-device::helper"))   # the one `helper` of the crate
        said = sr.resolve({"kind": "rust-symbol", "crate": "specte-device", "symbol": "a::helper",
                           "path_hint": "rust/device/src/session.rs"}, self.root, symbols)
        # the method's short name would be the function's id: it is cited by what it is, and reads back so
        self.assertEqual((said["status"], said["citation"]), ("resolved", "rust#specte-device::session::a::helper"))
        back = sr.resolve_citation("rust#specte-device::session::a::helper", self.root, symbols)
        self.assertEqual(back["location"]["path"], "rust/device/src/session.rs")
        back = sr.resolve_citation("rust#specte-device::helper", self.root, symbols)
        self.assertEqual(back["location"]["path"], "rust/device/src/a.rs")

    def test_a_converted_reference_reads_back_as_the_symbol_it_was_made_for(self) -> None:
        self.put("rust/device/src/lib.rs",
                 "mod a {\n    pub fn helper() {}\n}\nmod b {\n    pub fn helper() {}\n}\n\n"
                 "#[cfg(test)]\nmod tests {\n    #[test]\n    fn same() {}\n}\nmod other {\n    #[test]\n    fn same() {}\n}\n")
        symbols = sr.Symbols(si.build(self.root))
        for find, symbol in (("pub fn helper", "specte-device::a::helper"), ("helper() {}\n}\nmod b", "specte-device::b::helper")):
            if find == "pub fn helper":
                new, said, citation = sr.convert_ref({"file": "rust/device/src/lib.rs", "find": find}, self.root, symbols)
                self.assertEqual(new["symbol"], "a::helper")   # the module too: the path tells neither
                self.assertEqual(sr.resolve(new, self.root, symbols)["location"]["symbol"], symbol)
        new, said, citation = sr.convert_ref({"file": "rust/device/src/lib.rs", "test": "same"}, self.root, symbols)
        self.assertEqual(sr.resolve(new, self.root, symbols)["location"]["symbol"], "specte-device::tests::same")
        self.assertEqual(new["kind"], "rust-symbol")   # another test of the file has its name

    def test_a_fragment_names_a_thing_of_a_data_file(self) -> None:
        self.put("spec/screens.json", json.dumps({"screens": {"home": {"inputs": ["toggle switch"]}}}))
        self.put("port/map.json", json.dumps({"states": {"away": {}}, "menus": {"main": {}}}))
        self.put("spec/legacy-map.json", json.dumps({"areas": {"ux": [{"id": "src/gui/screens.py:Alert", "status": "stubbed"}]}}))
        self.put("docs/research/registry.json", json.dumps({"follow_up": ["EXP-ONE: something is owed"]}))
        self.put("spec/flows/main.json", json.dumps({"states": {"boot": {}},
                                                     "transitions": [{"from": "x.sd", "do": "click", "arg": "", "to": "boot"}]}))
        for c in ("spec/screens.json#input.home.toggle switch", "port/map.json#states.away", "port/map.json#menus.main",
                  "spec/legacy-map.json#src/gui/screens.py:Alert", "docs/research/registry.json#EXP-ONE",
                  "spec#transition.x.sd.click.", "spec#state.boot"):
            self.assertEqual(sr.resolve_citation(c, self.root)["status"], "resolved", c)
        # nothing is guessed: an id the index does not hold is missing, said so by name
        said = sr.resolve_citation("spec/screens.json#input.home.toggleswitch", self.root)
        self.assertEqual((said["status"], said["detail"]),
                         ("missing", "the index holds nothing named `input.home.toggleswitch` in spec/screens.json"))
        said = sr.resolve_citation("port/map.json#states.nowhere", self.root)
        self.assertEqual((said["status"], said["detail"]),
                         ("missing", "the index holds nothing named `states.nowhere` in port/map.json"))
        said = sr.resolve_citation("no/such.json#states.away", self.root)
        self.assertEqual((said["status"], said["detail"]), ("missing", "no/such.json is not in the tree"))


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
                                           "rust#specte-device::tests::review::a_slide_works; rust#specte-device::a_slide_works",
                                           "e/doc.md#find=a thing is said here"]}],
            "stories": {}, "port_map_rows": {}, "invariants": [], "divergences": []}, indent=1) + "\n", encoding="utf-8")

    def run_cmd(self, *args: str) -> tuple[int, str]:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = port_cli.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def test_the_command_a_test_runs_by(self) -> None:
        self.put("rust/device/src/session/tests/host.rs", "#[cfg(test)]\nmod tests {\n    #[test]\n    fn a_unit_test() {}\n}\n")
        self.put("rust/device/tests/support/freed.rs", "#[test]\nfn a_shared_test() {}\n")
        self.put("rust/device/examples/window.rs", "#[test]\nfn an_example_test() {}\n")
        self.put("python/pkg/test_x.py", "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
        commands = {s["name"]: port_cli.command_of(s, self.root) for s in si.build(self.root)["symbols"]
                    if s["kind"] == "test"}
        self.assertEqual(commands["a_slide_works"], ("rust/device", "cargo test -p specte-device --test review a_slide_works"))
        self.assertEqual(commands["a_unit_test"],
                         ("rust/device", "cargo test -p specte-device session::tests::host::tests::a_unit_test -- --exact"))
        self.assertEqual(commands["a_shared_test"], ("rust/device", "cargo test -p specte-device a_shared_test"))   # a module the targets share
        self.assertEqual(commands["an_example_test"],
                         ("rust/device", "cargo test -p specte-device --example window window::an_example_test -- --exact"))
        # a workspace of its own under `rust/`, built for the board by default: read from the tree, and its tests
        # run on the host through the alias it defines
        self.put("rust/board/Cargo.toml", '[workspace]\nmembers = ["card"]\n')
        self.put("rust/board/card/Cargo.toml", '[package]\nname = "specte-card"\n')
        self.put("rust/board/.cargo/config.toml",
                 '[build]\ntarget = "thumbv7em-none-eabihf"\n\n[alias]\nhost-test = "test --target x86_64-unknown-linux-gnu"\n')
        self.put("rust/board/card/src/lib.rs", "#[cfg(test)]\nmod tests {\n    #[test]\n    fn on_the_host() {}\n}\n")
        commands = {s["name"]: port_cli.command_of(s, self.root) for s in si.build(self.root)["symbols"] if s["kind"] == "test"}
        self.assertEqual(commands["on_the_host"], ("rust/board", "cargo host-test -p specte-card tests::on_the_host -- --exact"))
        self.put("rust/board/.cargo/config.toml", '[build]\ntarget = "thumbv7em-none-eabihf"\n')
        commands = {s["name"]: port_cli.command_of(s, self.root) for s in si.build(self.root)["symbols"] if s["kind"] == "test"}
        self.assertEqual(commands["on_the_host"], ("rust/board", "cargo test -p specte-card tests::on_the_host -- --exact"))   # no alias: plain test
        self.assertEqual(commands["test_a"], (".", ".venv/bin/python python/pkg/test_x.py"))
        self.assertEqual(port_cli.as_one_line(*commands["test_a"]), ".venv/bin/python python/pkg/test_x.py")   # the root: no `cd`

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
        self.assertIn("cd rust/device && cargo test -p specte-device --test review a_slide_works", out)   # the exact command
        code, out = self.run_cmd("context", "INV.one", "--json")
        self.assertEqual(code, 0)
        packet = json.loads(out)
        self.assertEqual(packet["id"], "INV.one")
        self.assertEqual(packet["remaining"]["issue"], "#1")
        self.assertEqual(packet["unresolved"], [])
        # where each citation lives today, a joined proof one row each
        self.assertEqual([(r["citation"], r["at"]) for r in packet["evidence"]],
                         [("rust#specte-device::Session::slide", "rust/device/src/lib.rs:8"),
                          ("rust#specte-device::tests::review::a_slide_works", "rust/device/tests/review.rs:2"),
                          ("rust#specte-device::a_slide_works", "rust/device/src/lib.rs:19"),
                          ("e/doc.md#find=a thing is said here", "e/doc.md:2")])
        # the tests, and how each runs by: a cited function is no test, and a unit test is run by its path
        self.assertEqual([(t["cwd"], t["command"]) for t in packet["tests"]],
                         [("rust/device", "cargo test -p specte-device --test review a_slide_works"),
                          ("rust/device", "cargo test -p specte-device a_slide_works -- --exact")])
        code, _ = self.run_cmd("tests", "INV.two")
        self.assertEqual(code, 2)
        code, out = self.run_cmd("context", "NOPE")
        self.assertEqual(code, 2)

    def test_symbol_tests_validate_and_nav(self) -> None:
        code, out = self.run_cmd("symbol", "Session::slide")
        self.assertEqual(code, 0)
        self.assertIn("specte-device::Session::slide", out)
        self.assertIn("cited by: INV.one", out)
        code, out = self.run_cmd("tests", "--symbol", "a_slide_works")
        self.assertEqual(code, 0)
        self.assertIn("cd rust/device && cargo test -p specte-device --test review a_slide_works", out)
        code, out = self.run_cmd("validate")
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "port: 0 unresolved; every reference and "
                                                                    "citation of the ledger resolves"))
        code, out = self.run_cmd("nav", "--obligation", "INV.one")
        self.assertEqual(code, 0)
        self.assertIn("rust/device/tests/review.rs:2", out)
        self.assertEqual(sum(1 for l in out.splitlines() if "a_slide_works" in l), 2)   # the two tests, each where it is

    def test_validate_reads_the_whole_ledger_and_nothing_but_citations(self) -> None:
        ledger = json.loads((self.root / "port/obligations.json").read_text(encoding="utf-8"))
        ledger["obligations"][0]["evidence"].append(
            "docs/research/experiments/2026-12-10-a-run/README.md (tier B, 6187762: the simulator)")   # a record of a run
        ledger["invariants"] = [{"id": "INV.two", "proof_where": "rust#specte-device::Session::slide; rust#nope::x",
                                 "sources": ["port/map.json#states.away"]}]
        ledger["stories"] = [{"id": "crawl.001", "evidence": ["spec#story.crawl.001", "a journey `x` on `0123abcd`: `a`"]}]
        (self.root / "port/obligations.json").write_text(json.dumps(ledger), encoding="utf-8")
        code, out = self.run_cmd("validate")
        self.assertEqual(code, 1)
        self.assertEqual([l for l in out.splitlines() if l.startswith("ledger/")], [
            "ledger/stories[crawl.001]/evidence/0: missing: spec#story.crawl.001 (the spec has no story `crawl.001`)",
            "ledger/invariants[INV.two]/proof_where: missing: rust#specte-device::Session::slide; rust#nope::x "
            "(rust#nope::x: missing: no symbol nope::x)",
            "ledger/invariants[INV.two]/sources/0: missing: port/map.json#states.away (port/map.json is not in the tree)",
        ])
        self.assertEqual(out.strip().splitlines()[-1], "port: 3 unresolved")
        self.assertNotIn("obligations[INV.one]", out)   # the record of the run is not a citation: it says where it is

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
        # the function is removed: today's index says no more who cited it; the baseline still does
        self.put("rust/device/src/lib.rs", 'pub struct Session { n: u8 }\n')
        code, out = self.run_cmd("impact", "--baseline", str(baseline))
        said = json.loads(out)
        self.assertIn("specte-device::Session::slide", said["symbols"]["removed"])
        self.assertIn("INV.one", said["obligations_touched"])
        self.assertIn("specte-device::a_slide_works", said["tests_touched"])   # the unit test of the file went with it
        # a symbol that moves and changes is said as moved and as changed: a move hides no change of content
        self.put("rust/device/src/lib.rs", LIB + "\nmod judge;\n")
        self.put("rust/device/src/judge.rs", "pub fn decides() -> bool { true }\n")
        ledger = json.loads((self.root / "port/obligations.json").read_text(encoding="utf-8"))
        ledger["obligations"][0]["evidence"].append("rust#specte-device::judge::decides")
        (self.root / "port/obligations.json").write_text(json.dumps(ledger), encoding="utf-8")
        code, _ = self.run_cmd("index", "--out", str(baseline))
        self.assertEqual(code, 0)
        (self.root / "rust/device/src/judge.rs").unlink()
        self.put("rust/device/src/judge/mod.rs", "pub fn decides() -> bool { false }\n")
        code, out = self.run_cmd("impact", "--baseline", str(baseline))
        said = json.loads(out)
        self.assertIn("specte-device::judge::decides", said["symbols"]["moved"])
        self.assertIn("specte-device::judge::decides", said["symbols"]["content_changed"])
        self.assertIn("INV.one", said["evidence_maybe_stale"])
        # an inherent method and the method of a trait impl share one identity: a change in either is seen
        chip = ("pub struct Chip { n: u8 }\nimpl Chip {\n    pub fn fill(&mut self) -> u8 { 1 }\n}\n"
                "impl Source for Chip {\n    pub fn fill(&mut self) -> u8 { 2 }\n}\n")
        self.put("rust/device/src/lib.rs", LIB + "\nmod judge;\n" + chip)
        code, _ = self.run_cmd("index", "--out", str(baseline))
        self.assertEqual(code, 0)
        self.put("rust/device/src/lib.rs", LIB + "\nmod judge;\n" + chip.replace("u8 { 1 }", "u8 { 5 }"))
        code, out = self.run_cmd("impact", "--baseline", str(baseline))
        said = json.loads(out)
        self.assertIn("specte-device::Chip::fill", said["symbols"]["content_changed"])
        self.assertEqual(said["symbols"]["removed"], [])
        # an `impl` carried into a file of its own: another id, the citation it had - moved, and changed
        self.put("rust/device/src/lib.rs", LIB + "\nmod judge;\npub struct S { n: u8 }\nimpl S {\n"
                                                       "    pub fn f(&self) -> u8 { 1 }\n}\n")
        ledger = json.loads((self.root / "port/obligations.json").read_text(encoding="utf-8"))
        ledger["obligations"][0]["evidence"].append("rust#specte-device::S::f")
        (self.root / "port/obligations.json").write_text(json.dumps(ledger), encoding="utf-8")
        code, _ = self.run_cmd("index", "--out", str(baseline))
        self.assertEqual(code, 0)
        self.put("rust/device/src/lib.rs", LIB + "\nmod judge;\nmod parts;\npub struct S { n: u8 }\n")
        self.put("rust/device/src/parts.rs", "use crate::S;\nimpl S {\n    pub fn f(&self) -> u8 { 2 }\n}\n")
        code, out = self.run_cmd("impact", "--baseline", str(baseline))
        said = json.loads(out)
        self.assertEqual(said["symbols"]["relocated"], {"specte-device::S::f": "specte-device::parts::S::f"})
        self.assertIn("specte-device::parts::S::f", said["symbols"]["moved"])
        self.assertIn("specte-device::parts::S::f", said["symbols"]["content_changed"])
        self.assertNotIn("specte-device::S::f", said["symbols"]["removed"])
        self.assertNotIn("specte-device::parts::S::f", said["symbols"]["added"])
        self.assertIn("INV.one", said["evidence_maybe_stale"])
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
        # a record of a run is no reference to the source: the generator reads its `file` and its
        # `reader` as they stand, so the conversion leaves it alone
        notes = json.loads((self.root / "port/ledger.json").read_text(encoding="utf-8"))
        notes["runs"] = [{"id": "run.1", "results": [{"file": "build/robot-spec/results.json", "reader": "robot"}]}]
        (self.root / "port/ledger.json").write_text(json.dumps(notes, indent=1), encoding="utf-8")
        code, out = self.run_cmd("convert-refs", "--write")
        self.assertEqual(code, 0)
        self.assertIn("2 references: 1 in their structured form, 1 kept", out)   # the record is counted by neither side
        written = json.loads((self.root / "port/ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(written["runs"][0]["results"], [{"file": "build/robot-spec/results.json", "reader": "robot"}])
        self.assertEqual([r.get("kind") for r in written["invariants"][0]["source"]], ["text-anchor", "rust-symbol"])


class TheLedgerOfThisRepository(unittest.TestCase):
    """The ledger committed with this tree, read against the tree as it stands: every
    citation it carries resolves to something the tree has. The tree is only read -
    no legacy tree, no cargo, no network, no bench - so this says in seconds whether
    a commit left the ledger pointing at nothing (docs/source-refs.md)."""

    def citations(self, o, where=""):
        if isinstance(o, dict):
            for k, v in o.items():
                yield from self.citations(v, f"{where}/{k}")
        elif isinstance(o, list):
            for i, x in enumerate(o):
                yield from self.citations(x, f"{where}/{i}")
        elif isinstance(o, str) and sr.is_citation(o):
            yield where, o

    def test_every_citation_of_the_committed_ledger_resolves(self) -> None:
        root = HERE.parent
        if not (root / "port/obligations.json").is_file():
            self.skipTest("this tree holds no ledger")
        ledger = json.loads((root / "port/obligations.json").read_text(encoding="utf-8"))
        symbols = sr.load(root)
        bad, seen = [], 0
        for where, c in self.citations(ledger):
            seen += 1
            r = sr.resolve_citation(c, root, symbols)
            if r["status"] in ("missing", "ambiguous"):
                bad.append(f"{where}: {c} -> {r['status']}: {r['detail']}")
        self.assertEqual(bad, [])
        self.assertGreater(seen, 1000)   # the ledger cites the tree everywhere; an empty walk is no pass

    def test_the_tests_it_cites_are_tests_and_run_by_their_path(self) -> None:
        root = HERE.parent
        ledger = json.loads((root / "port/obligations.json").read_text(encoding="utf-8")) if (root / "port/obligations.json").is_file() else None
        if ledger is None:
            self.skipTest("this tree holds no ledger")
        symbols = sr.load(root)
        tests = port_cli.Ledger(root).tests_of({"evidence": [c for _, c in self.citations(ledger)]}, symbols)
        self.assertTrue(tests)
        for t in tests:
            r = sr.resolve_citation(t["citation"], root, symbols)
            s = symbols.by_id[r["location"]["symbol"]][0]
            self.assertEqual(s["kind"], "test", t["citation"])
            if s["lang"] == "rust" and not s["test_target"]:
                self.assertTrue(t["command"].endswith(f" {s['qualified']} -- --exact"), t["command"])   # a bare name finds no unit test
                self.assertEqual(t["cwd"], "rust" if s["path"].startswith("rust/") and not s["path"].startswith("rust/board/")
                                 else "rust/board", t)   # the workspace of its crate: where the command runs
                self.assertEqual(t["command"].split()[0:2] in (["cargo", "test"], ["cargo", "host-test"]), True, t)


if __name__ == "__main__":
    unittest.main()
