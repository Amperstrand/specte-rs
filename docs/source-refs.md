# Source references: identity, location and evidence

How the project names a thing in its tree, where that thing is today, and what
was proven of it: three different questions, answered by different things
(`tools/source_index.py`, `tools/symbol_refs.py`, `tools/obligations.py --locations`,
`tools/port.py`). This page is the one place that says the whole scheme.

## The principle

- An **obligation** describes required behavior. Its id (`INV.review-read-whole`,
  `CAP.storage`, `UI.transaction.input.scroll`, `CMD.showaddr`) is permanent:
  it is never regenerated, never renumbered, never replaced because a reference
  format changed.
- A **symbol** describes an implementation responsibility: `specte-model::Model::with_parts`,
  `specte-device::Session::slide`. A symbol's identity is its crate, its owner
  and its name - **not** the file it happens to be in today. Moving a method
  between the files of a crate (an `impl Model` in `lib.rs` and one in
  `parts.rs`) is not a change of identity; renaming it is.
- A **location** (path and lines) is derived metadata, useful for navigation and
  for reports. It never determines obligation identity, and it is never written
  into the committed generated artifacts (`port/obligations.json`,
  `docs/coordination/OBLIGATIONS.md`): inserting unrelated lines or reformatting
  a file does not regenerate the ledger. Where every citation is *today* is said
  by `tools/obligations.py --locations` (build/navigation.json, not committed)
  and `tools/port.py nav`.
- **Verification evidence** says what a run proved, at which revision: the runs
  of `port/ledger.json` keep their records, and a citation of a frozen record (a
  run record, a hand-run table under `docs/research/experiments/`) keeps the line
  of that record, because the record never moves. Historical evidence is never
  rewritten to point at today's source.

## The reference forms

`port/ledger.json` is hand-written; its references may use any of these forms
(the old ones are read as they are - there is no flag day):

```json
"rust/crypto/README.md"                                              // a file
{"file": "rust/crypto/README.md", "find": "**What the review does not do yet.**"}
{"file": "rust/board/device/tests/review.rs",
 "test": "a_slide_on_the_panel_scrolls_the_review_and_confirms_nothing"}
{"kind": "rust-symbol", "crate": "specte-model", "symbol": "Model::with_parts",
 "fingerprint": "struct:<16 hex>", "path_hint": "rust/model/src/parts.rs"}
{"kind": "rust-test", "crate": "specte-device", "target": "review",
 "symbol": "a_slide_on_the_panel_scrolls_the_review_and_confirms_nothing"}
{"kind": "py-symbol", "module": "specter_harness.spec", "symbol": "Model::act"}
{"kind": "spec-entity", "entity_type": "command", "id": "showaddr"}
{"kind": "text-anchor", "file": "rust/crypto/README.md", "find": "..."}
```

The structured forms are what `tools/port.py convert-refs --write` upgrades the
old ones to, deterministically, where the tree says one confidently; what it
cannot convert (a text anchor of a document, a test of a file outside a crate)
is kept in its old form and named in the conversion report. A structured
reference keeps where the symbol last was (`path_hint`) and the fingerprint it
had (`fingerprint`) - so a *move* is seen as a move, and a *change* as a change.
Before it is written, it is asked to read back as the symbol it was made for;
where a file holds namesakes (a `helper` in two inline modules), it says the
module too.
A record of a run (`{"file": ..., "reader": ...}`) is no reference to the
source: the conversion leaves it as the generator reads it.

## The citations

A citation (what the generated ledger writes in its `evidence` lists) names a
thing by what it is:

| citation | names |
|---|---|
| `rust#specte-model::Model::with_parts` | a Rust symbol: crate, owner, name |
| `rust#specte-model::parts::helper` | the same, by its module too - written when two symbols of one crate answer the short name (`helper` in two files), or when the short form would be the id of another symbol (a function `helper` of a module `a` beside a method `helper` of an owner `a`), so that no citation is born ambiguous |
| `rust#specte-device::tests::review::a_slide_on_the_panel...` | a Rust test: crate, target, name |
| `py#specter_harness::spec::Model::act` | a Python symbol: module, what it stands in, name - a class for a method, the function too for a closure defined in one |
| `spec#command.showaddr`, `spec#state.away`, `spec#transition.boot.click.Start`, `spec#transition.x.sd.click.Back`, `spec#screen.menu`, `spec#story.s.1` | a thing of the spec, by its id as the spec writes it (a state with a dot of its own keeps it; nothing is slugged) |
| `port/map.json#states.away` | a row of the port map, by its table and id |
| `spec/legacy-map.json#src/gui/core.py:thing` | an item of the legacy map, by its id |
| `docs/research/registry.json#EXP-ONE` | an entry of the research registry, by its id |
| `docs/research/registry.json#find=a text of an entry` | a place inside an entry the note names by its text |
| `spec/screens.json#input.home.toggle switch` | an input of a screen of the spec, by the template and by the input's own text as the spec writes it |
| `rust/crypto/README.md#find=**What the review does not do yet.**` | a place of a document, by its text |
| `e/tests.rs#test:the_value_is_judged` | a named test of a file no crate holds (the fallback form) |
| `rust/crypto/README.md` | a file |
| `docs/research/experiments/.../r.md:2` | a line of a frozen record (historical, by design) |

`tools/symbol_refs.py` resolves every one of these (and the old `path:line`
citations the committed artifacts were written in, until they are regenerated),
and says one of: `resolved`, `resolved-relocated`, `formatting-only`,
`content-changed`, `moved-candidate`, `ambiguous`, `missing`. An ambiguous
reference is never silently chosen - identity decides, never how many
definitions stand behind one: an inherent method and the method of a trait
impl, or two definitions under complementary cfg, are one identity, read where
the first stands and said as defined twice. A missing one refuses the build - and the
generator asks itself so before it writes: a build ends with every citation it
wrote read back by the same resolver, and a ledger that would cite an identity
the navigation cannot find is refused as a defect of the tool
(`tools/test_obligations.py` holds this). `tools/port.py validate` reads the
whole committed ledger the same way, wherever a citation stands.

A string of evidence can carry several citations: proofs are joined with `; `
(`rust#specte-model::Model::new; rust#specte-model::widgets_of`) and a citation
can carry a note in parentheses after it
(`rust#specte-board::Facts::status (`!status`: ...)`). Each is resolved on its
own - one row each in the context packet and the navigation - and the string is
as good as its worst part. A namespaced identity ends where its note begins;
an anchor is text, and ends only where the next citation begins.

A test is a function `#[test]` stands above, wherever it is: at the root of a
crate, under its `cfg(test)`, or in a file of its own under `tests/`. A helper
beside those tests is a function. `tools/port.py` names the command each runs
by, exactly, and the directory it runs in: an integration test by its target and
its name (`cd rust && cargo test -p specte-model --test stories <name>`), a unit
test by its path in the crate
(`cd rust && cargo test -p specte-model tests::confirmation::<name> -- --exact)`
- a bare name finds no test of a `mod tests`), a Python unittest by its file
(`.venv/bin/python <file>`, from the root). The directory and the subcommand
are read from the tree, never assumed: `rust/` is one workspace, and
`rust/board` is one of its own, built for the board by default, whose tests run
on the host through its alias `host-test`
(`cd rust/board && cargo host-test -p specte-device session::tests::<name> -- --exact`).

## The fingerprints

Three per symbol: of the signature, of the structure and of the raw text. The
structural one blanks comments, drops whitespace and keeps every token - string
and char literals verbatim; for Rust the attributes above the item stand in it
(`#[ignore]`, `#[cfg(..)]`, `#[should_panic]` change what an item does without
a sign in the item itself), and so do the attributes and the header of the
block it stands in (an impl under cfg; `impl S<u32>` is not `impl S<u64>`) and
the attributes of a module's declaration (`#[cfg(feature = "one")] mod foo;`
stands over every item of `foo.rs`), and an item ends at its `;` only outside
brackets,
so the `;` of a type (`[u8; 32]`) cuts no function off its body, and the
initializer of a const or a static is the item whole; for Python it
is the whole definition: the
arguments and their defaults, the decorators, the bases of a class, and the
body with its docstring off - so a reformat of the same code gives what it was
while a change of content does not. Fingerprints are change indicators, not
proof of equivalence: a moved body whose structure still matches is a
relocation candidate, and one that does not match is never silently accepted.

## The commands an agent uses

```
.venv/bin/python tools/port.py status                  # the counts of the committed ledger
.venv/bin/python tools/port.py next                    # the first work units
.venv/bin/python tools/port.py context INV.review-read-whole
                                                      # ONE obligation as a compact packet:
                                                      # statement, acceptance, sources and where
                                                      # they are today, the tests and the exact
                                                      # commands, what remains (also --json)
.venv/bin/python tools/port.py symbol Model::with_parts
.venv/bin/python tools/port.py tests --symbol a_slide_on_the_panel...
.venv/bin/python tools/port.py gaps --module review
.venv/bin/python tools/port.py index --out build/index-baseline.json
.venv/bin/python tools/port.py impact --baseline build/index-baseline.json
                                                      # added, removed, moved, changed symbols -
                                                      # and the obligations and tests they touch
.venv/bin/python tools/port.py validate                # every reference and every citation of the ledger
                                                      # resolved (exit 1 if one is not)
.venv/bin/python tools/port.py nav --obligation INV.review-read-whole
.venv/bin/python tools/port.py convert-refs --write    # the hand-written refs, structured
.venv/bin/python tools/port.py parity function-parity-map.json
.venv/bin/python tools/obligations.py --locations      # build/navigation.json: where every citation is today
```

Everything above reads the tree and the committed files as they are; nothing
needs the legacy tree, cargo or a board. A selected subset of tests is for
iteration - the full gate (`tools/gate.sh`) stays the judge. `tools/port.py
impact` says what a syntax-level index cannot see: it is no proof that an
unaffected test is safe to omit.

`tools/test_source_refs.py` holds this layer against a small tree made for the
test - and, at its end, the ledger committed with this repository: every
citation in it resolves against the tree as it stands, and every test it names
is a test. `tools/test_reference_stability.py` holds what the generated ledger
does under a change of the source: a move or a reformat leaves it what it was.

## The limits, said plainly

- The index is syntax-level: no call graph, no type resolution. An item a macro
  defines is not seen; two symbols of one name are an ambiguity, not a guess.
- The generator's own anchors (`let plain_row = `, the rule of the table in
  `rust/model/src/crypto.rs`) are text anchors into fixed files, asked of the
  tree at every build: if the text moves, the build refuses and tells where it
  looked - the same discipline as before, kept.
- `port.py impact` names the obligations whose *citations* name the symbols that
  changed, moved or were removed since the baseline (a removed one is read
  against the baseline: today's index no longer says who cited it); every
  definition of an identity is compared, a move hides no change of content,
  and a symbol carried into another module - another id, the citation it had -
  is matched by that citation (`relocated`); a change no citation can see is
  not named by it.
