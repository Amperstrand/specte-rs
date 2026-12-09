The host command table on the board, 2026-12-08T15:26:48Z, image `0x2707073d`.

| request | the panel it opened | what the device answered | kind | the host's judgement |
|---|---|---|---|---|
| `fingerprint` |  | `73c5da0a` | answered | is_the_vectors ok |
| `xpub m/44h/1h/0h` |  | `tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAq…` | answered | is_derived_here ok |
| `xpub m/84h/1h/0h` |  | `tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZ…` | answered | is_derived_here ok |
| `getrandom 8` |  | `daf6455acc7ebef6` | answered | is_8_bytes ok, differs_from_the_call_before ok |
| `listwallets` |  | `["Default"]` | answered | lists_the_default_wallet ok |
| `addwallet Probed&wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZD` | Add wallet "Probed"? | `success` | answered | the_device_says_success ok, the_device_lists_it ok |
| `sign cHNidP8BAHECAAAAAWd+fTnM1xmdhfGJIuY2BE59/XjlqwI2WQA` | Inputs: 0.50000000 tBTC from "Default" | `cHNidP8BAHECAAAAAWd+fTnM1xmdhfGJIuY2B…` | answered | core_finalized ok, core_mempool ok, core_mined ok |
| `signmessage m/84h/1h/0h/0/0 ascii:hello from the host` | Sign message with private key at m/84h/1h/0h/0/0? | `IDDQk7oUXOI7UL2eER2O9uzEBXd6dd5YaCOg5…` | answered | the_signature_recovers_the_key_at_the_path ok |
| `bip39: abandon abandon abandon abandon abandon abandon a` | Imported mnemonic: | `error: User cancelled` | refused | the_panel_lists_the_request_s_words FAILS, the_tap_is_taken FAILS |
| `backup` | Load this mnemonic to memory? | `error: User cancelled` | refused | the_bare_word_is_refused FAILS |
| `slip77` | Confirm the action | `cSq2TBBY9qHJ5p7uS1H4QHe6icWiDyvjt9vpd…` | answered | is_derived_from_the_words ok |
| `set_mnemonic abandon abandon abandon abandon abandon aba` |  | `error: not in this build` | not in this build | the_key_is_unchanged ok |
| a phrase, scanned: driven here as the recovery screen takes it |  | `` | a scan | the_key_of_the_phrase_is_answered ok |
| `showaddr Default 0` |  | `error: not in this build` | not in this build |  |
| `verify_address bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3c` |  | `error: not in this build` | not in this build |  |
| `addasset 00000000000000000000000000000000000000000000000` |  | `error: not in this build` | not in this build |  |
| `dumpassets` |  | `error: not in this build` | not in this build |  |
| `getlabel` |  | `Specter-DIY` | answered | has_a_label ok |
| `setlabel Mission` | Set device label to: Mission | `Mission` | answered | the_label_is_set ok |
| a file of wallet software, scanned: the console has no scan |  | `` | a scan |  |
| `backup` to a key made on the device | Load this mnemonic to memory? | `success` | answered | the_words_on_the_panel_are_the_key_s FAILS, the_fingerprint_is_derived_from_the_words ok, the_key_stays ok |
| `slip77` to a key made on the device | Confirm the action | `cSgn91QptZp7GYqtApSstxzvkwSeNfLEbtA2a…` | answered | is_derived_from_the_words ok |
| `bip39: abandon abandon abandon abandon abandon abandon a` to a key made on the device | Imported mnemonic: | `error: User cancelled` | refused | the_words_of_the_request_are_loaded FAILS, the_tap_is_taken FAILS |

To a device that made its own key (`07740223`, words `clip … kiss`):
- the bare word `backup` made the panel list `abandon abandon abandon … about`; the device answered `success`, and the key stayed;
- a `slip77` request answered `cSgn91QptZp7…`;
- the `backup` request of the legacy left the device at `07740223`.
