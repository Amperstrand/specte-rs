# Generated tier on 2fc4e42 (08:59:03 to 09:15:54 UTC)

Tier: 207 stories, 2481 steps, buttons as subset; 38 replayable on the firmware, 39 model-only, 130 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 348 stories failed |
| Rust model, the stories' expectations | {'stories': 207, 'steps': 2481, 'refused': 0, 'differing': 41} |
| Rust model, whole snapshots against the Python model | {'stories': 207, 'snapshots': 2688, 'refused': 0, 'differing': 94, 'stories_differing': 46}; by field: buttons 1, message 41, popup 37, response 15; during host requests: {'frames': 66, 'differing': 0, 'stories_differing': 0} |
| What the stories fire (`tools/coverage.py`) | committed stories: 131 of 293 transitions (110 of 174 simulator-testable), 77 of 111 states; with the tier: 178 of 293 transitions (148 of 174 simulator-testable), 87 of 112 states |
| Robot spec, firmware-replayable stories | 37 of 38 passed |
| Robot rust_sim, firmware-replayable stories | 30 of 38 passed |
| Robot legacy_sim, firmware-replayable stories | 19 of 38 passed |

simulator: /root/src/worktrees/after-main-target/debug/specte-sim, built 2026-12-11 08:57:54 UTC

Verdict: the models disagree.

## Robot spec: 1 failed

| story | failing keyword | what |
|---|---|---|
| gen.030 | Host Request And Confirm | host request 'addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTf |

## Robot rust_sim: 8 failed

| story | failing keyword | what |
|---|---|---|
| gen.010 | Device Should Show | screen mismatch: \| - message 'Extended public key is saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Extended public key is saved to t |
| gen.011 | Device Should Show | screen mismatch: \| - message 'Public keys are saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Public keys are saved to the file:\n\nck |
| gen.013 | Device Should Show | screen mismatch: \| - message 'File was successfully saved under:\n\n' not found on screen; texts: ['Success!', 'File was successfully saved under:\n\n |
| gen.017 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.021 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.024 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.026 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', '{{Mnemonic\|Data}} is saved as\n\nbip85-73c5d |
| gen.030 | Host Request And Confirm | host request 'addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTf |

## Robot legacy_sim: 19 failed

| story | failing keyword | what |
|---|---|---|
| gen.002 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Cancel'] \| - button 'Default' missing; device buttons: ['Cancel'] |
| gen.004 | Device Should Show | screen mismatch: \| - message 'Your key is stored now.\n\nName: {{name}}' not found on screen; texts: ['Success!', 'Success!', 'Your key is stored now. |
| gen.005 | Device Should Show | screen mismatch: \| - button 'Default' missing; device buttons: ['Cancel'] \| - button 'Default' missing; device buttons: ['Cancel'] |
| gen.006 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
| gen.008 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
| gen.010 | Device Should Show | screen mismatch: \| - message 'Extended public key is saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Saved!', 'Extended public key is  |
| gen.011 | Device Should Show | screen mismatch: \| - message 'Public keys are saved to the file:\n\n' not found on screen; texts: ['Saved!', 'Saved!', 'Public keys are saved to the f |
| gen.013 | Device Should Show | screen mismatch: \| - message 'File was successfully saved under:\n\n' not found on screen; texts: ['Success!', 'Success!', 'File was successfully save |
| gen.017 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Mnemonic is saved as\n\nbip85-73c |
| gen.021 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.024 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.026 | Device Should Show | screen mismatch: \| - message '{{Mnemonic\|Data}} is saved as\n\n' not found on screen; texts: ['Success', 'Success', 'Data is saved as\n\nbip85-73c5da0 |
| gen.030 | Host Request And Confirm | Empty |
| gen.031 | Host Request And Confirm | popup mismatch: \| - title: expected 'Inputs:\n{{inputs summary}}', device shows 'Inputs:\n0.98998026 tBTC\nfrom "Default"' |
| gen.032 | Device Should Show | screen mismatch: \| - screen: expected 'exit_dialog', device shows 'mnemonic_recover' ('RecoverMnemonicScreen') \| - button 'No, stay here' missing; dev |
| gen.033 | Device Should Show | screen mismatch: \| - screen: expected 'exit_dialog', device shows 'mnemonic_recover' ('RecoverMnemonicScreen') \| - button 'No, stay here' missing; dev |
| gen.034 | Device Should Show | screen mismatch: \| - screen: expected 'pin', device shows 'menu' ('Menu') \| - title: expected 'Enter your PIN code', device shows 'What do you want to |
| gen.035 | Device Should Show | screen mismatch: \| - title: expected 'Device settings', device shows 'What do you want to do?' \| - button 'Communication' missing; device buttons: ['G |
| gen.036 | Device Should Show | screen mismatch: \| - message 'Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File ".../src/hosts/core.py", line 96,  |
