The host command table on the board, 2026-12-10T16:20:08Z, image `0xce70afa3`.

| request | the panel it opened | what the device answered | kind | the host's judgement |
|---|---|---|---|---|
| `fingerprint` |  | `73c5da0a` | answered | is_the_vectors ok |
| `xpub m/44h/1h/0h` |  | `tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAq…` | answered | is_derived_here ok |
| `xpub m/84h/1h/0h` |  | `tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZ…` | answered | is_derived_here ok |
| `getrandom 8` |  | `167ed2d0de92dcee` | answered | is_8_bytes ok, differs_from_the_call_before ok |
| `listwallets` |  | `["Default"]` | answered | lists_the_default_wallet ok |
| `addwallet Probed&wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZD` | Add wallet "Probed"? | `success` | answered | the_device_says_success ok, the_device_lists_it ok |
| `sign cHNidP8BAHECAAAAAbFuRUKOBrORkYrs+oEFDqG2TYyh2adZ6Ab` | Inputs: 0.50000000 tBTC from "Default" | `cHNidP8BAHECAAAAAbFuRUKOBrORkYrs+oEFD…` | answered | core_finalized ok, core_mempool ok, core_mined ok |
| `signmessage m/84h/1h/0h/0/0 ascii:hello from the host` | Sign message with private key at m/84h/1h/0h/0/0? | `IDDQk7oUXOI7UL2eER2O9uzEBXd6dd5YaCOg5…` | answered | the_signature_recovers_the_key_at_the_path ok |
| `bip39: abandon abandon abandon abandon abandon abandon a` | Load this mnemonic to memory? | `success` | answered | the_panel_lists_the_request_s_words ok, the_tap_is_taken ok |
| `backup` |  | `error: Can't find matching app for th…` | refused | the_bare_word_is_refused ok |
| `slip77` | Confirm the action | `cSq2TBBY9qHJ5p7uS1H4QHe6icWiDyvjt9vpd…` | answered | is_derived_from_the_words ok |
| `set_mnemonic abandon abandon abandon abandon abandon aba` |  | `error: Can't find matching app for th…` | refused | the_key_is_unchanged ok |
| a phrase, scanned: driven here as the recovery screen takes it |  | `` | a scan | the_key_of_the_phrase_is_answered ok |
| `showaddr wpkh m/84h/1h/0h/0/0` | Default  #708092  | `bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9…` | answered | the_panel_of_the_wallet_is_shown ok, the_legacy_s_answer ok |
| `verify_address bitcoin:bcrt1q6rz28mcfaxtmd6v789l9rrlrusd` | Default  #708092  | `success` | answered | the_panel_of_the_wallet_is_shown ok, the_legacy_s_answer ok |
| `addasset 00000000000000000000000000000000000000000000000` |  | `error: not in this build` | not in this build | not_in_this_build ok |
| `dumpassets` |  | `error: not in this build` | not in this build | not_in_this_build ok |
| `getlabel` |  | `Specter-DIY` | answered | has_a_label ok |
| `setlabel Mission` | Set device label to: Mission | `Mission` | answered | the_label_is_set ok |
| a file of wallet software, scanned: the console has no scan |  | `` | a scan |  |
| `backup` to a key made on the device |  | `error: Can't find matching app for th…` | refused | the_bare_word_is_refused ok, the_fingerprint_is_derived_from_the_words ok, the_key_stays ok |
| `slip77` to a key made on the device | Confirm the action | `cTzLU7TaHj5WGQjvXZMfkgcSqugXpHDh3hDVB…` | answered | is_derived_from_the_words ok |
| `bip39: abandon abandon abandon abandon abandon abandon a` to a key made on the device | Load this mnemonic to memory? | `success` | answered | the_words_of_the_request_are_loaded ok, the_tap_is_taken ok |

To a device that made its own key (`f33742cb`, words `exile … gorilla`):
- the bare word `backup` made the panel list ``; the device answered `error: Can't find matching app for this request:

 b'backup'`, and the key stayed;
- a `slip77` request answered `cTzLU7TaHj5W…`;
- the `backup` request of the legacy left the device at `73c5da0a`.
