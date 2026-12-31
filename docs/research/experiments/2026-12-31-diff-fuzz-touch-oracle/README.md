# The legacy touch oracle, measured (SPECTER-DIFF-FUZZ, specte-rs#442; amperstrand-ops#761)

2026-12-31. The fix-forward of `tools/differential/touch_oracle.py` + `touch_boot.py` (the legacy
side of `touch_seq`) from "first run" to "measured". Every job ran on the HP inside the lane's VM
(image golden-specte-diff-fuzz, oracle fa39eb7 / micropython_unix 1b6b06e0…, binary MATCH, 0
egress decisions); the consoles and receipts here are what the jobs printed. The job names are
the HP's (`toracle-N`), so the files are too.

## The cause of round 1 (HP job touch-oracle-1: every `show` "sent no payload")

`touch_oracle_design.md`'s guess aside, the entry script tested a coroutine object by its type
name - `type(payload).__name__ == "coroutine"` - and this MicroPython (3.4.0, the fork at the
pin) calls it a **`generator`** (measured, `toracle-2.console.log`: `type(f()).__name__ =
generator`). So `show` was never awaited, the envelope write on the generator raised, and
`_handle` answered a bare `ack {ok: false}`; the host's `_cmd` had already consumed that ack and
read the silence as a ten-second timeout - with the simulator's stderr living only in the VM.
Fixed: `show`/`reset` are awaited by NAME (`ASYNC`), everything that can fail is inside the try
(a failure is a payload carrying `unreachable`, never a bare ack), and every gap now says what
the simulator printed (`LegacyTouch.sim_tail`: its own temp log when none was given).

Two more defects of the same family were found by the parallel commit on this branch (3cf4674,
reconciled here, never overwritten): the envelope `{"event": "obs"}` overwrote each step's own
`event`, and `TraceGUI._write` could drop bytes on a non-blocking socket. That commit placed
`_tail_of` inside the `LegacyTouch` class (an `IndentationError` at import) and scrubbed `hello`
down to `{}` so the oracle could not start (`toracle-4`); both are corrected in the branch.

## The rounds

| job | tree | what it measured | result |
|---|---|---|---|
| touch-oracle-1 | 55e3cfd | the author's first run | 36 tests: 8 failures, 1 error; 70/70 `oracle-gap` in 709 s (all timeouts); receipt crashed |
| toracle-2 | f627c6a | the diagnostic job (`diag_oracle.sh`): the entry script alone boots and listens on 8787 (killed at 30 s while serving, nothing on stderr); the coroutine is a `generator`; raw acks; `show` answers with the fix; the PIN pad **verifies** at boot (nine one-byte draws, 11 keys) | 37 tests: 2 failures (a sort order; the lift that releases was not observed in full) |
| toracle-3 | ba889232 | the full job on the pre-rebase tree | 38 tests: 1 failure; `check` crashed in `compare` (traceback cut; fixed by keying a world note by its JSON) |
| toracle-4 | 02cfb79 | the reconciled tree | the oracle did not start (`hello` scrubbed to `{}`): every case a gap, said with the simulator's tail - the gap mechanism works |
| toracle-5 | f66f86f | **the tests pass; the check compares** | **38 tests OK** (the simulator class included); 104 cases (70 over input.passphrase, numeric.account, derivation.input, mnemonic.recover + 34 over pin.enter, pin.setup.choose): **parity 5, value-mismatch 74, oracle-gap 25**; 212 s (2.0 s a case; round 1 was 10.1 s a case); PIN pad verified. The job's receipt died on a `None` key (`toracle-5.console.log` carries the console, no receipt) |
| toracle-6 | bf41d7a | the receipt fixed; every finding said in the console by mode and place | queued behind another sub-lane's VM (`pins-6`) when this leg closed; its console lands in `/scratch/761/logs/toracle-6.log` and `receipt.py` reads it with the markers above - the 74 findings' places are NOT yet read |

## What toracle-5's gaps are (from its console)

- the stand-in released (a `Done`/`Next` on numeric.account, derivation.input, pin.setup.choose):
  the prefix before the release is compared, the rest is unreachable - by design;
- the exit modal of the recovery screen (`Back` with words typed): the oracle cannot tap it;
- `mnemonic.recover`: `touch: ValueError: Invalid recovery phrase` raised inside the legacy's own
  callback (`RecoverMnemonicScreen.callback` on a partial phrase) - the oracle cannot judge it;
- "a difference after a layout note" (23 rows): the port's fixed-column keypad against
  LVGL's `lv_btnm_set_map` (confirmed from the pinned `lv_btnm.c:165-250`, printed in
  `toracle-2.console.log`: the previous key's `x2` as `x1` when the inner padding is nought).

## What the findings are

One class is known from the sources before the run: `mnemonic.recover` at step 0 - the legacy
sets `Next word` and `Done` INACTIVE at construction (`mnemonic.py:226-231`) until the phrase is
valid, the port's `widgets.buttons` say them `enabled: true` on an empty phrase
(`trace.0.widgets.buttons.Done`); the comparison sees it since the port's plainly named `Done`
is matched to the legacy's `\uf00c Done`. The places of all 74 are what toracle-6 prints
(`TOUCH-ORACLE-DETAIL: finding:` lines, by mode and path, the first ones whole) and what its
receipt's `touch.divergences` holds: not read at the close of this leg.

## Not covered

- The host requests on the stand-in raise `HostError` in the simulator (`Invalid path: ""`,
  `Can't find matching app`) - recorded, the step is a world note, not a comparison of answers.
- `wallet.rename`, `wallet.name_input`, `storage.name`, `mnemonic.new`: shown and observed by the
  tests, not generated into cases (the job's four modes are the brief's).
- The anti-phishing words (the stand-in keystore has a secret, the port boots with none) are
  named, never compared. The clock is not injectable in the simulator.
- A tap on a text area moves the legacy's cursor and the oracle's nothing.
- No entry of `known_divergences.json` claims a touch divergence: every `value-mismatch` is a
  finding until the ledger says otherwise (an owner's decision, not this lane's).
