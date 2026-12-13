# What ran

All through `heavy`, `CARGO_BUILD_JOBS=4`, in the target directory of the lane.

| What | Command | Result |
| --- | --- | --- |
| The console of the loopback on `main` (17fbdea), with the test file of this unit | `cargo host-test -p specte-device --test loopback_wallet a_wallet_asked_about` | red: `"labels":[]` (`console-main.log`) |
| The model: the test of this unit and the test of #329 | `cargo test -p specte-model --lib -- a_wallet_asked_about wallet_policy_label_keeps_prefix` | 2 passed |
| The crypto: the policy of a wallet asked about | `cargo test -p specte-crypto --lib -- the_policy_of_a_wallet_asked_about_is_its_own a_wallet_the_host_adds_is_checked` | see the pull request |
| The console of the loopback on this branch | `cargo host-test -p specte-device --test loopback_wallet` | see the pull request |

Not run by this lane (the coordinator's): the gate, the ladder, the nightly tier, the
journeys.
