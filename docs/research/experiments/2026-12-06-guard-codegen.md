# Compiling the flow tables into native Rust: a guard generator and a three-way check

Experiment 5 of the generative-migration program, after `2026-12-06-reachability-headroom.md`
(E3). Run 2026-12-06 22:38 to 22:50 UTC on ai-legion, worktree branch
`research/generative-migration` at `76d2683`. Uncommitted; new files only:
`tools/specgen/codegen.py`, `rust/model/tests/guards_codegen.rs`, this document, and the
generated files under `build/specgen/`.

## Question

The Rust model reads the flow tables as JSON at run time and interprets every guard as a tree.
Can the tables be compiled into Rust instead, and can the compiled form be proved equal to the
two interpreters instead of trusted?

## Method

1. **Corpus.** Every lookup the Python interpreter makes while the 323 stories replay is
   recorded: the variables at that moment, the flags of the action, and which guards the Python
   evaluator (`eval_expr`, over the source guards) holds true. Unique valuations only:
   `build/specgen/guard_corpus.jsonl`.
2. **Random valuations.** 3000 valuations drawn from the literals of the guards and eleven
   generic values (null, empty string, text, numbers, booleans) for each of the 31 guard
   variables, with the Python truth of every guarded row: `build/specgen/guard_fuzz.jsonl`.
3. **Generator.** `tools/specgen/codegen.py` turns the compiled guards of
   `rust/model/spec.json` into one Rust function each, over `BTreeMap<String, Var>` and the
   flags. The value rules of the interpreter are private (`Val::cmp`, `Val::truthy`,
   `value_of`), so the generated file carries a copy of them in eight small functions. It also
   writes a static index from (state, action) to the candidate rows in table order.
4. **Check.** `rust/model/tests/guards_codegen.rs` compares, for every valuation and every
   guarded row, three evaluations: Python (from the corpus), the Rust interpreter
   (`specte_model::eval`) and the compiled function. It checks the index against a linear scan,
   and times both Rust forms. The compiled form must equal the interpreter; the Python truth is
   reported.

Reproduce:

```
cp build/specgen/rust-tests/*.rs rust/model/tests/   # the two Rust tests are kept out of the tree at close-out
.venv/bin/python tools/specgen/codegen.py                                   # 1.6 s
(cd rust/model && cargo test --offline --test guards_codegen -- --nocapture)
(cd rust/model && cargo test --offline --release --test guards_codegen -- --nocapture)
```

## Result

### Size

| | |
|---|---|
| lookups in the 323 stories | 3 021 |
| distinct valuations | 470 |
| guarded rows | 55 of 259 (46 distinct guards; the rest have no guard) |
| guard variables | 31 |
| generated code | 545 lines, 47 functions (46 guards and the constant true) |
| generated index | 120 (state, action) pairs, largest group 10 rows |

### Equality

| corpus | evaluations | compiled against interpreter | Python against interpreter |
|---|---|---|---|
| story valuations | 25 850 | 0 differ | 0 differ |
| random valuations | 165 000 | 0 differ | 1 728 differ (1.0 %), in 8 rows |

The compiled form is the interpreter, on every valuation.

Python and Rust disagree only on values of the wrong kind, never on a valuation the stories
produce:

| rows | what differs |
|---|---|
| `core:1`, `core:5`, `core:6`, `core:10`, `keys:40`, `wallets:4` | a boolean where a number is expected: Python counts `True` as 1 and `False` as 0 (`attempts_left <= 1` with `attempts_left` false is true); Rust treats a boolean and a number as different kinds, so the comparison is false |
| `core:1` | two strings in an ordering comparison: Python compares them as text (`'' < 'x'` is true); Rust compares strings for equality only |
| `core:5`, `core:6`, `wallets:23`, `wallets:24` | a number on one side of an equality and a boolean on the other (`pin == pin_tmp`, `rename_text != wallet.name`): in Python `0` and `false` are equal |

Typed text where a number is expected (`"16"` for a byte count) is false in both: the limit
IMP-020 found and worked around in the tables.

### Time per guard evaluation

| build | interpreted (JSON tree) | compiled | ratio |
|---|---|---|---|
| debug | 1 580 ns | 1 041 ns | 1.5 x |
| release | 440 ns | 228 ns | 1.9 x |

Compiling the tree roughly halves the cost. The rest is the value representation: a lookup by
variable name in a map, and a string copy for every literal. A larger gain would need the
variables compiled to typed slots, which the generator makes possible and this experiment did
not do. At 6 s for 209 stories the model is not slow enough to need it.

### What the check found

Nothing wrong in the guards, and that is the result: for 1.6 s of generation and 0.2 s of test
the two interpreters and the compiled form are shown to agree on everything the stories do.
The 8 rows above are the places where a type error in a setup would go unnoticed in Python
and change the answer in Rust; a setup check that gives each variable its kind would close that.

## Limits

- Only the guards and the lookup index are compiled. The `set` lists, the label matching and
  the templates stay interpreted.
- The index was checked for equality with a linear scan, not timed: the interpreter's lookup is
  a private method.
- The timings are from the host CPU (ai-legion), not from the target.
- The random valuations mix kinds on purpose; the 1.0 % is a property of the valuations, not
  an error rate of the model.

## Proposed changes (not made)

1. Let `tools/compile_spec.py` emit the guard file next to `rust/model/spec.json`, and the Rust
   model use it for the lookup; the three-way check becomes a gate test (0.2 s).
2. Give every variable of `default_variables` a kind, and make `tools/validate_spec.py` refuse a
   story setup or a `set` value of another kind (the 8 rows above).
3. Compile variables to typed slots only if a profile of the firmware's navigation shows the
   lookup in it.
