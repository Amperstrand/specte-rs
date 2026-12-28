# One physical round for the eight parity fixes of #442 (runbook)

Written 2026-12-27 (its first commit, `8e402d63`, at 14:14 CET), at `main` `00b52a6c`; rewritten
2026-12-28 after its independent read, and after the eight landed on `main` (the merge of each
and the tree it gave are in the comment "Integration evidence" of its pull request).
Lane: parity remediation (ops #318). Issues: #442, #569, #570, #571, #572, #573, #574, #576, #577.
**A plan, not a record: no hardware was taken for it.** It was not run when it was written.

## Why one round

Eight pull requests close nine of the ten P0 visual causes of #442 (the counts of screens are
those of the campaign's report on #442). The cause ids, `K-...`, are those of
`docs/research/experiments/2026-12-26-visual-parity-gen2/p0-causes.json` on the branch
`tools/visual-parity-gen2` (`77d5dbf2`), which is not on `main`: they are quoted here to name
the causes. The tenth is an artifact of the simulator of the legacy. Each fix was proven the same
way: a test of the model that fails on the tree before, a test of the panel's pixels on the host,
and the gate on its union with `main`; and each landed with the report of a second reader on its
pull request, and what that reader asked for done or said.

None of that is the panel. The board is tier D (`docs/verification.md`), and the last run of the
stories there is of 2026-12-10. One sitting on the board judges the eight together, so the owner
has one round behind them instead of eight.

## What the round is and is not

- It judges. It lands nothing: D-10 of the ops registry (amperstrand-ops #291) keeps that with
  the owner.
- It is by hand, owner-gated. The worker runs where its operator is and reaches the bench host
  (`ai-legion-small`) by `ssh` and `labgrid-client` (`hw_worker.py`: `BENCH`, `COORDINATOR`,
  `on_bench`, `labgrid`). The board is the one of the lab place `f469-specter-film` (the
  STM32F469I-DISCO).
- It is one image, two holds of the seat, eight checks, one record. A check that cannot be
  reached for a reason of the bench or of the image is SKIP, with the reason; SKIP is not FAIL
  and not PASS.

## Before the seat

1. **Which commit.** The image is built of a commit, never of a working tree: the commit of
   `main` that holds the eight. Read it from a fresh `origin/main` (`git fetch`, then
   `git rev-parse origin/main`) and check that the eight "Integration evidence" comments name
   commits it holds; never from memory.
2. **The image**, once, with the paths fixed: `python3 rust/board/tools/build_image.py
   --checkout <a tree at that commit>` gives `build/board-image/specte-board.bin`, `image.json`
   and `IMAGE <json>` on the last line. Write the commit and the SHA-256 in the record: both
   come from `image.json` and the `IMAGE` line (`build_image.py`). `!identity` does not name the
   commit: it answers the length and the CRC32 of the image the board runs
   (`rust/board/device/src/identity.rs`), which the `IMAGE` line gives for the file: equal CRCs
   tie the board to the commit. The bytes of the text, as each landed (release,
   `arm-none-eabi-size` on the union of that pull request with the `main` of its moment; the
   measure of each is in the gate comment of its pull request):

   | `main` after | text | data | bss |
   |---|---|---|---|
   | `00b52a6c`, before the eight | 1,528,484 | 140 | 15,972 |
   | #569 | 1,529,452 | 140 | 15,972 |
   | #570 | 1,530,076 | 140 | 15,972 |
   | #571 | 1,532,876 | 140 | 15,972 |
   | #572 | 1,531,700 | 140 | 15,972 |
   | #573 | 1,531,604 | 140 | 15,972 |
   | #574 | 1,534,332 | 140 | 15,972 |
   | #576 | 1,535,380 | 140 | 15,972 |
   | #577 | 1,536,676 | 140 | 15,972 |

   Each line is a whole tree: one is not the sum of the changes before it, and a line lower than
   the one over it means the linker placed the code otherwise, not that a change removed bytes.
3. **The seat**, under a signed name, with an entry written by hand on the seats board
   (`/root/bench/SEATS.md` on the bench host, as the round of 2026-12-09 did; the worker writes
   no entry): `specte-rs#parity-<yyyymmdd>~est=1h~physical-round-442`. The worker reads the
   flash of the board whole before it writes (`/opt/bench/backups/` of the bench host): what ran
   before can be written back.
4. **The tools**: `python3 rust/board/tools/test_requirements.py` in the `.venv` says whether
   that Python has what `hw_worker.py`, `console.py` and `fb.py` need. Read its answer before
   the seat is taken, not after: on 2026-12-08 the seat was held for seventeen minutes by a run
   that had stopped at its first line for want of `pyserial`
   (`2026-12-08-the-generated-tier-on-the-board.md`, item 1).

## The round

```
python3 rust/board/tools/hw_worker.py --image build/board-image/specte-board.bin --out evidence/round-442 \
    --as 'specte-rs#parity-<yyyymmdd>~est=1h~physical-round-442' --no-journey \
    --then "rust/board/tools/console.py --port {console} '!status'"
```

What the worker does, in its order (`hw_worker.py`, `main` and `bring_up`): it takes the place;
it opens the console; it asks `!identity` itself and resets the board if it must; it reads the
boot report and leaves the board up on the image; then, the console closed, it runs `--then`;
and it releases the place in its `finally`, whatever happened. Three things follow:

- **No `--wait-boot` in `--then`.** The board is up when the command runs, and a board that is
  up sends no boot report: `console.py --wait-boot N` would print `!! no boot report within N s`
  and send nothing (the fault of 2026-12-08, the same note, item 2). The first version of this
  runbook had `--wait-boot 120` there.
- `evidence/round-442/board.json` keeps what the checks need: `console`, the URL of the console
  (`rfc2217://<host>:<port>`), and `image`, the length and the CRC32 of the file, which the
  board's `!identity` answers when it runs it.
- **The seat is released before the first check.** Take it again before any line goes to the
  console, under the same signed name, and release it when the last reading is taken:
  `LG_USERNAME='<the name>' labgrid-client -x 127.0.0.1:20408 -p f469-specter-film acquire`,
  and `release` at the end (the two calls `hw_worker.py` makes; the coordinator is
  `LG_COORDINATOR`, by default `127.0.0.1:20408`). A refused acquire is the end of the sequence:
  no line goes to a console without the seat (the same note, item 3). A run on a seat is watched
  from its first second (what that run changed).

For every check, two readings at each step named: the panel (the framebuffer:
`python3 rust/board/tools/fb.py --port <port> --out <step>.png`; a photograph of the board's own
panel where the round can take one), and what the device says
(`python3 rust/board/tools/console.py --port <port> '{"cmd":"screen"}'`: its `labels` and its
`buttons`). The readings go under `docs/research/experiments/<date>-physical-round-442/`, beside
the record, as evidence goes beside its note (`docs/development.md`, "Evidence, the ledger, and a
pull request"). `evidence/round-442/` is scratch: nothing of it is committed.

**What the board is when it is up.** On `regtest`, with no PIN set: the image keeps no keystore
at rest (`Model::with_random_bytes`, `rust/board/firmware/src/main.rs`; the keystore of the model
is `AbsentKeyStore`, `rust/model/src/parts.rs`), so nothing of a key survives `!wipe`, and the
device comes up on `Choose your PIN code` (`pin.setup.choose`). For a check that needs a key the
words are given on `Enter recovery phrase`: `{"cmd":"mnemonic","value":"<the words>"}`, then
`Done` (`unlock_with`, `journey.py`); the words are those of `TEST_WORDS` of `journey.py`. A host
request reaches the board over the console as its USB carrier brings it
(`rust/board/device/src/session.rs`; `ask` of `commands.py`; the journeys sent them on the board
on 2026-12-10, `2026-12-10-the-device-closed-to-its-host-on-the-board.md`):
`{"cmd":"host","request":"<the command and its arguments>"}`.

### 1. The words against phishing at the PIN (#569, cause `K-row-not-drawn-pin-words-d2b9ef`)

- **Steps**: the PIN pad at boot (`Choose your PIN code`); type a digit; type another.
  Nothing is confirmed: `!wipe` starts the device over.
- **The panel**: on the legacy, one word for the empty entry and one more for each digit typed
  (`src/gui/screens/input.py:224`, `:286`, `:299-301`): two digits typed, three words on the
  line. On this image: no word, whatever is typed.
- **The console**: on the legacy, `labels` carries the words; on this image, no word.
- **This check cannot pass on this image.** The words come from the secret of the keystore
  (`auth_word`), and the firmware of these commits has none
  (`rust/model/src/tests/pin_words.rs`, `a_keystore_without_a_secret_says_no_word`). The expected
  reading is "no word" on the panel and in `labels`: that is not a PASS of #569. Record the
  reading, then SKIP, with the reason "no keystore at rest in the firmware"; #569 is judged on
  the board when an image carries one (#338).
- **Fails if**: a word is drawn on this image (from no keystore it cannot come), or the pad is
  not drawn.

### 2. The rows the spec writes as they are shown (#570, cause `K-text-only-a-mnemonic-new-use-24-word-e6d40d`)

- **Steps**: (a) menu, `Generate new key`: the screen `Your recovery phrase:` (`mnemonic.new`);
  (b) from the wallet that asks for a derivation, `Enter derivation path` (`derivation.input`).
- **The panel**: (a) `Use 24 words` under the table, and under it the grey line `Hint: click on
  any word above to edit it.`; (b) `m/` before the entry, large, the entry starting after it.
- **The console**: (a) `labels` has the hint line; (b) `labels` has `m/`.
- **Before**: neither line was on the panel (the rows were owed as never drawn).
- **Fails if**: a line is missing, doubled, or drawn over the table.
- **The words of (a)** are a seed the device makes of its own entropy. The picture of that
  screen is not kept and not committed: what the record keeps of (a) is the reading of the
  console and the two rows read on the panel. `!wipe` ends (a).

### 3. The address under its code (#571, causes `K-row-unreached-wallet-address-message-6a45fd`, `K-text-missing-wallet-address-bcrt1q-6r-ee7ab6`)

- **Steps**: give the words (`Enter recovery phrase`, as above); open the wallet `Default`; its
  address screen.
- **The panel**: under the QR code, the address in groups of six letters, four groups to a line,
  in the monospaced font, white, centred, two lines for the vector's first address.
- **The console**: `labels` has the policy of the wallet and the address whole, as the legacy
  writes it (each line padded to its width).
- **Before**: nothing under the code, and the address only in the QR.
- **Fails if**: no line, a group of another width, or a line that runs past the panel.
- **Not a FAIL**: an address of three lines drawn over the warning row, where the legacy moves
  the warning down (#579).

### 4. The name of a stored key (#572, cause `K-placeholder-alert-your-key-is-stored-a4a9de`)

- **Steps**: with the words given (as for check 3), `Done`: the screen that offers to keep the
  key (`storage.flash`), its button `Save key`; the menu of the media (`storage.media`),
  `Internal flash` (offered with or without a card); `Enter a name for this seed`
  (`storage.name`), a name typed; `Done`.
- **The panel**: the alert `Success!`, `Your key is stored now.` and `Name: <the name typed>`.
- **The console**: the message of `alert.key_stored` carries the name, not `{{seed name}}`.
- **Before**: `Name: {{name}}` on the panel.
- **Needs a card**: the second screen of the fix, `File already exists: <the name>`
  (`prompt.file_exists`), comes only where the storage holds the file; the storage of the
  firmware is the card or none (`main.rs`). With no card on the bench that screen is SKIP, with
  that reason.

### 5. The prompt of a message signature (#573, cause `K-text-missing-prompt-message-096c46`)

- **Steps**: the host asks for a message signature, twice over the console:
  `{"cmd":"host","request":"signmessage m/0/1 ascii:hello"}`, then
  `{"cmd":"host","request":"signmessage m/0/1 base64:AP8A"}`. No key is needed for a request
  that names its path with `m`. Cancel each prompt.
- **The panel**: `Message:`, a rule, the text, a rule; and for the second, `Hex message:` and
  `00ff00`. Nothing after the last rule.
- **The console**: the `message` of the screen event is exactly the legacy's text.
- **Before**: the line `(or 'Hex message: ...' when not ascii)` at the end of the prompt.

### 6. The hint of each control on a screen of settings (#574, cause `K-row-not-drawn-host-settings-control-hi-6dac94`)

- **Steps**: menu, settings, communication: the USB setting; back; the QR scanner setting.
- **The panel**: `Enable USB communication`, and under it the grey hint; on the QR screen, four
  controls, each with its label, its hint and its switch, one under the other.
- **The console**: `labels` is the label and the hint of each control.
- **Before**: the label alone (drawn from the argument of the toggle), no hint, and `labels`
  empty.
- **Fails if**: a hint is missing, drawn over the switch under it, or said where the state lists
  none.
- **Not a FAIL**: the hint of the USB communication is cut with three dots on one line (124
  characters; the legacy wraps it): #580. The ` OFF ... ON ` text over each switch is not
  drawn: #582.

### 7. The word `Back` among the keys of the derivation pad (#576, cause `K-controls-derivation-input-missing-e5c9d1`)

- **Steps**: with a key loaded from the words: menu, `Master public keys`, `Enter custom
  derivation`; then press the key `Back` of the pad: `{"cmd":"key","value":"Back"}`.
- **The panel**: the keypad of sixteen keys, the word `Back` the thirteenth; the press leaves the
  screen.
- **The console**: the screen event lists the keys after the buttons, each `"key": true`, and
  `{"text": "Back", "value": null, "key": true}` among them; the keys are in the order the
  theme gives (`1`, `2`, `3`, the erase key, ..., `Back`, `0`, ...), as the legacy's trace lists
  a keyboard (`hil/trace_board.py:465-473`). Where a pad is shuffled it says the digits
  ascending and not the order on the panel: the legacy keeps that secret by design
  (`hil/trace_board.py:496-498`).
- **Before**: `buttons: []` on the console; the key was drawn and worked.
- **Fails if**: `Back` is not in the list, a key is said as a button (no `"key": true`), the keys
  of a pad are listed on a screen that has none (the menu after a PIN), or the press does nothing.

### 8. The lines of the confirmation of a signature (#577, cause `K-field-transaction-amount-562e1f`)

- **Steps**: with a key loaded from the words: the host asks for the signature of a
  transaction: `{"cmd":"host","request":"sign <the PSBT>"}`, the PSBT of the recorded example
  (`commands.sign.example.request` of the compiled spec without its `sign `; the example of
  `rust/crypto/tests/recorded.rs`); on the screen, the switch of the details; then Cancel.
- **The panel**: the summary: `0.10000000 tBTC to`, the address in groups of six, `Fee: 11139
  satoshi (0.11%)`; with the switch on, `1 INPUT`, the input, `2 OUTPUTS`, the change output, the
  payment.
- **The console**: `labels` carries the lines of both pages, the address as the legacy writes it
  (`"bcrt1q 9sf2z3 x74jfv \ndcm7ez jld4sh crs9k8 \n4yew26 2e"`, padded to its lines); a warning,
  where there is one, as one label (`WARNING!` over its lines), as the legacy registers it
  (`src/gui/screens/transaction.py:68-72`, `:279-285`).
- **Before**: nothing on the console, neither the label of the template nor a line (`labels: []`);
  the lines were drawn. Whether `Show detailed information` is said is the matter of #570.
- **Not a FAIL**: one amount more than the simulator of the legacy lists (the change output,
  `0.88986887 tBTC`): the legacy device draws that line too.

## The record

One note under `docs/research/experiments/`, in the form of the notes of the rounds before it
(`2026-12-08-the-generated-tier-on-the-board.md`): the image (commit, SHA-256, and the length
and CRC32 of `!identity`), the two holds of the seat, and for each of the eight PASS, FAIL or
SKIP with the reason, the two readings and the step; its evidence beside it. A FAIL goes to the
pull request of its fix with the two readings; it does not close the cause. The record is the
evidence for tier D that each pull request's body says was not run.

## What the round does not cover

- The words against phishing at the PIN (check 1): the image keeps no keystore. SKIP, until an
  image carries one.
- The second screen of #572 (`File already exists`) without a card on the bench.
- An address of three lines drawn over the warning row of the wallet, where the legacy moves the
  warning down (#579).
- The hint of a control longer than a line (#580) and the ` OFF ... ON ` text over the switches
  (#582): not fixed by the eight.
- The two screens of the transaction confirmation, which the comparison still reads as critical
  after #577: the device says one amount more than the simulator of the legacy lists (the change
  output on the page of the details, a line the legacy device draws too). Not a difference of the
  port; a question for the owner of the tool (#272).
- The five screens of `Receiving address` (cause `K-text-missing-wallet-address-receiving-df22ed`):
  an artifact of the legacy simulator's label registry (it keeps the text a label was made with),
  not a difference of the port.
- The 122 screens of the legacy's own (the firmware version of its environment, a traceback):
  a count of the campaign's report on #442, in no tree.
- The board's own panel where the framebuffer stands in for it.
