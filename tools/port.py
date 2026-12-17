#!/usr/bin/env python3
"""The agent's window on the port's data: what is owed, where it lives, what proves it.

  .venv/bin/python tools/port.py <command> [options]      (docs/source-refs.md says the layer)

  status                       the counts of the committed ledger (port/obligations.json)
  next [--n 5]                 the first work units the ledger gives, with what each closes
  context <obligation-id>      ONE obligation as a compact packet: statement, status,
                               acceptance, sources and their places today, the tests that
                               judge it, what it waits on, what remains --text (default) or --json
  symbol <query>               one symbol of the tree: where, signature, fingerprints, the
                               obligations that cite it
  tests <obligation-id>|--symbol <q>|--module <m>   the tests that judge a thing, with the
                               exact command each runs by
  gaps [--module <m>]          what is owed, by module or family of the spec
  impact [--baseline <file>]   the tree against a saved index (`port index --out`): symbols
                               added, removed, moved, changed - and the obligations and tests
                               the changes touch. Says what it cannot know, too
  validate                     every reference and citation, resolved; the ones that are not,
                               said so (exit 1 when one is missing or ambiguous)
  index [--out FILE]           the source index, deterministic (build/ is not committed)
  nav [--obligation <id>]      where every citation is today: path and line, for a human or
                               an agent that wants to click
  convert-refs [--write]       the hand-written references of port/ledger.json in their
                               structured form, with a report of what was kept and why
  parity <file.json>           a function-parity map (schemas/function-parity-map.schema.json)
                               checked against this tree

Everything here reads the tree and the committed generated files as they are; nothing
needs the legacy tree, cargo or a board, and nothing writes unless `--out` or `--write`
says so. The context packet is deterministic: the same tree gives the same bytes, and a
limit is a limit (--max-bytes, --max-lines) - what does not fit is named, never dropped
silently. An unresolved reference is shown as unresolved; a dependency the syntax cannot
see is said to be unseen. Nothing here judges the work: `tools/gate.sh` does.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import symbol_refs as sr  # noqa: E402
from source_index import build as build_index, render as render_index  # noqa: E402

LEDGER = "port/obligations.json"
NOTES = "port/ledger.json"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def die(said: str) -> int:
    print(f"port: {said}", file=sys.stderr)
    return 2


# ----------------------------------------------------------------- the ledger at hand

class Ledger:
    """The committed generated ledger (port/obligations.json) and the hand-written half
    (port/ledger.json), with the lookups an agent asks for: by id, by story, by symbol."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.data = load(root / LEDGER) if (root / LEDGER).is_file() else None
        self.notes = load(root / NOTES) if (root / NOTES).is_file() else {}
        self.by_id = OrderedDict((e["id"], e) for e in (self.data or {}).get("obligations", []))
        self.obligations = (self.data or {}).get("obligations", [])
        self.units = (self.data or {}).get("backlog", [])
        self._cited: dict[str, list[str]] | None = None

    def unit_of(self, oid: str) -> dict | None:
        for u in self.units:
            if oid in u["closes"]:
                return u
        return None

    def cited_by(self, symbols: sr.Symbols, root: Path) -> dict[str, list[str]]:
        """What the evidence of the obligations cites, once resolved: by the
        citation of each part of it, by the symbol or the entity it is today, and by
        the string as it stands in the ledger. The ledger cites `Owner::name`; an
        agent asks for `crate::module::Owner::name`: both find the same row."""
        if self._cited is not None:
            return self._cited
        cited: dict[str, list[str]] = {}
        for e in self.obligations:
            for c in e.get("evidence", []):
                if not sr.is_citation(c):
                    continue
                said = sr.resolve_citation(c, root, symbols)
                for part in said["parts"] or [said]:
                    keys = {part["citation"], c}
                    loc = part.get("location") or {}
                    if loc.get("symbol") in symbols.by_id:
                        keys.add(("py#" if symbols.by_id[loc["symbol"]][0]["lang"] == "python" else "rust#") + loc["symbol"])
                    if loc.get("entity"):
                        keys.add(f"{loc['path']}#{loc['entity']}")
                    for k in keys:
                        row = cited.setdefault(k, [])
                        if e["id"] not in row:
                            row.append(e["id"])
        self._cited = cited
        return cited

    def citing(self, citation: str, symbols: "sr.Symbols | None" = None) -> list[str]:
        """The obligations whose evidence cites this citation."""
        exact = [e["id"] for e in self.obligations if citation in e.get("evidence", [])]
        if symbols is None:
            return exact
        resolved = self.cited_by(symbols, self.root).get(citation, [])
        return list(OrderedDict.fromkeys(exact + resolved))

    def tests_of(self, e: dict, symbols: sr.Symbols) -> list[dict]:
        """The tests an obligation's evidence names, each with the command it runs by
        and the directory it runs in - read from the index, not from the string: a
        cited function is no test, and a test of `mod tests` is run by its path, not
        by its bare name."""
        out = []
        for c in e.get("evidence", []):
            if not sr.is_citation(c):
                continue
            said = sr.resolve_citation(c, self.root, symbols)
            for part in said["parts"] or [said]:
                loc = part.get("location") or {}
                found = symbols.by_id.get(loc.get("symbol", ""), [])
                if len(found) == 1 and found[0]["kind"] == "test":
                    where, command = command_of(found[0], self.root)
                    out.append(OrderedDict(citation=part["citation"], cwd=where, command=command))
                elif "#test:" in part["citation"] and part["citation"].split("#", 1)[0].endswith(".py"):
                    # a named test of a Python file the index does not hold: the file is run
                    out.append(OrderedDict(citation=part["citation"], cwd=".",
                                           command=f".venv/bin/python {part['citation'].split('#', 1)[0]}"))
        seen, uniq = set(), []
        for t in out:
            if t["citation"] not in seen:
                seen.add(t["citation"])
                uniq.append(t)
        return uniq


def cargo_of(path: str, root: Path) -> tuple[str, str]:
    """(the directory cargo runs in, the cargo command) for a Rust file of the tree.
    A crate is run in the workspace it is a member of: `rust/`, built for the host;
    or `rust/board`, a workspace of its own that builds for the board by default and
    tests on the host through its alias `host-test` (`docs/development.md`). Both
    are read from the tree - the manifest with members above the crate, the alias
    in the config beside it - never assumed. A crate no workspace holds is run in
    its own directory."""
    root = root.resolve()
    here = (root / path).parent
    workspace = crate = None
    for d in (here, *here.parents):
        manifest = d / "Cargo.toml"
        if manifest.is_file():
            text = manifest.read_text(encoding="utf-8", errors="replace")
            if crate is None and re.search(r'^name\s*=\s*"', text, re.M):
                crate = d
            if re.search(r"^\[workspace\]", text, re.M) and re.search(r"^members\s*=", text, re.M):
                workspace = d
                break
        if d == root:
            break
    workspace = (workspace or crate or here).resolve()
    config = workspace / ".cargo" / "config.toml"
    host_test = config.is_file() and re.search(r'^host-test\s*=\s*"test\b', config.read_text(encoding="utf-8", errors="replace"), re.M)
    return (workspace.relative_to(root).as_posix() or "."), ("cargo host-test" if host_test else "cargo test")


def command_of(s: dict, root: Path) -> tuple[str, str]:
    """(the directory of the tree the command runs in, the command) that runs a test
    and it alone, from what the index knows of it: a Rust test in the workspace of
    its crate (`cargo_of`) - an integration test by its target and its name, a unit
    test by its path in the crate (`--exact` with a bare name would find none of a
    `mod tests`); a Python unittest by its file, from the root. A module the files
    under `tests/` share is compiled into each target that declares it, under the
    path its declaring file gives - which no syntax-level index reads - so its test
    is run by its name."""
    if s["lang"] == "python":
        return ".", f".venv/bin/python {s['path']}"
    where, cargo = cargo_of(s["path"], root)
    package = f"-p {s['crate']} " if s["crate"] else ""
    if s.get("test_target"):
        return where, f"{cargo} {package}--test {s['test_target']} {s['name']}"
    if "/examples/" in s["path"]:   # a test of an example: a target of its own
        return where, f"{cargo} {package}--example {s['path'].split('/examples/')[1][:-3]} {s['qualified'].split('::', 1)[1]} -- --exact"
    if s["module"].startswith("tests::") and not s["path"].rsplit("/tests/", 1)[0].endswith("/src"):
        return where, f"{cargo} {package}{s['name']}"   # a file under the crate's `tests/` no target of its own: the targets share it
    return where, f"{cargo} {package}{s['qualified']} -- --exact"


def as_one_line(where: str, command: str) -> str:
    """The command as it is typed: from the directory it runs in (`cd rust/board &&
    cargo host-test ...`), or as it is when that is the root."""
    return command if where == "." else f"cd {where} && {command}"


def parts_of(citation: str, root: Path, symbols: sr.Symbols) -> list[dict]:
    """The citations one string of evidence carries, each with what the resolver says
    of it: a `; `-joined list of proofs is several rows, each with its own place."""
    said = sr.resolve_citation(citation, root, symbols)
    return said["parts"] or [dict(said)]


# ----------------------------------------------------------------- one obligation's context

def context_packet(ledger: Ledger, oid: str, symbols: sr.Symbols, root: Path,
                   max_bytes: int = 6000, max_lines: int = 3) -> OrderedDict:
    """One obligation, everything an agent needs to work on it, nothing more: the
    statement, the criteria, the sources where they are today, the tests and their
    commands, what it waits on, what remains. Deterministic: the same tree gives the
    same packet; the limits are named, never silently applied."""
    if oid not in ledger.by_id:
        near = [i for i in ledger.by_id if oid.rsplit(".", 1)[-1].lower() in i.lower()][:6]
        raise KeyError(f"no obligation `{oid}`" + (f"; the ledger gives {', '.join(near)}" if near else ""))
    e = ledger.by_id[oid]
    unit = ledger.unit_of(oid)

    rows: list[tuple[str, dict]] = []   # the citation of each part of the evidence, and what the resolver says of it
    for c in e.get("evidence", []):
        if sr.is_citation(c):   # a record of a run says where it is already (its path and commit are in the string)
            rows += [(p["citation"], p) for p in parts_of(c, root, symbols)]
    evidence = []
    for c, r in rows:
        loc = r.get("location") or {}
        evidence.append(OrderedDict(citation=c, status=r.get("status"),
                                    at=f"{loc.get('path')}:{loc.get('line')}" if loc.get("line") else (loc.get("path") or ""),
                                    said=r.get("detail") or ""))
    tests = ledger.tests_of(e, symbols)
    related = OrderedDict(
        waits_on=[o for o in e.get("waits_on", []) if o in ledger.by_id],
        about=[o for o in e.get("about", []) if o in ledger.by_id],
        cited_by=[i for i in ledger.citing(f"spec#story.{e.get('story')}", symbols) if i != oid] if e.get("story") else [],
        unit_closes=[c for c in (unit or {}).get("closes", []) if c != oid])
    remaining = OrderedDict(
        unit=(unit or {}).get("title"),
        acceptance=(unit or {}).get("acceptance") or e.get("acceptance"),
        verification=(unit or {}).get("verification") or e.get("verification"),
        issue=(unit or {}).get("claimed") or "")
    excerpts = []
    used = 0
    cut = False
    for c, r in rows:
        if used >= max_bytes:
            cut = True
            continue
        loc = r.get("location") or {}
        path, line = loc.get("path"), loc.get("line")
        if not path or not (root / path).is_file() or not line:
            continue
        try:
            lines = (root / path).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        head = [l for l in lines[line - 1:line - 1 + max_lines]]
        if not head:
            continue
        excerpt = OrderedDict(citation=c, at=f"{path}:{line}",
                              lines=head[:max_lines], more=max(0, min(len(lines) - line, max_lines)))
        excerpts.append(excerpt)
        used += sum(len(l) for l in head)
    if cut:
        excerpts.append(OrderedDict(excerpt="[the byte limit of this packet was reached]"))
    return OrderedDict(
        id=oid, category=e["category"], title=e["title"], status=e.get("status", "open"),
        tier=e.get("tier", ""), executors=e.get("executors", []),
        statement=e.get("partial") or e["title"],
        acceptance=e.get("acceptance", ""), verification=e.get("verification", ""),
        evidence=evidence, tests=tests, related=related, remaining=remaining,
        excerpts=excerpts,
        unresolved=list(OrderedDict.fromkeys(r["citation"] for r in evidence if r["status"] in ("missing", "ambiguous"))),
        source=e.get("source", ""),
    )


def render_context(packet: OrderedDict, ledger: Ledger) -> str:
    """The packet as a person or an agent reads it: headings, one line each, and the
    commands to run, all deterministic."""
    L = [f"# {packet['id']} ({packet['status']})", "", packet["title"], ""]
    L.append(f"- category: {packet['category']} ({packet['source']})")
    if packet["tier"]:
        L.append(f"- tier: {packet['tier']}; executors: {', '.join(packet['executors']) or 'none'}")
    L.append(f"- acceptance: {packet['acceptance']}")
    L.append(f"- verification: {packet['verification']}")
    if packet["unresolved"]:
        L.append(f"- UNRESOLVED: {', '.join(packet['unresolved'])}")
    for name, refs in packet["related"].items():
        if refs:
            L.append(f"- {name}: {', '.join(refs)}")
    L.append("")
    L.append("## where it lives today")
    for r in packet["evidence"]:
        at = f" -> {r['at']}" if r["at"] else ""
        L.append(f"- {r['citation']}{at}" + (f"  [{r['status']}]" if r["status"] not in ("resolved",) else ""))
    if packet["tests"]:
        L.append("")
        L.append("## the tests, and how to run them")
        for t in packet["tests"]:
            L.append(f"- {as_one_line(t['cwd'], t['command'])}    ({t['citation']})")
    L.append("")
    L.append("## what remains")
    L.append(f"- work unit: {packet['remaining']['unit']}")
    L.append(f"- acceptance: {packet['remaining']['acceptance']}")
    if packet["remaining"]["issue"]:
        L.append(f"- claimed: {packet['remaining']['issue']}")
    if packet["excerpts"]:
        L.append("")
        L.append("## the source, in place")
        for x in packet["excerpts"]:
            if "excerpt" in x:   # the packet was cut: said so, never silently
                L.append(f"    {x['excerpt']}")
                continue
            L.append(f"    {x['citation']}  ({x['at']})")
            for l in x.get("lines", []):
                L.append(f"      {l}")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------ impact analysis

def impact(baseline: dict, now: dict, ledger: Ledger, symbols: sr.Symbols, root: Path) -> OrderedDict:
    """The tree against a saved index: symbols added, removed, moved and changed, and the
    obligations and tests the change touches - by the citations they carry. A formatting
    change is told apart from a change of content by the structural fingerprint. What a
    syntax-level index cannot see is said at the end, not hidden."""
    def by_identity(index: dict) -> dict:
        # every definition an identity has, kept: an inherent method and the method of a
        # trait impl share one id (`ChipEntropy::fill`), and so do two definitions under
        # complementary cfg - a change in any of them is a change of the identity
        groups: dict[str, list[dict]] = {}
        for s in index["symbols"]:
            groups.setdefault(s["id"], []).append(s)
        return {sid: sorted(v, key=lambda s: (s["path"], s["line"])) for sid, v in groups.items()}

    old, new = by_identity(baseline), by_identity(now)
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    moved, formatting, changed = [], [], []
    for sid in sorted(set(old) & set(new)):
        was, is_ = old[sid], new[sid]
        if sorted(s["path"] for s in was) != sorted(s["path"] for s in is_):
            moved.append(sid)   # the identity kept, the place moved
        if sorted(s["fp_struct"] for s in was) != sorted(s["fp_struct"] for s in is_):
            changed.append(sid)   # said on its own: a move hides no change of content
        elif (not moved or moved[-1] != sid) and sorted(s["fp_text"] for s in was) != sorted(s["fp_text"] for s in is_):
            formatting.append(sid)
    then = sr.Symbols(baseline)   # the index as it was saved, for what a citation named that day
    # a symbol that moved into another module (an `impl` carried into a file of its own) has
    # another id and the citation it had: it moved, it was not removed and added. Matched by
    # that citation, only where it is one symbol's on each side
    gone, came = {}, {}
    for sid in removed:
        gone.setdefault(sr.cite_of(old[sid][0], then), []).append(sid)
    for sid in added:
        came.setdefault(sr.cite_of(new[sid][0], symbols), []).append(sid)
    relocated = {}
    for c in sorted(set(gone) & set(came)):
        if len(gone[c]) == 1 and len(came[c]) == 1:
            relocated[gone[c][0]] = came[c][0]
    for was, is_ in relocated.items():
        removed.remove(was)
        added.remove(is_)
        moved.append(is_)
        if sorted(s["fp_struct"] for s in old[was]) != sorted(s["fp_struct"] for s in new[is_]):
            changed.append(is_)
    moved, changed = sorted(moved), sorted(changed)

    def named_by(parts: list[dict]) -> list[str]:
        return [p["location"]["symbol"] for p in parts if (p.get("location") or {}).get("symbol")]

    cited = {}
    for e in ledger.obligations:
        for c in e.get("evidence", []):
            if not sr.is_citation(c):
                continue
            names = named_by(parts_of(c, root, symbols))
            if sr.NAMESPACED.match(c):
                # a symbol removed since the baseline is in no location today: read against
                # the baseline, its citation still names the obligations that cited it
                was = sr.resolve_citation(c, root, then)
                names += named_by(was["parts"] or [dict(was)])
            for sid in dict.fromkeys(names):
                row = cited.setdefault(sid, [])
                if e["id"] not in row:
                    row.append(e["id"])
    touched = {sid for sid in set(moved) | set(changed) | set(formatting) | set(removed)
               if (old.get(sid) or new.get(sid) or [{}])[0].get("kind") == "test"}
    return OrderedDict(
        baseline=OrderedDict(counts=baseline.get("counts", {}), saved_as="a source index this tree was saved as"),
        now=now.get("counts", {}),
        symbols=OrderedDict(added=added, removed=removed, moved=moved, relocated=relocated,
                            content_changed=changed, formatting_only=formatting),
        obligations_touched=sorted({oid for sid in set(added) | set(removed) | set(moved) | set(changed)
                                    for oid in cited.get(sid, [])}),
        tests_touched=sorted(touched),
        evidence_maybe_stale=sorted({oid for sid in changed for oid in cited.get(sid, [])}),
        cannot_see=["a syntax-level index: no call graph, no type resolution - an obligation not named here "
                    "may still be touched by a change its citations cannot see",
                    "a partial dependency picture proves nothing safe to omit: the full gate stays the judge"])


# --------------------------------------------------------------------------- the commands

def cmd_status(a) -> int:
    root = a.root.resolve()
    if not (root / LEDGER).is_file():
        return die(f"{LEDGER} is not there: run tools/obligations.py --write")
    d = load(root / LEDGER)
    c = d["counts"]
    print(f"obligations: {c['not_waived']} owed ({c['open']} open, {c['in_course']} in course), {c['waived']} waived; "
          f"{len(d['backlog'])} work units")
    for cat, n in c["by_category"].items():
        print(f"  {d['categories'][cat]}: {n['open'] + n['in_course']}"
              + (f" ({n['in_course']} in course)" if n["in_course"] else "")
              + (f", {n['waived']} waived" if n["waived"] else ""))
    print(f"tiers: " + "; ".join(f"{k} {v['name']} ({v['run']})" for k, v in d["tiers"].items()))
    print(f"work units: the first: " + "; ".join(f"{u['n']}. {u['title'][:70]}" for u in d["backlog"][:3]) + " ...")
    return 0


def cmd_next(a) -> int:
    d = load(a.root.resolve() / LEDGER)
    for u in d["backlog"][:a.n]:
        print(f"{u['n']}. {u['title']}")
        print(f"   closes: {', '.join(u['closes'][:10])}" + (f" and {len(u['closes']) - 10} more" if len(u['closes']) > 10 else ""))
        print(f"   tier {u['tier']}; claimed {u['claimed'] or 'by nobody'}")
    return 0


def cmd_context(a) -> int:
    root = a.root.resolve()
    if not a.obligation:
        return die("context takes an obligation id (port.py context INV.review-read-whole)")
    ledger = Ledger(root)
    if not ledger.data:
        return die(f"{LEDGER} is not there: run tools/obligations.py --write")
    symbols = sr.load(root)
    try:
        packet = context_packet(ledger, a.obligation, symbols, root, a.max_bytes, a.max_lines)
    except KeyError as e:
        return die(str(e)[1:-1])
    text = render_context(packet, ledger)
    if len(text) > a.max_bytes and not a.json:
        text = text[:a.max_bytes] + f"\n... (the packet is {len(text)} bytes; --max-bytes {a.max_bytes} cut it; raise it)"
    if a.json:
        print(json.dumps(packet, indent=1, ensure_ascii=False))
    else:
        print(text, end="")
    return 0


def cmd_symbol(a) -> int:
    root = a.root.resolve()
    symbols = sr.load(root)
    ledger = Ledger(root)
    hits = [s for s in symbols.symbols if a.query == s["id"] or a.query == s["name"]
            or s["qualified"].endswith(a.query) or a.query in s["id"]]
    hits = hits[:a.n]
    if not hits:
        return die(f"no symbol matches {a.query!r}")
    for s in hits:
        cited = ledger.citing(f"{_namespace_of(s)}#{s['id']}", symbols)
        if a.json:
            print(json.dumps(OrderedDict(s, cited_by=cited), indent=1, ensure_ascii=False))
            continue
        print(f"{s['id']}")
        print(f"  {s['kind']} of {s['path']}:{s['line']}-{s['end']}  ({'rust' if s['lang'] == 'rust' else 'python'})"
              + (f"  cfg {', '.join(s['cfg'])}" if s["cfg"] else "")
              + (f"  implements {', '.join(s['traits'])}" if s["traits"] else ""))
        print(f"  {s['signature']}")
        print(f"  fp struct {s['fp_struct']}, fp text {s['fp_text']}")
        if cited:
            print(f"  cited by: {', '.join(cited)}")
        if s["kind"] == "test":
            print(f"  runs by: {as_one_line(*command_of(s, root))}")
    return 0


def _namespace_of(s: dict) -> str:
    return "py" if s["lang"] == "python" else "rust"


def cmd_tests(a) -> int:
    root = a.root.resolve()
    symbols = sr.load(root)
    ledger = Ledger(root)
    if a.obligation:
        if a.obligation not in ledger.by_id:
            return die(f"no obligation `{a.obligation}`")
        tests = ledger.tests_of(ledger.by_id[a.obligation], symbols)
        for t in tests:
            print(f"{as_one_line(t['cwd'], t['command'])}    # {t['citation']}")
        if not tests:
            print(f"port: {a.obligation} cites no named test; its evidence: "
                  + "; ".join(ledger.by_id[a.obligation].get("evidence", [])))
        return 0
    if a.symbol:
        hits = [s for s in symbols.symbols if s["kind"] == "test" and (a.symbol == s["name"] or s["id"].endswith(a.symbol))]
        if not hits:
            return die(f"no test matches {a.symbol!r}")
        for s in hits:
            print(f"{as_one_line(*command_of(s, root))}    # {s['path']}:{s['line']}")
        return 0
    if a.module:
        hits = [s for s in symbols.symbols if s["kind"] == "test" and a.module in s["module"]]
        for s in hits[: a.n]:
            print(f"{as_one_line(*command_of(s, root))}    # {s['path']}:{s['line']}")
        print(f"port: {len(hits)} tests in modules named `{a.module}`"
              + (" (shown: the first {})".format(a.n) if len(hits) > a.n else ""))
        return 0
    return die("tests takes an obligation id, --symbol or --module")


def cmd_gaps(a) -> int:
    root = a.root.resolve()
    ledger = Ledger(root)
    owed = [e for e in ledger.obligations if e["status"] != "waived"]
    if a.module:
        owed = [e for e in owed if a.module in e["id"].lower() or a.module in e.get("story", "").lower()
                or a.module in json.dumps(e.get("evidence", []))]
    for e in owed:
        print(f"{e['id']}\t{e['status']}\t{e['title']}")
    print(f"port: {len(owed)} owed" + (f" of module `{a.module}`" if a.module else ""))
    return 0


def cmd_impact(a) -> int:
    root = a.root.resolve()
    if not a.baseline:
        return die("impact needs --baseline <file>, an index a tree was saved as (port.py index --out ...)")
    baseline = load(Path(a.baseline))
    if baseline.get("$schema") != "source-index/1":
        return die(f"{a.baseline} is not a source index (port.py index --out ...)")
    now = build_index(root)
    symbols = sr.Symbols(now)
    ledger = Ledger(root)
    said = impact(baseline, now, ledger, symbols, root)
    print(json.dumps(said, indent=1, ensure_ascii=False))
    return 0


def cmd_validate(a) -> int:
    root = a.root.resolve()
    symbols = sr.load(root)
    notes = load(root / NOTES) if (root / NOTES).is_file() else {}
    bad = []

    def check(ref, where):
        r = sr.resolve(ref, root, symbols)
        if r["status"] in ("missing", "ambiguous"):
            bad.append((where, ref if isinstance(ref, str) else json.dumps(ref, sort_keys=True), r["status"], r["detail"]))
        return r

    def walk(o, where):
        if isinstance(o, dict):
            if isinstance(o.get("file"), str) and any(k in o for k in ("find", "test")):
                check(o, where)
            elif o.get("kind") in sr.REF_KINDS:   # a structured reference, not any dict with a `kind`
                check(o, where)
            else:
                for k, v in o.items():
                    walk(v, f"{where}/{k}")
        elif isinstance(o, list):
            for i, x in enumerate(o):
                walk(x, f"{where}/{i}")
    walk(notes, NOTES)
    ledger = Ledger(root)
    if ledger.data:

        def cite(text: str, where: str) -> None:
            # every string that begins as a citation, wherever it stands in the ledger: the
            # evidence of an obligation, the proof of an invariant, a source, a row of the port map
            r = sr.resolve_citation(text, root, symbols)
            if r["status"] in ("missing", "ambiguous"):
                bad.append((where, text, r["status"], r["detail"]))

        def walk_ledger(o, where):
            if isinstance(o, dict):
                if isinstance(o.get("id"), str) and o["id"]:
                    where = f"{where}[{o['id']}]"
                for k, v in o.items():
                    walk_ledger(v, f"{where}/{k}")
            elif isinstance(o, list):
                for i, x in enumerate(o):
                    # a row with an id is said by it, not by its place in the list
                    walk_ledger(x, where if isinstance(x, dict) and isinstance(x.get("id"), str) and x["id"] else f"{where}/{i}")
            elif isinstance(o, str) and sr.is_citation(o):
                cite(o, where)

        walk_ledger(ledger.data, "ledger")
    for where, ref, status, detail in bad:
        print(f"{where}: {status}: {ref}" + (f" ({detail})" if detail else ""))
    print(f"port: {len(bad)} unresolved" + ("" if bad else "; every reference and citation of the ledger resolves"))
    return 1 if bad else 0


def cmd_index(a) -> int:
    idx = build_index(a.root)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(render_index(idx), encoding="utf-8")
        print(f"wrote {a.out}")
    if a.json or not a.out:
        print(json.dumps(idx["counts"], indent=1 if a.json else None))
    return 0


def cmd_nav(a) -> int:
    root = a.root.resolve()
    ledger = Ledger(root)
    if not ledger.data:
        return die(f"{LEDGER} is not there")
    symbols = sr.load(root)
    obligations = [a.obligation] if a.obligation else list(ledger.by_id)
    for oid in obligations:
        e = ledger.by_id.get(oid)
        if not e:
            return die(f"no obligation `{oid}`")
        rows = []
        for c in e.get("evidence", []):
            if not sr.is_citation(c):
                rows.append((c, "", ""))   # a record of a run: it says where it is
                continue
            for p in parts_of(c, root, symbols):
                loc = p.get("location") or {}
                rows.append((p["citation"], f"{loc.get('path', '')}:{loc.get('line', '')}" if loc.get("line")
                             else loc.get("path", ""), p["status"]))
        print(f"{oid}")
        for c, at, status in rows:
            print(f"  {c}  {at}" + (f"  [{status}]" if status not in ("resolved",) else ""))
    return 0


def cmd_convert_refs(a) -> int:
    root = a.root.resolve()
    notes = load(root / NOTES)
    symbols = sr.load(root)
    converted, report = sr.convert_refs(notes, root, symbols)
    kept = sum(1 for r in report if r["what"].startswith("kept"))
    said = [f"port: {len(report)} references: {len(report) - kept} in their structured form, {kept} kept as they are"]
    for r in report:
        if r["what"].startswith("kept") and "not a symbol the index holds" not in r["what"]:
            said.append(f"  {r['what']}: {json.dumps(r['was'], ensure_ascii=False)[:120]}")
    if a.write:
        (root / NOTES).write_text(json.dumps(converted, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        said.append(f"wrote {NOTES} (its references in their structured form; every other field untouched)")
    print("\n".join(said))
    return 0


def cmd_parity(a) -> int:
    root = a.root.resolve()
    symbols = sr.load(root)
    said = check_parity(load(Path(a.map)), symbols, root)
    print(json.dumps(said, indent=1, ensure_ascii=False))
    return 0


def check_parity(m: dict, symbols: sr.Symbols, root: Path) -> OrderedDict:
    """A function-parity map checked against this tree: every upstream function with
    its Rust candidates resolved as symbols (or said missing), and the fingerprints
    compared where the map carries them. Many-to-many is the rule: one upstream
    function maps to any number of Rust responsibilities, and one Rust function to any
    number of upstream ones. What the map says of verification is reported, not judged."""
    out = []
    for fn in m.get("functions", []):
        row = OrderedDict(upstream=fn.get("upstream"), status=fn.get("status", "unknown"),
                          candidates=[], missing=[])
        for cand in fn.get("rust", []):
            the_ref = cand["ref"] if isinstance(cand, dict) and "ref" in cand else cand
            r = sr.resolve(the_ref, root, symbols) if isinstance(the_ref, dict) else sr.resolve_citation(the_ref, root, symbols)
            row["candidates" if r["status"] not in ("missing", "ambiguous") else "missing"].append(
                OrderedDict(ref=the_ref, status=r["status"], at=r.get("location", {}).get("path", ""),
                            said=r.get("detail", "")))
        out.append(row)
    counts = OrderedDict(
        upstream_functions=len(out),
        with_candidates=sum(bool(r["candidates"]) for r in out),
        missing_everywhere=sum(not r["candidates"] for r in out),
        statuses={s: sum(1 for r in out if r["status"] == s) for s in sorted({r["status"] for r in out})})
    return OrderedDict(schema=m.get("$schema", ""), counts=counts, functions=out,
                       said=["checked as symbols against this tree; what the map says of tests and stories is "
                             "reported as it is, not judged here"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The agent's window on the port's data (docs/source-refs.md).")
    ap.add_argument("--root", type=Path, default=ROOT, help="another tree")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="the counts of the committed ledger")
    p = sub.add_parser("next", help="the first work units")
    p.add_argument("--n", type=int, default=5)
    p = sub.add_parser("context", help="one obligation as a compact packet")
    p.add_argument("obligation", metavar="OBLIGATION-ID")
    p.add_argument("--json", action="store_true")
    p.add_argument("--max-bytes", type=int, default=6000)
    p.add_argument("--max-lines", type=int, default=3)
    p = sub.add_parser("symbol", help="one symbol of the tree")
    p.add_argument("query")
    p.add_argument("--json", action="store_true")
    p.add_argument("--n", type=int, default=5)
    p = sub.add_parser("tests", help="the tests that judge a thing")
    p.add_argument("obligation", nargs="?")
    p.add_argument("--symbol")
    p.add_argument("--module")
    p.add_argument("--n", type=int, default=20)
    p = sub.add_parser("gaps", help="what is owed")
    p.add_argument("--module")
    p = sub.add_parser("impact", help="the tree against a saved index")
    p.add_argument("--baseline")
    p = sub.add_parser("validate", help="every reference resolved; exit 1 when one is not")
    p = sub.add_parser("index", help="the source index")
    p.add_argument("--out", type=Path)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("nav", help="where every citation is today")
    p.add_argument("--obligation")
    p = sub.add_parser("convert-refs", help="the hand-written references in their structured form")
    p.add_argument("--write", action="store_true")
    p = sub.add_parser("parity", help="a function-parity map checked against this tree")
    p.add_argument("map", metavar="FILE.json")

    a = ap.parse_args(argv)
    for name in ("status", "next", "context", "symbol", "tests", "gaps", "impact", "validate", "index", "nav",
                 "convert-refs", "parity"):
        if a.cmd == name:
            return globals()["cmd_" + name.replace("-", "_")](a)
    return die(f"unknown command {a.cmd}")


if __name__ == "__main__":
    sys.exit(main())
