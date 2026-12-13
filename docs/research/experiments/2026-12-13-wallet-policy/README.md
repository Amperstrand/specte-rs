# 2026-12-13: the wallet answers with the policy of the wallet it was asked about (#332)

The legacy asks the wallet it was asked about what the screen of confirmation shows
(`confirm_new_wallet`, `src/apps/wallets/manager.py:671-681`:
`ConfirmWalletScreen(w.name, w.full_policy, keys, w.is_complex)`), and the screen writes
`"Policy: " + policy` (`_build_screen`, `src/apps/wallets/screens.py:129`).

## What the port shows, and why

`Descriptor::policy` (`rust/wallet/src/descriptor.rs:839`) is the legacy's `Wallet.policy`
(`src/apps/wallets/wallet.py:340-346`): the class of the script, a comma and a space, then
`single key` or `k of n multisig` (`Native Segwit, single key`). The legacy's confirm and
info screens pass `full_policy` (`:349-362`): the class of the script, a line break, then
`single key`, or for a miniscript `Miniscript:\n` and the policy with its commas spaced.
#329 left that separator a question of the spec; this unit does not settle it. The port
shows what the model's variable holds for a wallet that is its own on `wallet.info` since
#329: the same text on both screens, from the one reading the real wallet already has
(`rust/crypto/src/lib.rs:426`).

## Before: `main` at 17fbdea

`console-main.log`: the test of the console, run on the tree of `main` with its one test
file copied in. The request opens `wallet_confirm` and the answer of the console is
`"labels":[]`: no line of policy.

## After: this branch

`console-branch.log`: the same request, and the console answers
`"labels":["Policy: Native Segwit, single key"]`; Confirm answers the host `success`, and
`wallet.info` of that wallet says the same line. What ran: `tests.md`. The firmware, before
and after: `sizes.md`.
