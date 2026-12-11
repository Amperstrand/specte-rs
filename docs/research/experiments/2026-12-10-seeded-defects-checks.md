# Seeded defects: the check meant to notice each plant on `main` (IMP-008, sixth rule of #94)

Run 2026-12-10 by the lane `specte-rs-mutation` (work unit 12 of the completion window), with
`seeded_defects.py` of this directory, on a plain copy of `origin/main` at `a4b6f86` (`git archive`, not a
checkout). Raw result: `2026-12-10-seeded-defects-checks.results.json`.

## Question

Issue #94 asks two things of `seeded_defects.py`: to re-anchor the nine plants that edit code `main` does not
have, and (the sixth rule of the record of 2026-12-06) that each plant names the check meant to notice it. This
record answers the second: for every plant, what notices it on `main` today.

## Method

The functions of the script, run from a driver outside the repository on two copies (`tree`, `pristine`): the
baseline (both checks green on the pristine copy), then every plant applied in turn, `tools/compile_spec.py`,
`tools/validate_spec.py` (spec integrity and every story replayed in the Python model), and `cargo test -p
specte-model --offline --no-fail-fast` (the stories replayed in the Rust model, and the tests of the crate), and
the copy restored from the pristine one. The run took 46.5 s; the copy was restored (`restored: True`).

## Result

23 plants: 13 killed, 0 alive, 0 noticed by the nightly tier only,
1 equivalent, 9 not applicable.

| plant | defect | on `main` at a4b6f86 | the check meant to notice it |
|---|---|---|---|
| SD-01 | missing confirmation button | killed | story `wipe.confirm` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-02 | cancellation that incorrectly performs the action | killed | story `edge.020`, `wipe.cancel`, `wipe.cancel_no_key` and 1 more in `tools/validate_spec.py` (hand-written, nightly); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-03 | incorrect state after an action (wipe keeps secrets) | killed | story `wipe.confirm` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-04 | guard removed (menu item shown when it must not be) | killed | story `home.menus_exact`, `wipe.cancel` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-05 | extra dangerous button | killed | story `home.menus_exact`, `wipe.cancel` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-06 | confirmation check bypassed (PIN mismatch accepted) | killed | story `onboarding.pin_mismatch` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-07 | incorrect wallet fingerprint | not applicable | nothing to notice: the plant edits code `main` does not have (rust fingerprint anchor found 0 times) |
| SD-08 | cancellation that incorrectly produces a signature (PSBT) | killed | story `host.sign_cancel` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-09 | cancellation that incorrectly produces a signature (message) | killed | story `host.signmessage` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-11 | wrong text on a main screen | killed | story `crawl.001`, `crawl.002`, `crawl.003` and 79 more in `tools/validate_spec.py` (hand-written, nightly, recorded); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-12 | guard removed (recovery phrase offered without a key) | equivalent | nothing to notice: the guard 'has_show_mnemonic' is never false: nothing gives it a value and both models start it at True, so the item is offered without the guard exactly as with it |
| SD-13 | security threshold removed (no wipe after wrong PINs) | killed | story `pin.wrong_until_wipe` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-14 | button without function | killed | story `crawl.036`, `edge.020`, `wipe.cancel` and 2 more in `tools/validate_spec.py` (hand-written, nightly, recorded); the Rust replay of the stories fails too (`cargo test -p specte-model`); and the integrity check of the spec (1 error(s)) |
| SD-15 | malformed request accepted (xpub path) | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: 'self.host_result = xpub_path_error(request)') |
| SD-16 | malformed request accepted (unknown data treated as a mnemonic) | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: '    return None if carrier else "error: Can\'t find') |
| SD-17 | missing warning (no key of the wallet belongs to the device) | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: '        meta = self.spec["story_meta"].get("test_m') |
| SD-18 | warning shown when it must not be | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: '        meta = self.spec["story_meta"].get("test_m') |
| SD-19 | navigation frame left behind by a host request | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: '        # no popup was opened: the frame pushed ab') |
| SD-20 | cancelled request answers nothing | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: '        if was_in_host and target == "$pop" and se') |
| SD-21 | wrong text on a confirmation prompt (wipe) | killed | story `wipe.cancel`, `wipe.cancel_no_key`, `wipe.confirm` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-22 | wrong number on an alert (PIN attempts left) | killed | story `onboarding.recover_wrong_pin`, `pin.wrong_until_wipe` in `tools/validate_spec.py` (hand-written); the Rust replay of the stories fails too (`cargo test -p specte-model`) |
| SD-23 | request claimed by the wrong app (bare wpkh descriptor) | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: 'any(m in request[:40] for m in ("&", "tr(", "wsh("') |
| SD-24 | wrong text on a confirmation prompt (wallet name) | not applicable | nothing to notice: the plant edits code `main` does not have (anchor not found once in spec.py: '    return "&".join(parts[:-1]) if len(parts) > 1 ') |

- 13 of the 14 plants that apply are noticed by a hand-written story (one not recorded from the
  legacy) in `tools/validate_spec.py`: the regular gate stops on each of them. The other, SD-12, is equivalent.
- 13 of 13 also fail the replay of the stories in the Rust model; no plant that applies needs a test outside
  the stories to be noticed (0 have one failing).
- The five the regular gate let through on 2026-12-06 (SD-04, SD-05, SD-12, SD-13, SD-21) do not pass now: four are noticed by a story,
  and SD-12 is equivalent (`has_show_mnemonic` is never false).
- The 9 plants that do not apply edit code `main` no longer has, so they plant nothing and name no check:
  SD-07 in the Rust model, the other eight at anchors of `python/specter_harness/spec.py`. Re-anchoring them is the other ask of #94.

## Not done

- The re-anchoring of the nine plants (ask 4 of #94).
- SD-12 stays what it is: a plant that is no defect on `main`.
