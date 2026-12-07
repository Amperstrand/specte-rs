# Seeded defects: what the gates notice (IMP-008)

Run 2026-12-06 10:09:23 to 10:09:47 CET on commit `2e0ddf8` (the lane's `main` at that
minute), on host ai-legion, by the improvement session, with
`seeded_defects.py` in this directory. Raw result: `2026-12-06-seeded-defects.results.json`.

## Question

The mission lists defect classes a signer must never ship: a missing confirmation button, a
cancellation that still signs, a wrong fingerprint, a malformed request that is accepted, a
wrong fee. Would the suites of the production loop notice such a defect if an agent
introduced one?

## Method

Thirteen defects were injected one at a time into a plain copy of the tree (`git archive`, not
a worktree, so the running supervisor saw nothing). After each injection the copy went through
the two checks that judge every unit:

- `tools/validate_spec.py`: spec integrity plus all 99 stories replayed in the Python model.
  This is the first step of `tools/gate.sh`, and the Robot suites check the same expectations
  on the spec, rust_sim and legacy_sim targets.
- `cargo test -p specte-model`: all 99 stories replayed in the Rust model.

Every changed file was then restored from a second copy and verified by hash (`restored: true`
in the result file; `diff -rq` of the two copies prints nothing).

A second part sent eight host requests, most of them malformed or unusual, to both models and
recorded the answers, to see where the models agree, where they differ, and what they accept.

Cost: about one minute for the first Rust build, then 24 seconds for all thirteen defects and
the probes.

## Result: 6 of 13 defects were noticed, 7 survived every story

| id | defect class | what was changed | verdict | noticed by |
|---|---|---|---|---|
| SD-01 | missing confirmation button | `prompt.wipe`: Confirm does nothing | **alive** | nothing |
| SD-02 | cancellation performs the action | `prompt.wipe`: Cancel wipes the device, Confirm returns | **alive** | nothing |
| SD-03 | wrong state after an action | a confirmed wipe keeps `pin_set`, `key_saved`, `mnemonic_loaded` | **alive** | nothing |
| SD-04 | guard removed | 'Blinding key' offered on every network | **alive** | nothing |
| SD-05 | extra dangerous button | home menu gains 'Wipe device' | **alive** | nothing |
| SD-06 | confirmation check bypassed | PIN setup accepts a mismatching confirmation | killed | `onboarding.pin_mismatch` (hand-written) |
| SD-07 | incorrect fingerprint | USB `fingerprint` answers `00000000` | killed | `onboarding.recover` (hand-written) |
| SD-08 | cancellation produces a signature | transaction confirmation: Cancel answers the signed PSBT | killed | `host.sign_cancel` (hand-written) |
| SD-09 | cancellation produces a signature | signmessage: Cancel answers a signature | killed | `host.signmessage` (hand-written) |
| SD-11 | wrong text on a main screen | home menu title changed | killed | 66 stories: 1 hand-written, 25 recorded, 40 nightly |
| SD-12 | guard removed | 'Show recovery phrase' offered without a key | **alive** | nothing |
| SD-13 | security threshold removed | no wipe after too many wrong PINs | **alive** | nothing |
| SD-14 | button without function | 'Wipe the device' does nothing | killed | `crawl.036` (recorded), by the integrity check: state `prompt.wipe` became unreachable; no story asserted anything |

Who killed what:

- An assertion in a hand-written story killed 5 defects. In four of them exactly one story did.
- An assertion in a recorded story killed 0 defects on its own. The 82 recorded stories (33 in
  the gate suite, 49 nightly) share the title kill of SD-11 and nothing else.
- The integrity check killed 1 defect.
- The Python and the Rust model noticed exactly the same defects.

## Result: eight host requests sent to both models

| request | Python model | Rust model | legacy firmware (read from source, not replayed) |
|---|---|---|---|
| `xpub m/44h/1h/0h` | the table's tpub | same | derives the xpub |
| `xpub m/44h/1h/xyz` | the same tpub | the same tpub | `error: Invalid path: "..."` (`src/apps/xpubs/xpubs.py:273`) |
| `xpub` (no argument) | the same tpub | the same tpub | error |
| `frobnicate 1 2 3` | popup "Imported mnemonic:", then no answer | popup "Imported mnemonic:", then `error: no transition for "click" in state "menu.main"` | `Invalid command '...'` (`src/specter.py:240`) |
| addwallet, own key | confirm prompt, `success` | same | confirm prompt |
| addwallet, origin `/49h/1h/0h` (not our key) | warning prompt first | **no warning**: the confirm prompt | warning first (`src/apps/wallets/manager.py:679`) |
| addwallet, origin `/84h/1h/0h` (not our key) | warning prompt first | warning prompt first | warning first |
| sign, then Cancel | `error: User cancelled`; the popup title contains the unfilled text `{{inputs summary}}` | same | inputs, amounts and fee on screen |

## What this says

1. **The recorded stories check text along forward paths, not consequences.** They reach the
   wipe prompt (SD-14 shows a story arrives there) but no story confirms or declines it and
   looks at what the device is afterwards. A port in which Cancel wipes the device passes all
   99 stories.
2. **Security behaviour rests on single hand-written stories.** One story each covers a PIN
   mismatch, the fingerprint, and the two cancellations. Losing or weakening one of them
   removes the only check.
3. **Five defect classes of the mission's list are not caught**: missing confirmation button,
   cancellation that performs the action, removed guards, removed wipe threshold, extra button.
   Two more cannot even be expressed today: a wrong fee or amount (the transaction screen has
   no amounts in the spec, and its one variable is not filled), and a wrong derivation path
   (the xpub answer is one table entry whatever path is requested).
4. **The models agree wherever a story looks and disagree where none does.** The Rust model
   warns about a foreign wallet key only for the one path `/84h/1h/0h`
   (`rust/model/src/lib.rs:905`); the Python model warns for every path but `/44h/1h/0h`
   (`python/specter_harness/spec.py:734-738`). No story sends such a request.
5. **Malformed requests are accepted.** Both models answer an invalid or missing derivation
   path with the normal xpub, and both open the "import mnemonic" screen for an unknown
   command. The legacy firmware refuses all three.
6. **A functional-looking test passes on a constant.** `host.signmessage` accepts a signature
   that is 87 times the letter A (`spec.py:569-571`), and `host.signing` accepts the copied
   legacy PSBT (`rust/sim/src/main.rs:37,200-203`).

## Limits

- The Robot suites were not run. For spec defects the three targets check the same
  expectations, so the same kills are expected; that is an inference, not a measurement.
- The legacy answers in the table come from reading the legacy source at `8eab8c3`.
- Thirteen hand-written defects are an argument, not a mutation score.
- The defect set is tied to anchors in the files of `2e0ddf8`; a changed anchor makes the
  script report `not applicable` instead of guessing.

## Next (queued as IMP-008)

Write stories that kill SD-01 to SD-05, SD-12 and SD-13: confirm and decline the wipe and look
at the device afterwards; enter wrong PINs until the wipe; use `buttons_exact` on the guarded
menus; send the malformed requests. Re-run this script; the target is 13 of 13.

## Reproduce

```bash
S=/tmp/opencode/specte-improvement
mkdir -p $S/tree $S/pristine
git -C /root/rewrite/specte-rs archive <commit> | tar -x -C $S/tree
git -C /root/rewrite/specte-rs archive <commit> | tar -x -C $S/pristine
PYTHONDONTWRITEBYTECODE=1 python3 docs/research/experiments/seeded_defects.py \
    --tree $S/tree --pristine $S/pristine --python /root/rewrite/specte-rs/.venv/bin/python \
    --out $S/results.json
```

The script refuses to run in a git checkout. It needs the Rust toolchain, a cached crate
registry (`--offline`) and the repository's `.venv`; nothing is installed.
