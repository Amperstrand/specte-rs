# Generated tier on ed59d46 (10:55:27 to 11:15:08 UTC)

Tier: 277 stories, 2982 steps, buttons as subset; 52 replayable on the firmware, 53 model-only, 172 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 441 stories failed |
| Rust model, the stories' expectations | {'stories': 277, 'steps': 2982, 'refused': 0, 'differing': 53} |
| Rust model, whole snapshots against the Python model | {'stories': 277, 'snapshots': 3259, 'refused': 0, 'differing': 137, 'stories_differing': 76}; by field: buttons 1, message 61, popup 43, response 16, title 16; during host requests: {'frames': 71, 'differing': 0, 'stories_differing': 0} |
| What the stories fire (`tools/coverage.py`) | committed stories: 153 of 319 transitions (124 of 181 simulator-testable), 81 of 111 states; with the tier: 186 of 319 transitions (153 of 181 simulator-testable), 87 of 112 states |
| Robot spec, firmware-replayable stories | 51 of 52 passed |
| Robot rust_sim, firmware-replayable stories | 42 of 52 passed |
| Robot legacy_sim, firmware-replayable stories | 31 of 52 passed |

simulator: /root/.cargo-target-specte-triage-stalepush/debug/specte-sim, built 2026-12-11 10:50:02 UTC

Verdict: the models disagree.

## Robot spec: 1 failed

| story | failing keyword | what |
|---|---|---|
| gen.044 | Host Request And Confirm | host request 'addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTf |

## Robot rust_sim: 10 failed

| story | failing keyword | what |
|---|---|---|
| gen.010 | Device Should Show | screen mismatch: \| - title: expected 'Legacy', device shows 'Default' \| device: Menu 'Default' buttons=['Show detailed information', 'Export wallet de |
| gen.011 | Device Should Show | screen mismatch: \| - message 'Extended public key is saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Extended public key is saved to t |
| gen.022 | Device Should Show | screen mismatch: \| - message 'Public keys are saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Public keys are saved to the file:\n\nsp |
| gen.023 | Device Should Show | screen mismatch: \| - message 'Public keys are saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Public keys are saved to the file:\n\nck |
| gen.025 | Device Should Show | screen mismatch: \| - message 'File was successfully saved under:\n\n' not found on screen; texts: ['Success!', 'File was successfully saved under:\n\n |
| gen.029 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.035 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.038 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.040 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.044 | Host Request And Confirm | host request 'addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTf |

## Robot legacy_sim: 21 failed

| story | failing keyword | what |
|---|---|---|
| gen.002 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Cancel'] \| - button 'Default' missing; device buttons: ['Cancel'] |
| gen.004 | Device Should Show | screen mismatch: \| - message 'Your key is stored now.\n\nName: {{name}}' not found on screen; texts: ['Success!', 'Success!', 'Your key is stored now. |
| gen.005 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Cancel'] \| - button 'Default' missing; device buttons: ['Cancel'] |
| gen.006 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
| gen.008 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
| gen.010 | Device Should Show | screen mismatch: \| - screen: expected 'menu', device shows 'wallet_address' ('WalletScreen') \| - title: expected 'Legacy', device shows '    Default   |
| gen.011 | Device Should Show | screen mismatch: \| - message 'Extended public key is saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Saved!', 'Extended public key is  |
| gen.022 | Device Should Show | screen mismatch: \| - message 'Public keys are saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Saved!', 'Public keys are saved to the f |
| gen.023 | Device Should Show | screen mismatch: \| - message 'Public keys are saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Saved!', 'Public keys are saved to the f |
| gen.025 | Device Should Show | screen mismatch: \| - message 'File was successfully saved under:\n\n' not found on screen; texts: ['Success!', 'Success!', 'File was successfully save |
| gen.029 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Mnemonic is saved as\n\nbip85-73c |
| gen.035 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.038 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.040 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.044 | Host Request And Confirm | Empty |
| gen.045 | Host Request And Confirm | popup mismatch: \| - title: expected 'Inputs:\n{{inputs summary}}', device shows 'Inputs:\n0.98998026 tBTC\nfrom "Default"' |
| gen.046 | Device Should Show | screen mismatch: \| - screen: expected 'exit_dialog', device shows 'mnemonic_recover' ('RecoverMnemonicScreen') \| - button 'No, stay here' missing; dev |
| gen.047 | Device Should Show | screen mismatch: \| - screen: expected 'exit_dialog', device shows 'mnemonic_recover' ('RecoverMnemonicScreen') \| - button 'No, stay here' missing; dev |
| gen.048 | Device Should Show | screen mismatch: \| - screen: expected 'pin', device shows 'menu' ('Menu') \| - title: expected 'Enter your PIN code', device shows 'What do you want to |
| gen.049 | Device Should Show | screen mismatch: \| - title: expected 'Device settings', device shows 'What do you want to do?' \| - button 'Communication' missing; device buttons: ['G |
| gen.050 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
