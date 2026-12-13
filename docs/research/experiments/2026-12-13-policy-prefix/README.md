# The line of a policy keeps the prefix the legacy shows (#328)

Date: 2026-12-13. Lane `policy-prefix`, branch `model/policy-line`, from `origin/main`
`ea17a912f4ccaf6f3fe94bdb44579b0ac1cb25a7`. By hand, from the session; this lane did not run
`tools/gate.sh`.

## What the issue showed

Two shapes in the ladder of `checks-317` (`verify-judging/snapshot-parity.txt`), quoted from #328:

```
gen.008 snapshot 47 [labels]: Python ["Policy: Native Segwit, single key"] / Rust ["Native Segwit, single key"]
gen.011 snapshot 21 [labels]: Python ["Policy: Native Segwit, single key"] / Rust []
```

Nine lines of the first shape. Twenty-one of the second, fifteen of them during a host request.

## Which side the legacy agrees with

`src/apps/wallets/` of the legacy at `fa39eb7` (read-only):

- `screens.py:27`: the address screen adds the policy alone (`add_label(wallet.policy, ...)`).
- `screens.py:129-130`: `_build_screen` adds `"Policy: " + policy` for the screen that asks to add
  a wallet (`ConfirmWalletScreen`, `:173-176`) and the one with its details (`WalletInfoScreen`,
  `:190-193`).
- `manager.py:681` passes `w.full_policy` to the first; `wallet.py:62` passes `self.full_policy`
  to the second.

So the prefix is the legacy's, and the first shape was the port's fault. The spec says the same
(`spec/screens.json`: `{{policy}}` on `wallet_address` at `:1554`; `Policy: {{policy}}` on
`wallet_confirm` at `:1825` and on `wallet_info` at `:1921`), and the spec model reads its rows
(`python/specter_harness/spec.py:489-506`; `tools/specgen/test_wallet_policy_line.py`, 4 tests).

Seen and left alone (a question of the spec, D1, not of this unit): on the legacy the two screens
with the prefix show `w.full_policy`, which for a wallet of one key is the script type, a line
break, then `single key` (`Wallet.full_policy`, `wallet.py:349-362`; `brief_policy` in embit's
`descriptor.py:154-160`): `Policy: Native Segwit` + a line break + `single key`. The row of the
spec gives `Policy: Native Segwit, single key`, the brief policy of the address screen behind the
prefix. No story and no record under `docs/research/experiments/` holds a `Policy: ` line of the
legacy simulator, so the separator is not checked against the firmware there. This unit makes the
port say what the row of the spec says, which is what #328 asks.

## Why the port lost the prefix

`labels_of` and `widgets_of` of the Rust model showed, for a label row of another role, the
variable the row is named by. The text of the row was never read: the compiled spec
(`rust/model/spec.json`, by `tools/compile_spec.py`) carries no `text` for any of its 62 label
rows, so `Policy: {{policy}}` stayed in `spec/screens.json` and out of the port. The title, the
note and the message were templated already.

## What changes

`rust/model/src/lib.rs`: `Model::label_text`, one function for the text of a label row of another
role, used by `labels_of` (what the snapshot lists) and by `widgets_of` (what the panel draws),
so the two cannot differ again. The row shows its own text with the variables filled in where
it has one; as the compiled spec carries none, the text of the two rows the legacy writes itself
is kept in the model as the spec has it (`wallet_confirm` and `wallet_info`, role `policy`:
`Policy: {{policy}}`); every other row shows its variable as before. A row whose variable is
empty or is not a text shows nothing, as before. Nothing changes under `spec/`, in
`tools/compile_spec.py` (a file that judges, so the text was not moved into the compiled spec
here), in the wallet or in the crypto.

## The tests, before and after

Written before the change, on `origin/main` `ea17a91`:

- `rust/model/src/lib.rs`: `wallet_policy_label_keeps_prefix_on_confirm_and_info_and_not_on_address`
  (walks `wallets.list` → `wallet.address` → `wallet.menu` → `wallet.info`, back, then a host
  request `addwallet` over the address screen → `wallet.confirm`: the labels of the snapshot and
  the texts of the view model on each) and
  `label_row_with_explicit_text_templates_variables_in_both_snapshot_and_widgets` (a row that
  carries a text shows it; a row whose variable is unset shows nothing).
- `rust/board/render/tests/screens.rs`: `wallet_policy_labels_draw_the_same_text_as_snapshot_labels`
  (the panel of `wallet.info`, `wallet.confirm` and `wallet.address`: the text at `y = 75`, `y =
  75` and `y = 55`, and that it is drawn, in the colour of its label).

| | before (`ea17a91`) | after (`ea51bcc`) |
|---|---|---|
| model, the two tests | `2 failed`: `left: ["Native Segwit, single key"]` / `right: ["Policy: Native Segwit, single key"]` (at `wallet.info`, and with the text `Custom: {{policy}}` on the row) | `2 passed` |
| panel, the test | `FAILED. 0 passed; 1 failed`: the same left and right | `ok` |

The logs: `tests-before-model.log`, `tests-after-model.log`, `tests-before-render.log`,
`tests-after-render.log`.

On the head, by hand:

| Check | Result |
|---|---|
| `cargo test -q --no-fail-fast` in `rust/` | exit 0: 42 targets `ok`, none failed (`specte-model` 97 tests in its lib, 95 on main) |
| `cargo test -q --locked --no-fail-fast --target x86_64-unknown-linux-gnu -p specte-card -p specte-device -p specte-render` in `rust/board/` | exit 0: 18 targets `ok`, 246 tests, none failed |
| `cargo check -q --locked -p specte-board --target thumbv7em-none-eabihf`, without and with `--features wallet` | exit 0, both |
| `tools/compile_spec.py --check`, `gen_robot.py --check`, `port_map.py --check`, `legacy_map.py --check`, `host_session_matrix.py --check` | exit 0 |
| `tools/obligations.py --check` | exit 1 before the ledger was written again, exit 0 after: the ledger gives the line of each proof in `rust/model/src/lib.rs`, and the change moved them; no obligation closed, none added |
| `tools/validate_spec.py` | 114 states, 335 transitions, 169 stories; integrity errors 0, stories failed 0/169 |
| `tools/specgen/test_wallet_policy_line.py` (the spec model) | 4 tests ok |

## The frame of `wallet.info` on the host

`wallet-info-before.png` and `wallet-info-after.png`, by the test of the panel above
(`SPECTE_RENDER_OUT`), 480 x 800. The model was given the variables `wallet.name = Default` and
`policy = Native Segwit, single key` on the network regtest. What is seen: the title `Default`
under the bar of the network; under it the line of the policy, `Native Segwit, single key`
before, `Policy: Native Segwit, single key` after; `Back` at the bottom. The page under the line
(the keys of the wallet on the legacy) is empty in both frames: the model was given no lines for
it, and this unit did not look at that page.

## What it costs on the device

`firmware-sizes.txt`, the manifests beside it: with the wallet 1,469,484 → 1,469,804 bytes, without
the wallet 631,640 → 631,960 bytes: 320 more in each, the function and the text of the two rows.

## The ladder

Before, from #328: the two lines above; nine of the first shape, twenty-one of the second.

After: see the section at the end of this file once the run of the lane is done.

## What is left: the second shape

`Rust []` where the Python model says `Policy: Native Segwit, single key`: the wallet has no
policy in the variables of the model. That is the screen of a wallet the host wants to add (a
request `addwallet`, a scan, or the name typed on the device), or the screen of a wallet other
than the one the recorded answers know. The spec model has no wallet and draws there the policy
the spec records for the wallet of the test mnemonic. The legacy asks the wallet:
`ConfirmWalletScreen(w.name, w.full_policy, ...)` (`manager.py:681`).

The port cannot do the same without the wallet: `Crypto::check_wallet` answers whether a key is
the device's and says nothing of the policy, though the real wallet holds it at that moment
(`policy: wallet.descriptor.policy()`, `rust/crypto/src/lib.rs:426`). What is needed: the wallet
answers with the policy of the wallet it was asked about (the trait in `rust/model/src/crypto.rs`,
`RealCrypto` in `rust/crypto/src/lib.rs`, `VectorCrypto` with the recorded policy), and the model
sets it with the name of the wallet before the screen opens. That is a change of the wallet and of
the crypto, which this unit was not to touch. To draw the policy of the test mnemonic there
without asking the wallet would put on a screen of confirmation a line the device has not
computed, so it was not done.

## After: the ladder (written by the coordinator of the lane, `w16:p4S`, 2026-12-13)

The lane ran the ladder in its own worktree; that run stopped at its rust step (exit 2: the
models disagree, as on `main`: #321) and the lane stopped answering at 02:23:50Z, before it
wrote this section. Its files under `build/` were not kept. The nine lines of the first shape
(`Policy: ` dropped) are expected to be gone from the next run of the ladder: that run is owed
with the next reading of #321, by the coordinator, in a clean tree.

Verified by the coordinator before the landing, at `ea51bcc`: `cargo test -p specte-model`
277 passed (the 2 new among them); the tests of the render 14 passed (the 1 new among them);
`tools/obligations.py --check` green; the two frames looked at (`Native Segwit, single key`
before, `Policy: Native Segwit, single key` after, nothing clipped). The evidence of this
directory was written by the lane and committed by the coordinator.
