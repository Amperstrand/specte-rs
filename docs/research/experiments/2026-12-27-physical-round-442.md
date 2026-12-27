# One physical round for the six parity fixes of #442 (runbook)

Written 2026-12-27, 14:25 CET, at `main` `00b52a6c`. Lane: parity remediation (ops #318).
Issues: #442, #569, #570, #571, #572, #573, #574. **A plan, not a record: no hardware was taken
for it.** It was not run when it was written.

## Why one round

Six pull requests close seven of the ten P0 visual causes of #442 (526 of the 660 screens the
campaign found). Each was proven the same way: a test of the model that fails on the tree before,
a test of the panel's pixels on the host, and the gate on its union with `main`. The six were
merged on one branch (`parity/remediation-442`, `ceb3c395`) and proven there again; what the
campaign's comparison said on that branch is on the session's record (ops #318).

None of that is the panel. The board is tier D (`docs/verification.md`), and the last run of the
stories there is of 2026-12-10. One sitting on the board judges the six together, so the owner
lands them with one round behind them instead of six.

## What the round is and is not

- It judges. It lands nothing (D-10, ops #291): the owner decides before and after.
- It is by hand, owner-gated, on the bench host (`ai-legion-small`), on the board of the lab
  place `f469-specter-film` (the STM32F469I-DISCO).
- It is one image, one seat, six checks, one record. A check that cannot be reached for a reason
  of the bench is SKIP, with the reason; SKIP is not FAIL and not PASS.

## Before the seat

1. **Which commit.** The image is built of a commit, never of a working tree. Two ways:
   - after the six land: the commit of `main` that holds them all;
   - before they land: `parity/remediation-442` on `origin`, the six merged (the lane left it at
     `ceb3c395`; its resolution of the conflicts is recorded on ops #318).
2. **The image**, once, with the paths fixed: `python3 rust/board/tools/build_image.py
   --checkout <a tree at that commit>` gives `build/board-image/specte-board.bin`, `image.json`
   and `IMAGE <json>` on the last line. Write the SHA-256 and the commit in the record. The sizes
   of the text, measured on each union with `main` at `00b52a6c` (text 1,528,484, data 140, bss
   15,972):

   | of | text | against `main` |
   |---|---|---|
   | `main` | 1,528,484 | |
   | #569 alone | +16 | |
   | #570 alone | +584 | |
   | #571 alone | +3,072 | |
   | #572 alone | +32 | |
   | #573 alone | -88 | |
   | #574 alone | +2,864 | |

   The image of the merged tree was not measured when this was written: measure it before the
   round and add the line.
3. **The seat**, under a signed name, with an entry on the seats board:
   `specte-rs#parity-20261227~est=1h~physical-round-442`. The worker reads the flash of the board
   whole before it writes (`/opt/bench/backups/` of the bench host): what ran before can be
   written back.
4. **The tools**: `python3 rust/board/tools/test_requirements.py` in the `.venv` says whether
   that Python has what `hw_worker.py`, `console.py` and `fb.py` need.

## The round

```
python3 rust/board/tools/hw_worker.py --image build/board-image/specte-board.bin --out evidence/round-442 \
    --as 'specte-rs#parity-20261227~est=1h~physical-round-442' --no-journey \
    --then "rust/board/tools/console.py --port {console} --wait-boot 120 '!identity'"
```

`!identity` names the commit the board runs: it is the first line of the record. Open the port
before the board is reset (the boot report and the first screen come once).

For every check, two readings at each step named: the panel (a photograph, or the framebuffer:
`python3 rust/board/tools/fb.py --port <port> --out <step>.png`), and what the device says
(`{"cmd":"screen"}` through `rust/board/tools/console.py`: its `labels` and `buttons`). Keep both under
`evidence/round-442/<check>/<step>`. The device comes up with no PIN set, on `regtest`; it keeps
no key, so the words are given again for a check that needs one. `!wipe` starts it over.

### 1. The words against phishing at the PIN (#569, cause `K-row-not-drawn-pin-words-d2b9ef`)

- **Steps**: menu, set a PIN; type a digit; type another; confirm.
- **The panel**: under the keypad, one word for the empty entry, and one more for each digit typed.
  Three digits typed: three words on the line.
- **The console**: `labels` carries the words (for the public test vector the first are `finger
  duck pilot`: the word of nothing typed, of `1`, of `12`).
- **Before**: the line was empty on the firmware, whatever was typed.
- **Fails if**: no word, a word that does not change with a digit, or a word after a wipe where
  the keystore was erased and not opened.

### 2. The rows the spec writes as they are shown (#570, cause `K-text-only-a-mnemonic-new-use-24-word-e6d40d`)

- **Steps**: (a) menu, generate a new key: the screen of the new mnemonic; (b) from the wallet
  type that asks for a derivation, the screen of the custom path.
- **The panel**: (a) `Use 24 words` under the table, and under it the grey line `Hint: click on
  any word above to edit it.`; (b) `m/` before the entry, large, the entry starting after it.
- **The console**: (a) `labels` has the hint line; (b) the `m/` is drawn in the row of its prefix.
- **Before**: neither line was on the panel (the rows were owed as never drawn).
- **Fails if**: a line is missing, doubled, or drawn over the table.

### 3. The address under its code (#571, causes `K-row-unreached-wallet-address-message-6a45fd`, `K-text-missing-wallet-address-bcrt1q-6r-ee7ab6`)

- **Steps**: give the words of the test vector; open the wallet `Default`; its address screen.
- **The panel**: under the QR code, the address in groups of six letters, four groups to a line,
  in the monospaced font, white, centred, two lines for the vector's first address.
- **The console**: `labels` has the policy of the wallet and the address whole, as the legacy
  writes it (each line padded to its width).
- **Before**: nothing under the code, and the address only in the QR.
- **Fails if**: no line, a group of another width, or a line that runs past the panel.

### 4. The name of a stored key (#572, cause `K-placeholder-alert-your-key-is-stored-a4a9de`)

- **Steps**: with a card in the slot: store the key on the card under a name; then store again
  under the same name.
- **The panel**: the alert `Your key is stored now.` and `Name: <the name typed>`; the second
  time, `File already exists: <the name>`.
- **The console**: the message of the state carries the name, not `{{name}}`.
- **Before**: `Name: {{name}}` on the panel.
- **Needs a card**: with no card on the bench the check is SKIP, with that reason.

### 5. The prompt of a message signature (#573, cause `K-text-missing-prompt-message-096c46`)

- **Steps**: the host asks for a message signature, twice: `signmessage m/0/1 ascii:hello`, then a
  message that is not text (`base64:AP8A`).
- **The panel**: `Message:`, a rule, the text, a rule; and for the second, `Hex message:` and
  `00ff00`. Nothing after the last rule.
- **The console**: the message of `prompt.signmessage` is exactly the legacy's text.
- **Before**: the line `(or 'Hex message: ...' when not ascii)` at the end of the prompt.
- **The wire**: a host request reaches the board by the wire the bench already drives
  (`rust/board/README.md`, the wire of Specter-DIY on a port). Confirm it before the seat; if the
  bench has no way to send one, the check is SKIP, with that reason.

### 6. The hint of each control on a screen of settings (#574, cause `K-row-not-drawn-host-settings-control-hi-6dac94`)

- **Steps**: menu, settings, communication: the USB setting; back; the QR scanner setting.
- **The panel**: `Enable USB communication`, and under it the grey hint (`This setting will
  completely enable or disable ...`); on the QR screen, four controls, each with its label, its
  hint and its switch, one under the other.
- **The console**: `labels` is the label and the hint of each control.
- **Before**: the label alone (drawn from the argument of the toggle), no hint, and `labels`
  empty.
- **Fails if**: a hint is missing, drawn over the switch under it, or said where the state lists
  none.

## The record

One note under `docs/research/experiments/`, in the form of the notes of the rounds before it
(`2026-12-08-the-generated-tier-on-the-board.md`): the image (commit, SHA-256, `!identity`), the
seat, and for each of the six PASS, FAIL or SKIP with the two readings and the step. A FAIL goes
to the pull request of its fix with the two readings; it does not close the cause. The record is
the evidence for tier D that each PR's body says was not run.

## What the round does not cover

- The five screens of the keypad's `Back` (cause `K-controls-derivation-input-missing-e5c9d1`):
  not fixed. The spec has the key; the device does not list it among its buttons where the legacy's
  simulator does, and a tap on it must work before it is listed.
- The two screens of the amount on the transaction confirmation (cause
  `K-field-transaction-amount-562e1f`): not fixed. The port draws the screen; its `labels` say
  none of its lines where the legacy's simulator lists them all.
- The five screens of `Receiving address` (cause `K-text-missing-wallet-address-receiving-df22ed`):
  an artifact of the legacy simulator's label registry (it keeps the text a label was made with),
  not a difference of the port.
- The 122 screens of the legacy's own (the firmware version of its environment, a traceback).
- The ` OFF ... ON ` text the legacy draws over each switch of a settings screen: the port has no
  such row.
