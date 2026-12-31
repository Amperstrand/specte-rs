# The 74 divergences of toracle-5/6/7, classified (SPECTER-DIFF-FUZZ, specte-rs#442; ops #761)

Sources: `toracle-6.console.log` (every finding by mode and path), `toracle-7.console.log` and
`findings/toracle-7/*.jsonl` (each class's first case minimized with `touch.py shrink --legacy-touch
--keep-path`: a fresh boot of both sides per trial, the legacy asked every time), the rows the job
brought back (`findings-rows.jsonl.gz`, in the console's base64 tarball). Legacy citations are to
the pinned tree fa39eb7 (`legacy-src/` = `git show fa39eb7:…`, verified file by file).

The three classes: **(a)** world difference - `known` with a cited legacy line; **(b)** port
defect candidate - a finding, minimized; **(c)** tier or oracle defect - the comparison itself was
wrong: fixed, re-run (toracle-8), re-classified below.

## One line per (mode, step, path) class

| class (mode, place) | rows | class | evidence |
|---|---|---|---|
| derivation.input (17), numeric.account (16), pin.enter (13), pin.setup.choose (12): `trace.<lift>.widgets.areas.0.len`, port `0`, legacy `1` | **58** | **(c) tier defect** | At every such lift the port's own reading says `pointer: {phase: up, tap: false}` and `said: []` (toracle-7 rows): `Session::touch` makes the lift no tap because the press was not ready - `down_on = ready.then_some(screen_no)`, `ready = !finger_unread && settled()` (`rust/board/device/src/session/touch.rs:116-127`); `finger_unread` is set by every screen shown (`session/panel.rs:87-93`) and cleared only by a reading that finds no finger (`touch.rs:101-103`). The driver's own observation is that screen shown: it asks the console `{"cmd":"screen"}` at every step without a finger (`rust/board/device/examples/touch_seq.rs:229-237`), a successful console command "comes to" its screen (`session/protocol.rs` `run` → `answered` → `session/step.rs:50-57` → `shown`), and no reading follows before the next press. Measured over the 104 cases: **the port tapped 3 times in 261 lifts, the legacy oracle 134 in 193.** The legacy types at the lift (`RELEASED` → `ta.add_text`, `src/gui/screens/input.py` NumericScreen.cb, PinScreen.cb :288-301) because LVGL's indev reads the panel every period and finds it empty between touches. Not the port's screen behaviour: the board's loop reads the panel empty right after it draws (`panel.rs:87-93` says so), which the driver never did. Fix (83e434a, outside this package's list, one empty reading after the query): re-run toracle-8. |
| numeric.account `trace.7.screen.screen`, derivation.input `trace.12.screen.screen`: port `null`, legacy the class | **2** | **(c) tier defect** | A finger held over a `reset`: the driver kept `finger_down` (touch_seq.rs:271-278) although the booted device's pointer is new, so it never queried the new screen and `screen` stayed `null` (the port's `screen` is the console's last answer). The legacy builds its record from the live screen. Fix (83e434a): `finger_down = false` on reset; and the comparison no longer judges a class the console never answered (said, not compared). |
| mnemonic.recover `trace.0.widgets.buttons.Done`: port `true`, legacy `false` | **14** | **(b) port defect candidate** | The legacy makes `Done` - and `Next word` - INACTIVE at construction while a checker and a lookup are given, until the phrase is valid: `src/gui/screens/mnemonic.py:226-231` (`self.kb.set_btn_ctrl(self.BTN_DONE, lv.btnm.CTRL.INACTIVE)`), cleared in `check_buttons` (:290-292) once the mnemonic checks; the callback relies on it ("if user was able to click this button then mnemonic is correct", :342). The port's `widgets.buttons` say `Done: enabled true` on an empty phrase (its `Next word` too). **Minimized (toracle-7): the empty sequence** - the boot alone, `shrunk: true, tried 2`, `findings/toracle-7/mnemonic_recover_trace_0_widgets_buttons_Done.jsonl`. |

Sum: 58 + 2 + 14 = 74. **(a) 0, (b) 14, (c) 60.**

## Why none of the 74 is (a)

The world differences the design note names never reach a verdict: the mask glyph and the
anti-phishing words are left out by `normalise` with their citations, a screen that released and
the recovery exit modal are gaps, and the layout differences - LVGL's `lv_btnm_set_map`
(`lv_btnm.c:165-250`, printed in `toracle-2.console.log`) against the port's fixed columns, and
the port's corner convention (`tr` one pixel outside) - are gaps by the compare's layout rule.
`known_divergences.json` holds no `touch_seq` entry therefore; the mechanism is there and tested
(`touch_oracle.claimed`, `TestLedger`): an entry claims by kind, verdict, mode, a place or a place
pattern, an absent side, and only with a `reference`.

## The 25 gaps of toracle-5/6, for completeness

| what the rows say | rows | class | evidence |
|---|---|---|---|
| a control one side holds by that name and the other does not | 16 | (c) oracle defect | the port's `geometry` names `Back`, `Done`, `Next` without the glyph; the legacy's map and caption carry it (`input.py:59-61`, `input.py:269-270`): the oracle marked the event unresolved. Fixed (83e434a): `resolve_point` finds the glyphed control by the plain name; `normalise` compares plain names. |
| the point of the port's control lies on another / on no control of the legacy; a raw point taps on one side alone | 7 | (a) layout | the port splits a keypad in fixed columns where `lv_btnm_set_map` recovers the rounding at every key when the inner padding is nought (`lv_btnm.c:60-71`); a corner as the port takes it (`tr` = `(w, 0)`) is one pixel outside the legacy's key. Named by the layout rule, not a finding. |
| the stand-in released (a Done/Next the port's model moves on from) | 2 | (a) by design | the stand-in has no caller for the value (`src/gui/screens/screen.py:53-57` `result()` returns): the prefix is compared. |
| the exit modal of the recovery screen | 1 | (a) | `mnemonic.py:346-386`: a modal the snapshot cannot see and the oracle cannot tap. |

## Robot regression candidates (`robot_regress.py` on `qual/specter-diff-fuzz-robot-20261231`)

The minimized (b) finding is written in the generator's `touch.py shrink output` shape under
`findings/` (the inner row: `id`, `kind: touch_seq`, `mode`, `case`, `port`, `verdict
value-mismatch`, `divergence`, `invariants: []`). What its mapping can and cannot express:

- **Cannot, today**: the finding is at step 0 - the shrunk sequence has no tap, and `map_touch`
  refuses it ("the sequence has no tap on a named key or button"); the difference is a control's
  `enabled` flag, and the story schema's `expect` carries `screen` and `title` only
  (`robot_regress.md`, "Limits hit"). The schema would need an expectation on a control's state
  before any action (`expect: {controls: {Done: enabled}}`, or `enabled: false` beside `label`).
- **Can, once its tests pass**: a tap on `Done` at the boot of `mnemonic.recover` - `click` on the
  glyphed label with `expect: {screen: mnemonic_recover, title: Enter your recovery phrase}` -
  is a story the schema holds; whether it is a *candidate* depends on toracle-8: with taps
  landing, the port's answer to that click (does it leave the screen on an empty phrase where the
  legacy's INACTIVE key ignores it?) is the finding it would state.
- **Cannot**: the (c) classes carry no invariant and, once the driver reads the panel, no
  divergence; nothing of them is a candidate.

## Re-classified after the fixes (toracle-8, tree 83e434a; console, receipt, `findings/toracle-8/`)

The driver reads the panel empty after its query and drops the finger on a reset; the oracle
resolves plain names. **The port now taps 174 of 219 lifts (it tapped 3 of 261).** 104 cases:
parity 6, oracle-gap 28, value-mismatch 69, invariant:delete-grows 1.

| class (mode, place) | rows | class | evidence |
|---|---|---|---|
| derivation.input 16, numeric.account 13, pin.enter 12, pin.setup.choose 12: `trace.<lift>.said.0`, port `["<Screen>", false]`, legacy absent | **53** | **(a) world difference** | After a tap the port's console answers with the screen it changed (`rust/board/device/src/session.rs:54-55`: "answered with the same lines, so a console log reads the same whether the harness or a finger acted"); the legacy's wire never does: its GUI channel writes a class name at load and popup only (`src/gui/tcp_gui.py:36-52`), the trace stand-in emits at load, popup, close and the `screen` command only (`tools/legacy_sim/trace_sim.py:668-699`), and its callbacks change the widgets in LVGL alone (`src/gui/screens/input.py:288-301`). Minimized (toracle-8): `[poll, clock 1.5 s, down "8" centre, up]` - the areas agree (both `len 1`); only the wire differs. Recorded through the compare's named list with these citations (`PORT_SAYS_NOTE`, 31c00e9: a re-tell of the screen a step already holds is not compared; a popup's event is) - the walk had stopped at the first tap of every case. Re-measure: toracle-9 (queued). |
| numeric.account 2 (toracle-8 rows `touch-2026-12-31-0017`, `-0033`): `trace.<lift>.widgets.areas.0.len`, port `0`, legacy `1` | **2** | **(a) world difference, by the firmware's design** | The finger moved from one key to another between the press and the lift (`down, move, up`: the port's pointer phases). The port's lift is no tap - a move of `MOVE_PX` = 8 ends a tap (`rust/board/device/src/pointer.rs:24-26, :112`, "what the loop of the firmware takes, `MOVE_THRESHOLD_PX`"); LVGL keeps `btn_id_act` on the key under the point while pressed (`lvgl_lv_btnm.c:743-761`) and sends `RELEASED` at the lift to the object under the last point (`lvgl_lv_indev.c:854-876`), so the legacy types the key under the lift (`PinScreen.cb`/`NumericScreen.cb` read `get_active_btn_text()`). Deliberate on the port's side (a slide is not a tap); whether the ledger accepts it is the owner's call - no entry claims it yet, so it stays a finding until then. |
| mnemonic.recover `trace.0.widgets.buttons.Done` | **14** | **(b) port defect candidate** | as above; unchanged by the fixes. |
| pin.enter `touch-2026-12-31-0000` (the PIN case of that id): the port's own `invariant:delete-grows` | **1** | **(c) tier defect** | The press was named for the delete key at its corner `tr`: by the port's own convention that point is one pixel outside the key (`touch_seq.rs:126-141`, `tr` = `(w, 0)`) and lay on the neighbouring digit, which the port typed (`ack digits`, `len 0 → 1`) - correctly. The invariant `delete-grows` (`touch.py:288-294`) judges the NAME of the press, not where its point landed: it must not apply when the port routed the tap as a digit (a `digits` ack). Not fixed here: outside the legacy-touch package; the row is not a finding of the port. |

After toracle-8: **(a) 55, (b) 14, (c) 1** of the 70. Not classified: nothing of the 104; toracle-9
(re-measure with the re-tell excluded) was still queued at the close of this leg.
