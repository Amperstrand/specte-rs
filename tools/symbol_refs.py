#!/usr/bin/env python3
"""The reference schema of the traceability layer, and its resolver (docs/source-refs.md).

A reference names a thing of the tree by what it *is*, not by where it happens
to stand today: identity, location and evidence are separate.

  identity     what the reference names: an obligation id (`INV.review-read-whole`),
               a source symbol (`specte-model::parts::Model::with_parts`), a data
               entity (`spec#command.showaddr`), a text anchor of a document.
  location     where that thing is today: path and lines, derived data, kept in
               the navigation report (`tools/obligations.py --locations`,
               `tools/port.py nav`) and never in the canonical artifacts.
  evidence     what a run proved, at which revision: the runs of
               `port/ledger.json` and their records, historical, never rewritten
               to point at today's source.

The references of `port/ledger.json` are hand-written; the structured forms are:

  {"kind": "rust-symbol", "crate": "specte-model", "symbol": "Model::with_parts",
   "fingerprint": "struct:<16 hex>", "path_hint": "rust/model/src/parts.rs"}
  {"kind": "rust-test", "crate": "specte-device", "target": "review",
   "symbol": "a_slide_on_the_panel_scrolls_the_review_and_confirms_nothing"}
  {"kind": "py-symbol", "module": "specter_harness.spec", "symbol": "Story::expect"}
  {"kind": "text-anchor", "file": "rust/crypto/README.md", "find": "**What the review does not do yet.**"}
  {"kind": "spec-entity", "entity_type": "command", "id": "showaddr"}
  {"kind": "file", "path": "rust/crypto/README.md"}

The forms the ledger has always had are read as they are (no flag day):
a bare `"path"`, `{"file": ..., "find": ...}`, `{"file": ..., "test": ...}`.
`convert_refs()` upgrades those it can to the structured forms, deterministically,
and leaves the rest as they are, named in its report.

A resolution says one of:

  resolved            found, where the reference last said it was
  resolved-relocated  found somewhere else: the identity kept, the place moved
  formatting-only     same place, same structure, only the formatting changed
  content-changed     same place (or the identity's), the structure differs
  moved-candidate     the identity is elsewhere and the content differs: review
  ambiguous           more than one candidate: never silently chosen
  missing             the tree no longer has it
  config-dependent    found, under cfg conditions the reference does not name

Fingerprints are change indicators, not proof of equivalence: a moved body whose
structural fingerprint still matches is a relocation candidate, and one that
does not match is never silently accepted.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from source_index import build as build_index  # noqa: E402

STATUSES = ("resolved", "resolved-relocated", "formatting-only", "content-changed", "moved-candidate",
            "ambiguous", "missing", "config-dependent", "kept-legacy")
RUST_CITE, PY_CITE, SPEC_CITE = "rust#", "py#", "spec#"
REF_KINDS = ("rust-symbol", "rust-test", "py-symbol", "spec-entity", "text-anchor", "file")


class Resolution(dict):
    """What the resolver says of one reference: status, the stable citation, the
    location today (if any), and a detail when there is something to say. A
    string of evidence that carries several citations (`; `-joined) is resolved
    part by part: `parts` says each, and the status is the worst of them."""

    def __init__(self, status: str, citation: str, location: dict | None = None, detail: str = "",
                 candidates: list | None = None, parts: list | None = None) -> None:
        super().__init__(status=status, citation=citation, location=location or {},
                         detail=detail, candidates=candidates or [], parts=parts or [])


def find_line(path: Path, needle: str, start: int = 1) -> int:
    """The first line of a text file, from `start` on, that holds `needle` (as
    `tools/obligations.py` reads it; the same rule, kept in one place)."""
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if i >= start and needle in line:
            return i
    return 0


def test_line(path: Path, test: str) -> int:
    """The line of `fn <test>` (a `#[test]` above it) or of the unittest method
    `def <test>(self`: the rule of `tools/obligations.py`, kept in one place. Says
    `0` when the name is not in the file, and `-<line>` when it is there with no
    `#[test]` above it (a function, not a test)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if path.suffix == ".py":
        for i, line in enumerate(lines):
            if re.match(r"    def %s\(self" % re.escape(test), line):
                return i + 1
        return 0
    for i, line in enumerate(lines):
        if re.search(r"\bfn %s\(" % re.escape(test), line):
            if "#[test]" in "\n".join(lines[max(0, i - 6):i]):
                return i + 1
            return -(i + 1)
    return 0


# ------------------------------------------------------------------------ the index at hand

class Symbols:
    """The lookups over one index: by id, by the suffix of an id (the short
    names a person writes), by fingerprint, by the line of a file (what a
    text anchor falls inside), and by the file and id of a data entity."""

    def __init__(self, index: dict) -> None:
        self.index = index
        self.symbols = index["symbols"]
        self.entities = index["entities"]
        self.by_id: dict[str, list[dict]] = {}
        self.by_path: dict[str, list[dict]] = {}
        self.by_fp: dict[str, list[dict]] = {}
        self.by_name: dict[tuple[str, str], list[dict]] = {}
        self.by_owner_name: dict[tuple[str, str, str], list[dict]] = {}
        self.by_tail: dict[tuple[str, str, str], list[dict]] = {}   # what the last two names of an id answer
        self.by_entity: dict[tuple[str, str], list[dict]] = {}
        self.answering: dict[str, int] = {}   # how many symbols (no module declaration) answer a short citation
        for s in self.symbols:
            self.by_id.setdefault(s["id"], []).append(s)
            self.by_path.setdefault(s["path"], []).append(s)
            self.by_fp.setdefault(s["fp_struct"], []).append(s)
            if s["lang"] != "rust":
                continue
            self.by_name.setdefault((s["crate"], s["name"]), []).append(s)
            self.by_owner_name.setdefault((s["crate"], s["owner"], s["name"]), []).append(s)
            tail = s["qualified"].split("::")
            if len(tail) >= 2:
                self.by_tail.setdefault((s["crate"], tail[-2], tail[-1]), []).append(s)
            if s["kind"] != "mod":
                short = f"{s['crate']}::{s['owner']}::{s['name']}" if s["owner"] else f"{s['crate']}::{s['name']}"
                self.answering[short] = self.answering.get(short, 0) + 1
        for e in self.entities:
            self.by_entity.setdefault((e["path"], e["id"]), []).append(e)

    def by_suffix(self, crate: str, symbol: str) -> list[dict]:
        """The symbols of one crate whose qualified name ends in `symbol`:
        `Model::with_parts` finds `specte-model::parts::Model::with_parts`. No
        preference among them: two that answer one name are both candidates, and
        the resolver says `ambiguous` rather than pick."""
        tail = symbol.split("::")
        if len(tail) == 1:
            return self.by_name.get((crate, tail[0]), [])
        if len(tail) == 2:
            # `a::helper` is a method `helper` of an owner `a` - or a function `helper` of a
            # module `a`: both answer, and the resolver decides by identity, never by which
            return self.by_tail.get((crate, tail[0], tail[1]), [])
        return [s for s in self.symbols if s["crate"] == crate
                and s["qualified"].split("::")[-len(tail):] == tail]

    def uncrated_answering(self, symbol: str) -> list[dict]:
        """The symbols of the files no crate holds (a Rust file with no Cargo.toml
        above it - a tree made for a test): they are cited by name alone."""
        tail = symbol.split("::")
        if len(tail) == 1:
            return self.by_name.get(("", tail[0]), [])
        if len(tail) == 2:
            return self.by_owner_name.get(("", tail[0], tail[1]), [])
        return [s for s in self.symbols if s["lang"] == "rust" and not s["crate"]
                and s["qualified"].split("::")[-len(tail):] == tail]

    def around(self, path: str, line: int) -> list[dict]:
        """The symbols of one file whose lines hold `line`, innermost first."""
        here = [s for s in self.by_path.get(path, []) if s["line"] <= line <= s["end"]]
        return sorted(here, key=lambda s: (s["end"] - s["line"], s["line"]))

    def entity_at(self, path: str, eid: str) -> list[dict]:
        """The entities of one file whose id is `eid` (several when two flow files
        keep a transition of one key)."""
        return self.by_entity.get((path, eid), [])


def load(root: Path = ROOT) -> Symbols:
    """The symbols of the tree, read as it stands now. Not cached: a tree can change
    under a process (the tests rebuild a small tree many times), and a reader that
    wants one index for many lookups holds the Symbols it gets."""
    return Symbols(build_index(Path(root).resolve()))


# --------------------------------------------------------------------- resolving a reference

def _location(s: dict) -> dict:
    return {"path": s["path"], "line": s["line"], "end": s["end"], "symbol": s["id"]}


def cite_of(s: dict, symbols: "Symbols | None" = None) -> str:
    """A symbol as the ledger cites it: the crate and the owner and the name - an
    identity that a move between the files of a crate does not change. The module
    path is where the symbol lives today, not what it is: it stays out of the
    citation, and the resolver says where the symbol is. When two symbols of one
    crate answer that name (`helper` in two modules, one method of two impls),
    the short name would be an identity nobody could tell apart, and the
    qualified one is cited instead - the generator never writes a citation its
    resolver would call `ambiguous`."""
    if s["lang"] == "python":
        return f"{PY_CITE}{s['id']}"   # a Python module is the identity; a file is its path
    sym = f"{s['owner']}::{s['name']}" if s["owner"] else s["name"]
    short = f"{RUST_CITE}{s['crate']}::{sym}" if s["crate"] else f"{RUST_CITE}{sym}"
    if symbols is not None:
        # ... and when the short form is the full id of another symbol (a function `helper` of a
        # module `a` beside a method `helper` of an owner `a`), which would be read back as that one.
        # A module declaration shares the name of the file it wires; it is not a symbol and shadows none.
        other = [t for t in symbols.by_id.get(f"{s['crate']}::{sym}", []) if t["id"] != s["id"] and t["kind"] != "mod"]
        if other or symbols.answering.get(f"{s['crate']}::{sym}", 0) > 1:
            return f"{RUST_CITE}{s['id']}"
    return short


def _config_note(s: dict) -> str:
    return f"defined under cfg {', '.join(s['cfg'])}" if s.get("cfg") else ""


def _defined(syms: list[dict]) -> str:
    """What to say of one identity with its definitions: nothing, or the cfg it
    stands under - or that it is defined several times (two definitions under
    complementary cfg are one identity, one answer, and the first is where it
    is read)."""
    cfgs = sorted({c for m in syms for c in m["cfg"]})
    if len(syms) > 1:
        return f"defined {len(syms)} times" + (f" under cfg {', '.join(cfgs)}" if cfgs else "")
    return _config_note(syms[0])


def resolve_rust_symbol(ref: dict, symbols: Symbols) -> Resolution:
    """A `rust-symbol` reference: by crate and qualified name, with the path it
    was last seen in (`path_hint`) and the structural `fingerprint` it had."""
    crate, symbol = ref["crate"], ref["symbol"]
    hint, want_fp = ref.get("path_hint"), ref.get("fingerprint", "")
    want_fp = want_fp.replace("struct:", "")
    matches = [s for s in symbols.by_suffix(crate, symbol) if s["kind"] != "mod"]
    if not matches:
        exact = symbols.by_id.get(f"{crate}::{symbol}", [])
        matches = exact
    if not matches:
        return Resolution("missing", f"{RUST_CITE}{crate}::{symbol}", None,
                          f"no symbol {crate}::{symbol} in the index")
    if hint:
        at_hint = [s for s in matches if s["path"] == hint]
        if len(at_hint) == 1:
            matches = at_hint
    if len({s["id"] for s in matches}) > 1:   # decided by identity, never by how many definitions stand behind one
        return Resolution("ambiguous", f"{RUST_CITE}{crate}::{symbol}", None,
                          f"{len(matches)} candidates named {crate}::{symbol}",
                          [{"symbol": s["id"], "path": s["path"], "line": s["line"]} for s in matches[:8]])
    s = matches[0]
    cite = cite_of(s, symbols)   # the citation reads back as what was selected: a short name two symbols answer is written qualified
    same_fp = (not want_fp) or s["fp_struct"] == want_fp
    at_hint = s["path"] == (hint or s["path"])
    if want_fp and not same_fp:
        status = "content-changed" if at_hint else "moved-candidate"
        detail = (f"the structure differs ({want_fp} then, {s['fp_struct']} now)" if at_hint
                  else f"at {s['path']} now, and its structure differs from what the reference kept")
    elif not at_hint and hint:
        status = "resolved-relocated"
        detail = f"was at {hint}, is at {s['path']} now"
    else:
        status = "resolved"
        detail = _defined(matches)   # one identity, defined once or several times
    return Resolution(status, cite, _location(s), detail)


def resolve_rust_test(ref: dict, symbols: Symbols) -> Resolution:
    """A `rust-test` reference: crate, integration-test target, symbol - the
    way a test is run, which is its identity; the file is a hint."""
    crate, target, name = ref["crate"], ref.get("target", ""), ref["symbol"]
    hint = ref.get("path_hint")
    candidates = [s for s in symbols.symbols if s["kind"] == "test" and s["name"] == name
                  and s["crate"] == crate and (not target or s.get("test_target") == target
                                               or s["module"].endswith(f"tests::{target}"))]
    if not candidates and hint:
        candidates = [s for s in symbols.symbols if s["kind"] == "test" and s["name"] == name
                      and s["crate"] == crate and s["path"] == hint]
    if len(candidates) > 1 and hint:
        at_hint = [s for s in candidates if s["path"] == hint]
        if at_hint:
            candidates = at_hint
    if not candidates:
        cite = f"{RUST_CITE}{crate}::tests::{target}::{name}" if target else f"{RUST_CITE}{crate}::{name}"
        return Resolution("missing", cite, None, f"no test `{name}` of {crate}" + (f", target {target}" if target else ""))
    if len(candidates) > 1:
        return Resolution("ambiguous", f"{RUST_CITE}{candidates[0]['id']}", None,
                          f"{len(candidates)} tests named `{name}` in {crate}",
                          [{"symbol": s["id"], "path": s["path"]} for s in candidates[:8]])
    s = candidates[0]
    want = ref.get("fingerprint", "").replace("struct:", "")
    if want and want != s["fp_struct"]:
        return Resolution("content-changed", cite_of(s, symbols), _location(s),
                          f"the test body changed ({want} then, {s['fp_struct']} now)")
    status = "resolved-relocated" if hint and s["path"] != hint else "resolved"
    return Resolution(status, f"{RUST_CITE}{s['id']}", _location(s),
                      "" if status == "resolved" else f"was at {hint}, is at {s['path']} now")


def resolve_py_symbol(ref: dict, symbols: Symbols) -> Resolution:
    """A `py-symbol` reference: module and qualified name."""
    module, symbol = ref["module"], ref["symbol"]
    q = module.replace(".", "::") + "::" + symbol
    matches = symbols.by_id.get(q, []) or [s for s in symbols.symbols if s["qualified"].endswith("::" + symbol)
                                           and s["module"] == module]
    if not matches:
        return Resolution("missing", f"{PY_CITE}{q}", None, f"no Python symbol {q}")
    if len(matches) > 1:
        return Resolution("ambiguous", f"{PY_CITE}{q}", None, f"{len(matches)} named {q}",
                          [{"symbol": s["id"]} for s in matches[:8]])
    s = matches[0]
    want = ref.get("fingerprint", "").replace("struct:", "")
    if want and want != s["fp_struct"]:
        return Resolution("content-changed", cite_of(s, symbols), _location(s),
                          "the structure differs from what the reference kept")
    return Resolution("resolved", cite_of(s, symbols), _location(s), _config_note(s))


def resolve_spec_entity(ref: dict, symbols: Symbols) -> Resolution:
    """A `spec-entity` reference: the id is the identity (a state, a command, a
    transition key, a screen, a story); the file it is in is derived."""
    etype, eid = ref["entity_type"], ref["id"]
    for e in symbols.entities:
        if e["entity_type"] == etype and e["id"] == eid:
            return Resolution("resolved", f"{SPEC_CITE}{etype}.{eid}", {"path": e["path"], "entity": eid},
                              e.get("what", ""))
    return Resolution("missing", f"{SPEC_CITE}{etype}.{eid}", None,
                      f"the spec has no {etype} `{eid}`")


def resolve_text_anchor(ref: dict, root: Path, symbols: Symbols) -> Resolution:
    """A `text-anchor` reference: a file of the tree and the text a line of it
    holds. Upgraded to the symbol that line falls inside, when one does."""
    path = root / ref["file"]
    if not path.is_file():
        return Resolution("missing", f"{ref['file']}#find={ref['find']}", None, f"{ref['file']} is not in the tree")
    if not ref["find"]:
        return Resolution("missing", f"{ref['file']}#find=", None, "an anchor says a text; an empty one is none")
    line = find_line(path, ref["find"])
    if not line:
        return Resolution("missing", f"{ref['file']}#find={ref['find']}", None,
                          f"{ref['file']} holds no line with {ref['find']!r}")
    inside = symbols.around(ref["file"], line)
    if inside:
        s = inside[0]
        return Resolution("resolved", cite_of(s, symbols), _location(s), f"the line {line} is inside {s['id']}")
    return Resolution("resolved", f"{ref['file']}#find={ref['find']}", {"path": ref["file"], "line": line})


def resolve_file(ref: dict, root: Path) -> Resolution:
    path = root / ref["path"]
    if path.is_file():
        return Resolution("resolved", ref["path"], {"path": ref["path"]})
    return Resolution("missing", ref["path"], None, f"{ref['path']} is not in the tree")


def resolve_legacy(ref, root: Path, symbols: Symbols) -> Resolution:
    """The forms the ledger has always had: a bare path, `file` with `find`,
    `file` with `test`. Read as they are, cited without a line number, and
    upgraded to the symbol the anchor falls inside when one is there."""
    if isinstance(ref, str):
        return resolve_file({"path": ref}, root)
    if "file" not in ref:
        return Resolution("missing", str(ref), None, "a reference has a file, or a file with find or test")
    path = root / ref["file"]
    if not path.is_file():
        return Resolution("missing", ref["file"], None, f"{ref['file']} is not in the tree")
    if "test" in ref:
        line = test_line(path, ref["test"])
        if line == 0:
            return Resolution("missing", f"{ref['file']}#test:{ref['test']}", None,
                              f"{ref['file']} has no test `{ref['test']}`")
        if line < 0:
            return Resolution("content-changed", f"{ref['file']}#test:{ref['test']}", None,
                              f"`{ref['test']}` is there, but no #[test] stands above it")
        inside = [s for s in symbols.around(ref["file"], line) if s["name"] == ref["test"]]
        if inside:
            s = inside[0]
            cite = cite_of(s, symbols)
            return Resolution("resolved", cite, _location(s))
        return Resolution("resolved", f"{ref['file']}#test:{ref['test']}", {"path": ref["file"], "line": line})
    if "find" in ref:
        return resolve_text_anchor({"file": ref["file"], "find": ref["find"]}, root, symbols)
    return resolve_file({"path": ref["file"]}, root)


def resolve(ref, root: Path = ROOT, symbols: Symbols | None = None) -> Resolution:
    """One reference, in any form it is written, resolved against the tree."""
    root = Path(root).resolve()
    symbols = symbols or load(root)
    if isinstance(ref, str):
        return resolve_legacy(ref, root, symbols)
    kind = ref.get("kind")
    if kind == "rust-symbol":
        return resolve_rust_symbol(ref, symbols)
    if kind == "rust-test":
        return resolve_rust_test(ref, symbols)
    if kind == "py-symbol":
        return resolve_py_symbol(ref, symbols)
    if kind == "spec-entity":
        return resolve_spec_entity(ref, symbols)
    if kind == "text-anchor":
        if "test" in ref:   # a named test of a file no crate holds: the anchor is the name
            return resolve_legacy({"file": ref["file"], "test": ref["test"]}, root, symbols)
        return resolve_text_anchor(ref, root, symbols)
    if kind == "file":
        return resolve_file(ref, root)
    if "file" in ref:   # the legacy forms, as they are
        return resolve_legacy(ref, root, symbols)
    return Resolution("missing", json.dumps(ref, sort_keys=True), None, "a kind the resolver does not read")


# ------------------------------------------------------------------ resolving a citation

#   rust#<crate>::<Owner>::<name>      a Rust symbol of one crate, by what it is
#   py#<module>::<Class>::<name>       a Python symbol; its module is its path
#   spec#<type>.<id>                   a thing of the spec's data: state, command, transition, ...
#   <file>#find=<text>                 a line of a file holding the text
#   <file>#test:<name>                 a named test of a file the index does not hold
#   <file>#<id>                        a named thing of a data file: a row, an item, an entry
CITATION = re.compile(r"^(?:(rust|py|spec)#(.+)|(.+?)#(?:find=(.*)|test:(.+)|(.+))|(.*))$", re.S)
CITED = re.compile(r"^(?:(?:rust|py|spec)#|[A-Za-z0-9_./-]+#)")   # what a citation begins by
NAMESPACED = re.compile(r"^(?:rust|py|spec)#")
LINE_CITATION = re.compile(r"^([A-Za-z0-9_./-]+\.[A-Za-z0-9]+):(\d+)(?:\s+\(`([^`]+)`\))?$")
# how bad a status is, the worst last: a string of several citations takes the worst of them
WORST = {"resolved": 0, "config-dependent": 1, "formatting-only": 2, "kept-legacy": 3, "resolved-relocated": 4,
         "content-changed": 5, "moved-candidate": 6, "ambiguous": 7, "missing": 8}


def is_citation(text: str) -> bool:
    """Whether a string of evidence is a citation (begins as one: `rust#`, `spec#`,
    `path#...`), rather than a record of a run or a word about an issue - those say
    where they are already, and some of them merely contain a `#` of their own."""
    return bool(CITED.match(text.strip()))


def split_citations(text: str) -> list[str]:
    """The citations one string of evidence carries. The ledger joins several
    proofs with `; ` and notes a citation in parentheses after it
    (`rust#specte-board::Facts::status (`!status`: ...)`): a part that begins as
    a citation begins one, and a namespaced identity ends where its note begins.
    An anchor, or a record of a run, goes on until the next part that begins as
    a citation."""
    parts = text.strip().split("; ")
    out, current = [], parts[0]
    for part in parts[1:]:
        if CITED.match(part) or LINE_CITATION.match(part):
            out.append(current)
            current = part
        else:
            current += "; " + part
    out.append(current)
    return [c.split(" (", 1)[0] if NAMESPACED.match(c) else c for c in out]


def resolve_fragment(path: str, fragment: str, root: Path, symbols: Symbols) -> Resolution:
    """`<file>#<id>`: a named thing of a data file - a row of the port map, an
    item of the legacy map, an input of a screen, an entry of the registry. The
    id is the identity; the file says which data holds it, and the index says
    whether it still does. Nothing is guessed: an id the index does not hold is
    `missing`."""
    citation = f"{path}#{fragment}"
    if not (root / path).is_file():
        return Resolution("missing", citation, None, f"{path} is not in the tree")
    here = symbols.entity_at(path, fragment)
    if not here:
        return Resolution("missing", citation, None, f"the index holds nothing named `{fragment}` in {path}")
    said = here[0].get("what") or (f"{len(here)} rows of the spec answer this key" if len(here) > 1 else "")
    return Resolution("resolved", citation, {"path": path, "entity": fragment}, said)


def _resolve_one(c: str, citation: str, root: Path, symbols: Symbols) -> Resolution:
    """One citation, in any form of the grammar, against the tree."""
    legacy = LINE_CITATION.match(c)
    if legacy and (root / legacy.group(1)).is_file():
        path, line = legacy.group(1), int(legacy.group(2))
        detail = "a line citation of the form the committed ledger was written in (tools/obligations.py --write for the stable form)"
        if legacy.group(3):
            inside = [s for s in symbols.around(path, line) if s["name"] == legacy.group(3)]
            if inside:
                return Resolution("resolved", cite_of(inside[0], symbols), _location(inside[0]), detail)
        return Resolution("resolved", c, {"path": path, "line": line}, detail)
    m = CITATION.match(c)
    if not m:
        return Resolution("missing", c, None, "not a citation this resolver reads")
    ns, ident, path, find, test, fragment, plain = m.groups()
    if ns == "rust":
        # a module declaration shares the name of the file it wires; it is not
        # what a citation of a symbol names, and it does not shadow one either
        # decided by identity, as the structured references are: several definitions of one
        # identity (two under complementary cfg) are one answer, wherever the resolver is asked
        exact = [s for s in symbols.by_id.get(ident, []) if s["kind"] != "mod"]
        if exact:
            return Resolution("resolved", c, _location(exact[0]), _defined(exact))
        crate, _, tail = ident.partition("::")
        short = [s for s in (symbols.by_suffix(crate, tail) if tail else exact) if s["kind"] != "mod"]
        if tail and "::" not in tail:
            # `crate::name` is how a function, a const, a type is cited (the generator counts no
            # method under it): a method of that name answers `crate::Owner::name`, not this
            short = [s for s in short if not s["owner"]]
        if not short and not exact:
            short = [s for s in symbols.uncrated_answering(ident) if s["kind"] != "mod"]
        if len({s["id"] for s in short}) == 1:
            return Resolution("resolved", c, _location(short[0]), _defined(short))
        return Resolution("missing" if not short else "ambiguous", c,
                          None, f"{len(short)} symbols named {ident}" if short else f"no symbol {ident}")
    if ns == "py":
        found = symbols.by_id.get(ident, [])
        if found:   # one identity, however many definitions stand behind it
            return Resolution("resolved", c, _location(found[0]), _defined(found))
        return Resolution("missing" if not found else "ambiguous", c, None,
                          f"no Python symbol {ident}" if not found else f"{len(found)} symbols named {ident}")
    if ns == "spec":
        etype, _, eid = ident.partition(".")
        return resolve_spec_entity({"entity_type": etype, "id": eid}, symbols)
    if path and find is not None:
        return resolve_text_anchor({"file": path, "find": find}, root, symbols)
    if path and test is not None:
        return resolve_legacy({"file": path, "test": test}, root, symbols)
    if path:
        return resolve_fragment(path, fragment, root, symbols)
    return resolve_file({"path": plain}, root)


def resolve_citation(citation: str, root: Path = ROOT, symbols: Symbols | None = None) -> Resolution:
    """A stable citation, as the generated ledger cites one, resolved back to
    where the thing is today (for the navigation report and the agent's window).
    A string that carries several citations (`; `-joined proofs) is resolved
    part by part: the status is the worst of them and `parts` says each. A
    citation of the old form (`path:line`, `path:line (`test`)`) is read as the
    file and the line it names: the ledger was written in that form, and it
    stays readable until it is regenerated."""
    root = Path(root).resolve()
    symbols = symbols or load(root)
    citation = citation.strip()
    parts = split_citations(citation)
    said = [_resolve_one(c, citation, root, symbols) for c in parts]
    if len(said) == 1:
        return said[0]
    worst = max(said, key=lambda r: WORST.get(r["status"], 0))
    bad = [r for r in said if WORST.get(r["status"], 0) >= WORST["ambiguous"]]
    detail = ""
    if worst["status"] in ("missing", "ambiguous", "content-changed", "moved-candidate"):
        detail = f"{worst['citation']}: {worst['status']}" + (f": {worst['detail']}" if worst["detail"] else "")
    return Resolution(worst["status"], citation, None, detail,
                      [{"citation": r["citation"], "status": r["status"], "detail": r["detail"]} for r in bad],
                      [{"citation": r["citation"], "status": r["status"], "location": r["location"],
                        "detail": r["detail"]} for r in said])


# ------------------------------------------------------------------ the conversion

def _reads_back(ref: dict, s: dict, root: Path, symbols: Symbols) -> bool:
    """Whether a structured reference resolves today to the symbol it was made
    for - what the generator holds itself to, asked before the reference is written."""
    said = resolve(ref, root, symbols)
    return said["status"] == "resolved" and (said["location"] or {}).get("symbol") == s["id"]


def convert_ref(ref, root: Path, symbols: Symbols) -> tuple[dict | str, str, str]:
    """(the reference in its structured form - or the original when the tree
    does not say one confidently - what was done, the citation it gives).

    The conversion is deterministic: the same tree and the same reference give
    the same answer. Where the anchor falls inside a symbol - the innermost
    one - the reference becomes that symbol, with the path it was found at as
    a hint and the structural fingerprint it had; where it does not, the
    anchor itself is the identity (a text anchor of a document, a data file,
    a named test). A record that only carries a file - the result of a run,
    with the reader that reads it - is no reference to the source: it is left
    as the generator reads it."""
    root = Path(root).resolve()
    if isinstance(ref, str):
        return ref, "kept: a file of the tree", ref
    if "kind" in ref:
        return ref, "kept: already structured", resolve(ref, root, symbols)["citation"]
    if "file" not in ref:
        return ref, "kept: no file", str(ref)
    if set(ref) - {"file", "find", "test"}:
        return ref, "kept: a record, not a reference to the source", ref["file"]
    path = root / ref["file"]
    if "test" in ref:
        line = test_line(path, ref["test"]) if path.is_file() else 0
        inside = [s for s in symbols.around(ref["file"], abs(line)) if s["name"] == ref["test"]] if line else []
        if line > 0 and len(inside) == 1:
            s = inside[0]
            if s["lang"] == "rust":
                new = {"kind": "rust-test", "crate": s["crate"], "symbol": s["name"],
                       "path_hint": s["path"], "fingerprint": "struct:" + s["fp_struct"]}
                if s.get("test_target"):
                    new["target"] = s["test_target"]
                if not _reads_back(new, s, root, symbols):
                    # another test of the file has its name (two inline modules): said as the symbol it is
                    new = {"kind": "rust-symbol", "crate": s["crate"], "symbol": s["qualified"],
                           "path_hint": s["path"], "fingerprint": "struct:" + s["fp_struct"]}
                    if not _reads_back(new, s, root, symbols):
                        return ({"kind": "text-anchor", "file": ref["file"], "test": ref["test"]},
                                f"kept: `{ref['test']}` of {ref['file']} is not told from its namesakes",
                                f"{ref['file']}#test:{ref['test']}")
                return (new, f"converted: the test `{ref['test']}` of {s['path']}", cite_of(s, symbols))
            return ({"kind": "py-symbol", "module": s["module"], "symbol": s["qualified"].split("::")[-1]
                     if not s["owner"] else f"{s['owner']}::{s['name']}",
                     "path_hint": s["path"], "fingerprint": "struct:" + s["fp_struct"]},
                    f"converted: the test `{ref['test']}` of {s['path']}", f"{PY_CITE}{s['id']}")
        if line > 0:
            return ({"kind": "text-anchor", "file": ref["file"], "test": ref["test"]},
                    f"kept: `{ref['test']}` of {ref['file']} is not a symbol the index holds",
                    f"{ref['file']}#test:{ref['test']}")
        return ref, "kept: the tree does not have this test", f"{ref['file']}#test:{ref['test']}"
    if "find" in ref:
        line = find_line(path, ref["find"]) if path.is_file() else 0
        inside = symbols.around(ref["file"], line) if line else []
        if line and inside:
            # the innermost symbol the anchor falls inside: a line of a method is in its
            # class too, and it is the method the anchor names
            s = inside[0]
            if s["lang"] == "rust":
                symbol = f"{s['owner']}::{s['name']}" if s["owner"] else s["name"]
                new = {"kind": "rust-symbol", "crate": s["crate"], "symbol": symbol,
                       "path_hint": s["path"], "fingerprint": "struct:" + s["fp_struct"]}
                if not _reads_back(new, s, root, symbols):
                    # two symbols of the file answer that name (a `helper` in two inline modules,
                    # where the path tells neither): the reference says the module too
                    new = dict(new, symbol=s["qualified"])
                    if not _reads_back(new, s, root, symbols):
                        return ({"kind": "text-anchor", "file": ref["file"], "find": ref["find"]},
                                f"kept: the anchor falls inside {s['id']}, which no reference tells from its namesakes",
                                f"{ref['file']}#find={ref['find']}")
                return (new, f"converted: the anchor falls inside {s['id']}", f"{RUST_CITE}{s['id']}")
            return ({"kind": "py-symbol", "module": s["module"],
                     "symbol": (f"{s['owner']}::{s['name']}" if s["owner"] else s["name"]),
                     "path_hint": s["path"], "fingerprint": "struct:" + s["fp_struct"]},
                    f"converted: the anchor falls inside {s['id']}", f"{PY_CITE}{s['id']}")
        if line:
            return ({"kind": "text-anchor", "file": ref["file"], "find": ref["find"]},
                    "kept: the anchor is a place of a document, not a symbol", f"{ref['file']}#find={ref['find']}")
        return ({"kind": "text-anchor", "file": ref["file"], "find": ref["find"]},
                "kept: the tree does not hold the anchor", f"{ref['file']}#find={ref['find']}")
    return {"kind": "file", "path": ref["file"]}, "converted: a file of the tree", ref["file"]


def convert_refs(notes: dict, root: Path = ROOT, symbols: Symbols | None = None) -> tuple[dict, list[dict]]:
    """The whole hand-written half (`port/ledger.json`) in its structured form,
    with a report of every reference: what it was, what it became. The notes'
    shape and every other field are kept exactly; only references change, and
    only where the tree says one confidently."""
    root = Path(root).resolve()
    symbols = symbols or load(root)
    report: list[dict] = []

    def walk(o, where: str):
        if isinstance(o, dict):
            # a reference names a file, and a text or a test of it. A record of a run
            # (`{"file": ..., "reader": ...}`) says who reads the file: the generator
            # reads it as it stands, so it is never rewritten here
            if isinstance(o.get("file"), str) and ("find" in o or "test" in o
                                                  or not (set(o) - {"file"})):
                new, said, citation = convert_ref(o, root, symbols)
                report.append({"where": where, "was": o, "now": new if new != o else None,
                               "citation": citation, "what": said})
                return new
            return {k: walk(v, f"{where}/{k}") for k, v in o.items()}
        if isinstance(o, list):
            return [walk(x, f"{where}/{i}") for i, x in enumerate(o)]
        return o

    return walk(notes, ""), report


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="The reference resolver (docs/source-refs.md).")
    ap.add_argument("--resolve", metavar="CITATION|JSON", help="resolve one citation or JSON reference")
    ap.add_argument("--root", type=Path, default=ROOT)
    args = ap.parse_args(argv)
    if not args.resolve:
        ap.print_help()
        return 2
    try:
        ref = json.loads(args.resolve)
    except json.JSONDecodeError:
        ref = args.resolve
    r = resolve(ref, args.root) if not isinstance(ref, str) or not is_citation(ref) \
        else resolve_citation(ref, args.root)
    print(json.dumps(dict(r), indent=1, ensure_ascii=False))
    return 0 if r["status"] not in ("missing", "ambiguous") else 1


if __name__ == "__main__":
    sys.exit(main())
