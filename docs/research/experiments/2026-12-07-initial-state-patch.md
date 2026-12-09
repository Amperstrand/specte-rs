# One initial state for both interpreters: the patch, measured

> Note of the second landing run (2026-12-07, 10:00 UTC): every "0 differing" below was measured with the
> Rust differential test as it was, which compared a message by containment where the harness compares the
> exact text. Under the harness's rule 40 steps of 30 stories still differed, all of one kind (an empty value
> kept its placeholder in the Rust model); `4e8f9f2` closes it. See `2026-12-07-landing-on-main.md`.
Follow-up to the final report (`2026-12-06-generative-migration-report.md`, finding 5 and
recommendation 1, backlog entry GEN-001). Run 2026-12-07 06:50 to 06:55 UTC on ai-legion, in a
scratch copy of the tracked files at `76d2683` under `/tmp/opencode/gen001/tree` (fresh Rust
target directory, the worktree's `.venv`). Nothing in the worktree, the harness or a judging
file was changed; the patch is a file for the owner:
`2026-12-06-generative-migration/gen-001.patch`.

## Question

The compiled spec gives the Rust model 18 initial values; the Python model starts from 45. Does
giving Rust the same 45 remove the differences between the two models that the generated
stories showed, without changing the committed stories?

## The patch

`tools/compile_spec.py` carries the 18 values as a dict literal written by hand. The patch
replaces it with the harness's own table:

```python
from specter_harness.spec import DEFAULT_VARS, load_spec  # noqa: E402
...
        "default_variables": copy.deepcopy(DEFAULT_VARS),
```

Three lines added, six removed. From then on the compiled file cannot drift from the model it
is compiled from: `tools/compile_spec.py --check`, a gate step, fails on any difference. The
27 values added: `about_depth`, `account_input`, `bip85.item`, `branch`, `bytes`, `card_data`,
`card_inserted`, `file`, `first word`, `index`, `key_saved`, `keystore.color`, `keystore.name`,
`mnemonic_loaded`, `n`, `new wallet name`, `passphrase`, `pin`, `pin_flow`, `pin_tmp`,
`recover_text`, `recover_valid`, `rename_text`, `usb_changed`, `usb_pre_enabled`, `wallet.name`,
`words`. Their kinds in the compiled file: 17 strings, 16 booleans, 8 integers, 3 null, 1 list.

## Result

### Generated stories in the Rust model (`cargo test --test generated_divergences`)

| | initial values | steps replayed | refused actions | differing expectations | stories |
|---|---|---|---|---|---|
| before | 18 | 2 219 | 10 | 72 | 26 |
| with the patch | 45 | 2 241 | 7 | **18** | **13** |

What is left is exactly the three other classes of the report, untouched by initial values:

| class | stories | where it has to be fixed |
|---|---|---|
| R2: a mnemonic sent over USB from the main menu is refused by Rust | 7 (`gen.002`, `041`, `085`, `124`, `179`, `180`, `181`) | `rust/model/src/lib.rs` |
| R3: the error alert is titled `Error!` where Python uses the row's text | 1 (`gen.171`) | `rust/model/src/lib.rs` |
| R4: addwallet of a foreign wallet: Python shows the last popup, Rust the first | 5 (`gen.029`, `068`, `113`, `151`, `204`) | `python/specter_harness/spec.py` |

The class the patch addresses (R1: a leave dialog on an untouched recovery screen, a wallet
named by nobody, `{{first word}}.txt` in the saved-mnemonic alert) is gone: 13 stories, 54
expectations.

### Nothing else moves

| check | before | with the patch |
|---|---|---|
| the 114 committed stories in the Rust model (`--test stories`, committed tier only) | 1 passed | 1 passed |
| unit tests of the Rust model | 11 passed | 11 passed |
| three-way guard check (`--test guards_codegen`) | 4 passed | 4 passed |
| `validate_spec`, 323 stories (Python model, not touched by the patch) | 0 failed | 0 failed |
| `compile_spec --check` | up to date | up to date |

## Limits

- Measured on `76d2683`. `tools/compile_spec.py`, `python/specter_harness/spec.py` and the flow
  tables are identical on `main` at `ede8a6a`; the Rust model there differs by the renderer-only
  lines the report already notes, so the result should carry over, and it was not re-run there.
- The `rust_sim` Robot target (the Rust model behind the Slint renderer) was not built or run
  with the patch. It runs the same model on the same file, so the committed stories should pass
  there as they pass in `--test stories`.
- The patch makes the harness's table the one source. That the table lives in the interpreter
  rather than in the spec is a second question (a `spec/variables.json` the harness would read);
  not touched here.
- Not done: a kind for every variable (the 8 rows where a boolean read as a number changes the
  answer, see `2026-12-06-guard-codegen.md`). The stories never produce such a value; a setup
  check would close it.

## Applying it

The owner's word is needed: `tools/compile_spec.py` writes the file the Rust model runs.

```
git apply docs/research/experiments/2026-12-06-generative-migration/gen-001.patch
.venv/bin/python tools/compile_spec.py && .venv/bin/python tools/compile_spec.py --check
(cd rust && cargo test -q)
```

The generated tier is not in the tree; with it put back (`cp build/specgen/generated.json
spec/stories/generated.json`, recompile), `--test generated_divergences` reports 18 lines in 13
stories instead of 72 in 26. Artifacts of this run: `build/specgen/gen001/{base-rust.txt,
patched-rust.txt}`.
