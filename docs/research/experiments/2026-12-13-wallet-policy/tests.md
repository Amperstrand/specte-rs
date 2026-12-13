# What ran

All through `heavy`, `CARGO_BUILD_JOBS=4`, in the target directory of the lane.

| What | Command | Result |
| --- | --- | --- |
| The console of the loopback on `main` (17fbdea), with the test file of this unit copied in | `cargo host-test -p specte-device --test loopback_wallet a_wallet_asked_about` | red: `"labels":[]` (`console-main.log`) |
| The console of the loopback on this branch | `cargo host-test -p specte-device --test loopback_wallet` | 3 passed (`console-branch.log`) |
| The model: the test of this unit and the test of #329 | `cargo test -p specte-model --lib -- a_wallet_asked_about wallet_policy_label_keeps_prefix` | 2 passed |
| The crypto: the policy of a wallet asked about, and the check of a wallet the host adds | `cargo test -p specte-crypto --lib -- the_policy_of_a_wallet_asked_about_is_its_own a_wallet_the_host_adds_is_checked` | 2 passed |
| The firmware of `main`, without the wallet | `cargo build --release -p specte-board` | built (`sizes.md`) |
| The firmware of this branch, without and with the wallet | `cargo build --release -p specte-board`, then `--features wallet` | built (`sizes.md`) |

The model's lib was compiled whole for its tests (96 other tests filtered out, not run).
Not run by this lane (the coordinator's, or out of its time): the gate, the ladder, the
nightly tier, the journeys, the tests of the crypto that sign, the rest of the suites of
the model, of the crypto and of the device.
