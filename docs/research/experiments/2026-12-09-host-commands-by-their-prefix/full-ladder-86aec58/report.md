# Generated tier on 86aec58 (12:17:06 to 13:44:21 UTC)

Tier: 202 stories, 2501 steps, buttons as subset; 37 replayable on the firmware, 38 model-only, 127 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 326 stories failed |
| Rust model, the stories' expectations | {'stories': 202, 'steps': 2501, 'refused': 0, 'differing': 0} |
| Rust model, whole snapshots against the Python model | {'stories': 202, 'snapshots': 2703, 'refused': 0, 'differing': 52, 'stories_differing': 11}; by field: popup 37, response 15; during host requests: {'frames': 66, 'differing': 0, 'stories_differing': 0} |
| What the stories fire (`tools/coverage.py`) | committed stories: 119 of 272 transitions (103 of 177 simulator-testable), 74 of 108 states; with the tier: 178 of 272 transitions (152 of 177 simulator-testable), 87 of 109 states |
| Robot spec, firmware-replayable stories | 36 of 37 passed |
| Robot legacy_sim, firmware-replayable stories | 17 of 37 passed |

simulator: cargo build rc=101, built ?

Verdict: the models disagree.

## Robot spec: 1 failed

| story | failing keyword | what |
|---|---|---|
| gen.029 | Host Request And Confirm | host request 'addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTf |

## Robot legacy_sim: 20 failed

| story | failing keyword | what |
|---|---|---|
| gen.002 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Cancel'] \| - button 'Default' missing; device buttons: ['Cancel'] |
| gen.004 | Device Should Show | screen mismatch: \| - message 'Your key is stored now.\n\nName: {{name}}' not found on screen; texts: ['Success!', 'Success!', 'Your key is stored now. |
| gen.005 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Cancel'] \| - button 'Default' missing; device buttons: ['Cancel'] |
| gen.006 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
| gen.008 | Device Should Show | screen mismatch: \| - screen: expected 'mnemonic_export', device shows 'menu' ('Menu') \| - title: expected 'Your recovery phrase:', device shows 'What  |
| gen.009 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Wallets', 'Master public keys', 'Deterministic derivation (BIP-85)', 'Scan QR code',  |
| gen.010 | Device Should Show | screen mismatch: \| - message 'Extended public key is saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Saved!', 'Extended public key is  |
| gen.012 | Device Should Show | screen mismatch: \| - message 'File was successfully saved under:\n\n' not found on screen; texts: ['Success!', 'Success!', 'File was successfully save |
| gen.016 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Mnemonic is saved as\n\nbip85-73c |
| gen.020 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.023 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.025 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.028 | Host Request And Confirm | popup mismatch: \| - screen: expected 'mnemonic_prompt', device shows 'prompt' ('Prompt') |
| gen.029 | Host Request And Confirm | Empty |
| gen.030 | Host Request And Confirm | popup mismatch: \| - title: expected 'Inputs:\n{{inputs summary}}', device shows 'Inputs:\n0.98998026 tBTC\nfrom "Default"' |
| gen.031 | Device Should Show | screen mismatch: \| - screen: expected 'exit_dialog', device shows 'mnemonic_recover' ('RecoverMnemonicScreen') \| - button 'No, stay here' missing; dev |
| gen.032 | Device Should Show | screen mismatch: \| - screen: expected 'exit_dialog', device shows 'mnemonic_recover' ('RecoverMnemonicScreen') \| - button 'No, stay here' missing; dev |
| gen.033 | Device Should Show | screen mismatch: \| - screen: expected 'pin', device shows 'menu' ('Menu') \| - title: expected 'Enter your PIN code', device shows 'What do you want to |
| gen.034 | Device Should Show | screen mismatch: \| - title: expected 'Device settings', device shows 'What do you want to do?' \| - button 'Communication' missing; device buttons: ['G |
| gen.035 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
