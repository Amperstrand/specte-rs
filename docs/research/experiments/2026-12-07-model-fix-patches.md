# The three model fixes behind the last 13 stories: patches, measured

> Note of the second landing run (2026-12-07, 10:00 UTC): every "0 differing" below was measured with the
> Rust differential test as it was, which compared a message by containment where the harness compares the
> exact text. Under the harness's rule 40 steps of 30 stories still differed, all of one kind (an empty value
> kept its placeholder in the Rust model); `4e8f9f2` closes it. See `2026-12-07-landing-on-main.md`.
Follow-up to `2026-12-07-initial-state-patch.md` (GEN-001) and to finding 5 and recommendation 9
of the final report (backlog entry GEN-009). Run 2026-12-07 06:57 to 07:25 UTC on ai-legion, in
a scratch copy of the tracked files at `76d2683` with the GEN-001 patch applied. Nothing in the
worktree, the harness or a judging file was changed. Two more patch files for the owner, next to
the first:

- `2026-12-06-generative-migration/gen-009-rust.patch`: `rust/model/src/lib.rs`, 21 lines added,
  12 removed.
- `2026-12-06-generative-migration/gen-009-python.patch`: `python/specter_harness/spec.py`,
  one line changed.

All three apply together to `76d2683`, and each applies to `main` at `ede8a6a`.

## Question

With one initial state for both models, 13 generated stories still differ between them. Can the
three causes be removed with small patches, and does anything else move?

## The causes, in the code

| class | Python model | Rust model | firmware |
|---|---|---|---|
| R2: a mnemonic sent over USB from the main menu (7 stories) | one click on the imported-mnemonic popup, then return | keeps tapping Confirm while `in_host_request` is set; the row of that popup leads to the main menu without `$pop`, so the second tap is refused there | agrees with Python (`gen.002` passes on the simulator) |
| R3: a row with the target `error` (1 story) | the alert is titled with the row's `error` text before the first `: ` (`Keystore error`) | every such alert is titled `Error!`; the compiled file carries the row's text, the Rust `Transition` does not read it | not measured (`gen.171` needs an initialised device); the legacy source titles the alert with the exception's name |
| R4: addwallet of a wallet whose key is not ours (5 stories) | shows the warning popup, taps Confirm, shows the wallet prompt, and returns the prompt | returns the first popup | the warning popup comes first |

## The patches

- **R2**: the loop of a host request stops when the tables have left the screens the command
  table names for that command (a new `command_screens`, shared with the lookup of the first
  screen). A request with two popups (addwallet of a foreign wallet: warning, then wallet
  prompt) still goes through both.
- **R3**: `Transition` reads `error`; `enter` takes the text and titles the alert with it, as
  the Python model does. `enter` is private; its five callers pass the row's text or `None`.
  No other crate builds a `Transition` by hand (`rust/sim` uses the model's methods).
- **R4**: the Python model no longer overwrites the snapshot of the first popup with that of the
  second: `snap = self._emit()` becomes `self._emit()`.

## Result

### Generated stories in the Rust model (`cargo test --test generated_divergences`)

| patches applied | steps replayed | refused actions | differing expectations | stories |
|---|---|---|---|---|
| none (18 initial values) | 2 219 | 10 | 72 | 26 |
| GEN-001 | 2 241 | 7 | 18 | 13 |
| GEN-001 + Rust patch | 2 257 | 0 | 10 | 5 |
| GEN-001 + both, generated tier regenerated | 2 257 | 0 | **0** | **0** |

The Rust patch alone removes R2 and R3 and every refused action. The Python patch changes what
the Python model shows for the five R4 stories, so their recorded expectations were stale:
with the patch, `validate_spec` fails exactly those 5 of 323 and nothing else. The explorer was
run again with the patched harness (131 s, fresh cache): 209 stories, 2 257 steps, the same ids,
and only those 5 stories differ from the old tier, each at the addwallet step (now `prompt`,
`Warning!`). With the regenerated tier `validate_spec` is 0 / 323 and the Rust model agrees on
every step of every story.

### Nothing else moves

| check, all three patches | result |
|---|---|
| the 114 committed stories in the Rust model (`--test stories`) | 1 passed |
| unit tests of the Rust model | 11 passed |
| three-way guard check (`--test guards_codegen`) | 4 passed |
| `validate_spec`, 323 stories | 0 failed |
| firmware simulator, 37 stories that can run there | 20 passed, 17 failed, the same 17 stories as before |

`gen.029` is the one story whose failure on the firmware changed. Before: "popup mismatch:
expected 'wallet_confirm', device shows 'prompt' ... 'Warning!'". Now the popup check passes
(the device shows the warning popup with the title the corrected model expects) and the step
fails later: the legacy executor taps one popup per host request, the firmware then waits on
the wallet prompt, and no answer comes (`_queue.Empty` after 60 s, read from the log). That is
a limit of the executor, not a difference between the models; it is backlog entry GEN-013.

## Limits

- Measured on `76d2683` in a scratch copy. The patches apply to `main`; the Rust model there
  differs by the renderer-only lines the report notes, and the run was not repeated there.
- The `rust_sim` Robot target (the same Rust model behind the Slint renderer) was not built or
  run. It gets the two Rust changes too: the imported-mnemonic popup no longer ends in a
  refused tap, and error alerts carry the row's title.
- The Python patch is a change to the harness, which judges the work: the owner's word is
  needed, in an infrastructure worktree.
- Left as it is, in both models: after the imported-mnemonic popup a stale entry stays on the
  navigation stack and `in_host_request` stays set until the next `$pop`. The two models agree
  on it, so no story shows it.

## Applying them

In the owner's order; GEN-001 first, then the two others in either order.

```
git apply docs/research/experiments/2026-12-06-generative-migration/gen-001.patch
git apply docs/research/experiments/2026-12-06-generative-migration/gen-009-rust.patch
git apply docs/research/experiments/2026-12-06-generative-migration/gen-009-python.patch
.venv/bin/python tools/validate_spec.py && .venv/bin/python tools/compile_spec.py && (cd rust && cargo test -q)
```

With the Python patch the generated tier must be regenerated (its five addwallet stories carry
the old expectation), or the corrected tier copied from `build/specgen/gen009/generated.json`.

Artifacts of this run: `build/specgen/gen009/` (patched tier, explorer and validation output,
firmware log and `output.xml`, the `validate_spec` run on the old tier).

## After this document

Landed on `main` as `6bea5bb`, on top of `219f7b5`, with a second commit `4e8f9f2` for a fix that
came out of the landing: see `2026-12-07-landing-on-main.md`. An earlier local merge as `6661081`
was re-based and never pushed. The patch files of this directory are kept as the record of what
was measured on `76d2683`; the commits carry the same changes.

