# The false-success mutants of `rust/model/src/kept.rs` (and of one of its hooks)

Run on commit `5ae2bea` by `/tmp` script of the session (one change per mutant, the three test
binaries, the file put back; the sources were compared with their copies after the last one).
`kept` is `rust/model/tests/kept.rs` (nine proofs), `stories` is `rust/model/tests/stories.rs`,
`twin` is `rust/board/device/tests/kept.rs` (three proofs on the virtual device, real wallet,
volume of `mkfs.vfat`, read back by the DOS tools).

| # | The change | `kept` fails | `stories` fails | `twin` fails |
|---|---|---|---|---|
| M1 | the wallet is not written to the card (`kept_wallet_stored` returns) | 6 | 1 | 1 |
| M2 | the name of the device is not written (`kept_label_stored` returns) | 2 | 1 | 1 |
| M3 | the wallets are not loaded (`kept_wallets_load` returns) | 4 | 0 | 1 |
| M4 | the wallet is written and read under `main`, whatever the network | 5 | 0 | 1 |
| M5 | the fingerprint is asked before the card holds anything of the port | 2 | 1 | 1 |
| M6 | the name is written on the Cancel of the prompt too (the hook tests no row) | 7 | 1 | 2 |
| M7 | the next wallet takes the smallest free number, not the one after the highest | 1 | 0 | 0 |

Every mutant is caught by at least one proof; six of the seven by the device twin as well. M7
is held by one proof alone (`a_rename_and_a_removal_follow_the_wallet_on_the_card`): no story
and no twin pins the number of the next folder.

The tests that fail, by name:

- M1: `a_folder_without_its_two_files_is_dropped_alone`, `a_rename_and_a_removal_follow_the_wallet_on_the_card`, `a_wallet_is_kept_under_the_fingerprint_of_its_key_and_the_network_of_the_device`, `a_wallet_the_host_brings_is_kept_on_the_card_under_the_folder_of_the_port`, `every_byte_written_to_the_card_in_one_way_is_listed`, `the_device_started_again_on_the_same_card_lists_the_wallet_and_the_wallet_has_it`; `stories_replay_in_the_model`; `the_wallet_and_the_name_are_back_after_the_device_is_started_again_on_the_same_card`.
- M2: `every_byte_written_to_the_card_in_one_way_is_listed`, `the_name_of_the_device_is_kept_on_the_card_and_is_answered_after_a_start`; `stories_replay_in_the_model`; the twin of the power cycle.
- M3: `a_folder_without_its_two_files_is_dropped_alone`, `a_rename_and_a_removal_follow_the_wallet_on_the_card`, `a_wallet_is_kept_under_the_fingerprint_of_its_key_and_the_network_of_the_device`, `the_device_started_again_on_the_same_card_lists_the_wallet_and_the_wallet_has_it`; the twin of the power cycle.
- M4: `a_folder_without_its_two_files_is_dropped_alone`, `a_rename_and_a_removal_follow_the_wallet_on_the_card`, `a_wallet_is_kept_under_the_fingerprint_of_its_key_and_the_network_of_the_device`, `a_wallet_the_host_brings_is_kept_on_the_card_under_the_folder_of_the_port`, `every_byte_written_to_the_card_in_one_way_is_listed`; the twin of the power cycle.
- M5: `an_empty_card_a_corrupt_card_and_no_card_load_nothing_and_say_nothing`, `the_device_started_again_on_the_same_card_lists_the_wallet_and_the_wallet_has_it`; `stories_replay_in_the_model`; `a_card_that_holds_nothing_of_the_port_costs_no_question_to_the_wallet`.
- M6: seven (all that write anything); `stories_replay_in_the_model`; `a_card_that_holds_nothing_of_the_port_costs_no_question_to_the_wallet`, the twin of the power cycle.
- M7: `a_rename_and_a_removal_follow_the_wallet_on_the_card`.

A first pass had three mutants that were conditional (one wrote nothing for a wallet named
`Legacy` alone) and the twin had no case of a FAT card holding nothing of the port: M1 passed
the twin and M5 was not seen there. Both are fixed: the mutants are unconditional now, and the
twin has the third case.
