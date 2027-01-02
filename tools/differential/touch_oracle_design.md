# The legacy side of `touch_seq`: a design, not code

SPECTER-DIFF-FUZZ (specte-rs#442 c8249448863; amperstrand-ops#761), 2026-12-31. This note is
the whole of the sub-lane's increment: it settles HOW to build the legacy touch oracle from the
pinned sources, and it is committed as that and nothing more. No file of the increment
(`tools/differential/touch_boot.py`, `touch_oracle.py`, `test_touch_oracle.py`, the
`--legacy-touch` flag of `touch.py`) was authored, nothing was executed, nothing is proven. A
successor writes the code from this note; where the note says "guess", the first run on the HP
is the test.

What was read (read-only, `gh api`): specter-diy at fa39eb7 (the commit `spec/legacy/inventory.json`
names), its submodule f469-disco at ada1de2 (`usermods/udisplay_f469/lv_mpy_example.c`, the LVGL
binding generated for MicroPython), LVGL at dd100e5e (= 6.0.2, `lv_version.h`), the micropython
fork at 728f6335.

## 1. What the pinned sources establish

LVGL 6.0.2, button matrix (`src/lv_objx/lv_btnm.c`):
- `LV_SIGNAL_PRESSED` and `LV_SIGNAL_PRESSING` set `btn_id_pr` and `btn_id_act` to the button
  under the indev's point, or `LV_BTNM_BTN_NONE` (:725-736, :743-761). The indev re-searches the
  object under the point on every read while pressed (`lv_indev.c:683-724`): a finger that leaves
  a button matrix for anything else makes it `PRESS_LOST` (:727-731), and the object it lands on
  is `PRESSED` (:764).
- The `RELEASED` event the legacy callbacks act on is sent by the indev at lift to whatever
  object is under the finger at its last read (`lv_indev.c:854-876`), not by the button matrix.
  `lv_btnm_get_active_btn_text` reads `btn_id_act` (:482-490); `lv_btnm_set_pressed` sets
  `btn_id_pr` only (:280-294). Nothing in the binding sets `btn_id_act`. So a key cannot be
  delivered to the real callback with the real object: the callback must be given an object that
  answers `get_active_btn_text()` with the key — the seam `tools/legacy_sim/trace_sim.py` already
  uses (`_FakeBtn`, `_press_key` :596-612). The stand-in must also answer `get_btn_ctrl()` from
  the real button matrix: `RecoverMnemonicScreen.callback` returns on an INACTIVE key by that
  call (`src/gui/screens/mnemonic.py:323`), and `_FakeBtn.get_btn_ctrl` answers 0 (:644).
- The layout of the keys is `lv_btnm_set_map` (:165-250): `max_w = width - pad.left - pad.right`,
  rows split by `"\n"`, `btn_h = (max_h - (rows-1)*pad.inner) // rows - 1`, the last row to the
  bottom, `all_unit_w = max_w - (btns-1)*pad.inner`, `act_x = (units_before*all_unit_w)//units
  + i*pad.inner + pad.left`, `act_unit_w = (all_unit_w*w)//units - 1`, `act_y += btn_h +
  pad.inner + 1`. `get_button_from_point` adds the matrix's `x1,y1` and tests inclusive (:998-1021).
  Widths come from `ctrl_bits & 7` (:956); the binding's `get_btn_ctrl` answers a bool.
- `lv_indev_get_point` has no NULL guard (`lv_indev.c:234-243`): a `PRESSING` event sent without
  an indev reaches `feed_touch` (`src/gui/decorators.py:48-60`), `HintKeyboard.cb`
  (`src/gui/components/keyboard.py:27-36`) or `NewMnemonicScreen.on_word_click`
  (`mnemonic.py:105-116`) and dereferences NULL. Every keyboard callback acts on `RELEASED` only;
  `PRESSING` shows the magnifier hint and feeds the RNG. So: no `PRESSING` is ever delivered,
  and the mnemonic table and the 24-words switch are never dispatched (both read the indev point
  on `RELEASED`). A "move" updates which key is under the finger and sends nothing.
- A plain `lv.obj` with a parent is clickable, a screen is not (`lv_obj.c:198` vs `:281`); the
  text areas are clickable and move their cursor to the letter tapped (`lv_ta.c:110`, :1762).
  The oracle cannot reproduce the cursor (it is computed inside LVGL from the indev point): a
  point on a text area is a point on no control, and that is a documented gap.
- Password mode draws `'*'` (`lv_ta.c:673`, :1551-1565) while `lv_ta_get_text` returns the real
  text (:921-930). `trace_sim.snapshot` prints the real PIN of a password text area into
  `widgets[].text` (`trace_sim.py:303-309`): the oracle must redact it or the row carries a PIN.

The binding (`lv_mpy_example.c`): `lv.btnm` exposes `set_map`, `set_pressed`, `get_map_array`,
  `get_active_btn(_text)`, `get_btn_text`, `get_btn_ctrl` (:14262-14280); `lv.ta` exposes
  `get_text`, `get_label`, `get_pwd_mode` (:16399-16412); `lv.obj.get_event_cb` returns an opaque
  pointer (:6232-6237) — callbacks are taken from Python, as trace_sim does. `set_map` builds a
  C array of pointers into the MicroPython strings and keeps no reference to the list
  (:13832-13846): a map given as a local dies at the next GC, which is why trace_sim never reads
  a map back (:327-330) and pins the autocomplete map (:578-594).

MicroPython (728f6335): `sys.modules` is the live loaded-modules dict (`py/modsys.c:232`), so
  `sys.modules["main"] = <stand-in>` makes `import trace_sim` run its instrumentation and define
  its functions without booting the firmware (its last two lines are `import main;
  main.main(network=NETWORK)`, :902-903). A release build of the unix port is `-DNDEBUG`
  (`ports/unix/Makefile:37`): `assert(!map->is_fixed ...)` (`py/map.c:148`) is compiled out and
  a store into the ROM dict of a built-in module rehashes it into the heap — a guess, see §4.

## 2. `tools/differential/touch_boot.py` — inside the simulator

1. Path as trace_sim sets it (:51-66); `sys.path.append(<dir of argv[0]>/../legacy_sim)`;
   `sys.modules["main"] = _Boot()` whose `main(network)` is §3; `import trace_sim as ts`.
2. Around the construction of a screen, `lv.btnm` is swapped for a subclass (made with `exec`
   so its `__name__` stays `"btnm"`) that overrides `set_map` only: it records `(self, map)` and
   calls the real `set_map`. Every `lv.btnm(self)` of the legacy is recorded with the list it was
   given, kept alive. `HintKeyboard` keeps its base from class creation and is reached as `scr.kb`.
   If the store raises, the PIN pad is `unreachable` (its `btnm` is a local of `__init__`,
   `input.py:226-240`, and `get_child()` segfaults in this build, `trace_sim.py:21-22`).
3. `main(network)`: what `main.main` does before the Specter (`src/main.py:247-279`):
   `display.init(False)`, `platform.mount_sdram()`, `Host.SETTINGS_DIR`,
   `Specter.SETTINGS_DIR`, `KeyStore.path`, `BaseApp.TEMPDIR`; then `Screen.network = network`
   (what `SpecterGUI.set_network` does, `src/gui/specter.py:43-45`), `TouchGUI(ts.TraceGUI)`,
   `gui.start()` (`AsyncGUI.start` :99-103: styles and the update loop), the stand-in device of
   §3, a `USBHost` (`src/hosts/usb.py:26-32` `init`, `enable`, `start(device)`), and
   `asyncio.run(<a loop that sleeps>)` — the GUI's `tcp_loop` serves the commands.
4. `TouchGUI`: `_write` overridden to keep every `event == "screen"` dict in `self.said`;
   `_dispatch` handles `hello`, `show`, `touch`, `observe`, `geometry`, `reset`, then `super()`
   (trace_sim patched `identity` into `TraceGUI._dispatch`, :888-900). Each command writes its
   payload as one line `{"event":"obs","cmd":…}` before the ack that `_handle` writes.
5. Screens, the real classes with the arguments of their call sites:
   - `input.passphrase` → `InputScreen(title, note, suggestion)` with the defaults of
     `AsyncGUI.get_input` (`src/gui/async_gui.py:85-95`);
   - `wallet.rename` → `InputScreen(title="Enter new wallet name", note="", suggestion=<wallet
     name>, min_length=1, strip=True)` (`src/apps/wallets/manager.py:137-142`);
   - `storage.name` → `InputScreen(title, note, suggestion, min_length=1, strip=True)` with the
     defaults of `FlashKeyStore.get_input` (`src/keystore/flash.py:307-315`);
   - `wallet.name_input` → `InputScreen(title="Name your wallet", note="",
     suggestion=<name_suggestion>, min_length=1, strip=True)` (`src/apps/xpubs/xpubs.py:373-377`);
   - `pin.enter` / `pin.setup.choose` → `PinScreen(title=…, note=…, get_word=keystore.get_auth_word,
     subtitle=keystore.pin_subtitle[, with_cancel=False])` (`src/keystore/ram.py:302-333`);
   - `numeric.account` → `NumericScreen(current_val=str(app.account))` (`xpubs.py:93`);
     `numeric.bip85_index` → `NumericScreen(title="Enter derivation index", note="Default: 0")`
     (`src/apps/bip85.py:94`);
   - `derivation.input` → `DerivationScreen()` (`xpubs.py:88`);
   - `mnemonic.recover` → `RecoverMnemonicScreen(bip39.mnemonic_is_valid, bip39.find_candidates,
     fix_mnemonic)` (`src/specter.py:272-274`);
   - `mnemonic.new` → `NewMnemonicScreen(gen_mnemonic, bip39.WORDLIST, fix_mnemonic)`
     (`src/specter.py:266`). `gen_mnemonic` is random: the table cells of its raw snapshot are
     redacted before they leave the simulator (a generated mnemonic is kept redacted, 83c2e77).
6. The stand-in device, the pattern of `mp_oracle._DoorDevice` (:261-278): `RAMKeyStore` with
   `show_loader` set, `secret = bytes(range(32))` (the public test secret of
   `rust/model/src/tests/pin_words.rs:8-11`, so `get_auth_word` is the real code over a known
   secret), `set_mnemonic(<the spec's test_mnemonic.phrase>, "")` (what the port's `vector`
   wallet is, `VectorCrypto`, crypto.rs:637-700), the xpubs app `init`ed on it, and the unbound
   `Specter.process_host_request` / `maybe_import_mnemonic` (`src/specter.py:650-729`).
   `host_exception_handler` records instead of showing an alert.
7. Touch, the indev's path without the indev:
   - `down(x, y)`: hit-test the registered buttons (`ts._registered_buttons`, `ts._geom`), then
     the visible button matrices of the screen with the layout of §1, then the text areas. On a
     button: its callback with `LV_EVENT_PRESSED` (the `on_release` wrapper ignores it,
     `decorators.py:74-83`). On a key: nothing is sent; the key under the finger is remembered.
   - `move(x, y)`: the search again. Same matrix: the key under the finger is the new one. Another
     object: the old is lost, the new is pressed as above. Nothing is sent.
   - `up`: a button → `ts._press(scr, b)` (its callback with `RELEASED`, or `set_value`); a key →
     `ts._press_key(scr, index, name)` for the input, PIN, numeric and derivation pads (it keeps
     InputScreen's page in `_trace_extra` and pins the autocomplete map, :596-612), the recover
     keyboard's `scr.callback` with a stand-in whose `get_btn_ctrl` answers from the real
     `scr.kb`, and `scr.select_word` for the autocomplete bar. A key under no button (a gap)
     still gets the callback, which reads None and returns — as on the device.
   - The pointer reading of a step: `{"phase","x","y","tap"}` for a down, a move with a finger
     and a lift with a finger; `tap` is true when the lift delivered `RELEASED` to a button or a
     named key. None when nothing is on the panel. Not compared (§6): the port's `tap` means
     "no move since the press" (`rust/board/device/src/pointer.rs:24-26`), a different reading.
   - After every dispatch: `scr.waiting` false (the screen released, `screen.py:133-134`) → every
     later event is `{"unreachable": "the screen released at step N: the stand-in has no caller
     for its value"}` until a `reset`; on the recover screen a "Back" that released nothing built
     its exit modal (`mnemonic.py:346-386`), which the snapshot cannot see and the oracle cannot
     tap: blocked the same way.
8. `observe`: `ts.snapshot(scr)` minus nothing but two redactions (the password text area's
   `text`, the generated table's `cells`), with `seq`; `widgets` shaped as `touch_seq.rs`
   (`widgets_of` :179-193): `template` (the `show` command carries it: `states[s].screen` of
   `rust/model/spec.json`), `buttons` `[{"text","enabled"}]` from the registered buttons
   (`ts._button_text`, `get_state() & INA`), `keys` sorted and deduplicated from
   `ts._keyboard_keys`, `areas` from the `lv.ta` attributes of the screen: `masked` =
   `get_pwd_mode()`, `len` = characters of `get_text()`, `print` = FNV-1a 64 of the text shown
   (`'*' * len` when masked, the real text otherwise), computed as `touch_seq.rs:169-176` does
   with `'{:016x}'.format(h)`; `said` = the screen events kept since the last observe.
9. `geometry`: `[x, y, w, h, name]` by kind — the buttons from `ts._geom`, the keys from the
   layout of §1 over the recorded map (the PIN pad's order included: said apart, never compared),
   the areas with `masked`.
10. `reset`: a fresh screen of the mode through `gui.load_screen`, `gc.collect()` before.

## 3. `tools/differential/touch_oracle.py` — the host

- `class LegacyTouch(orchestrator.Side)`: `start()` sets `legacy_sim.TRACE_SIM` to
  `touch_boot.py` (a module attribute `LegacySim.start` reads at call time, `legacy_sim.py:56`,
  :404-441; never edited), `SPECTER_TOUCH_PHRASE` from `rust/model/spec.json`, and starts
  `LegacySim(legacy_root=…)`. No binary or no root: `ask` answers
  `{"unreachable": "oracle-gap: …"}` and nothing starts; a start that fails (port 8787 taken)
  the same. `stop()` restores both and stops the simulator.
- `ask(case)`: `hello` asked of the simulator (`{"touch_seq": true, "seam": "trace_sim TraceGUI +
  LVGL PRESSED/RELEASED"}`); `touch_seq` → `run(mode, events, boot)`:
  `show` → step 0 and the boot geometry; then event by event: `down`/`move` by name resolved on
  the geometry asked of the simulator just before, with `point_in` of `touch_seq.rs:122-141`
  (corners as the port takes them: `tr` is `(w, 0)`, one pixel outside), a name the screen does
  not hold is `unresolved` and no reading is made; `up` → phase `up`; `poll` → `observe`; `clock`
  → `observe` and the answer says `"clock": "not injectable in the legacy simulator"`;
  `console` → the line on the GUI channel as the legacy console sends it (a bare value is a
  `set`, `tcp_gui.py:198-210`); `host` → `sim.usb.query(line, before_response=…)`, the callback
  waiting (≤ 5 s) for a popup, keeping it in the step and pressing its confirming button as
  `mp_oracle._confirm` does (:224-225); `reset` → `reset`. The answer:
  `{"v":1, "events", "geometry", "trace", "clock", "released_at"}` in the shape of the port's,
  or `{"unreachable": …, "at_step": N, "trace": […]}`.
- `compare(port, legacy)` → `(verdict, divergence)`: `oracle-gap` when the legacy answered
  unreachable; else the two traces walked in step by step over `normalise`, a legacy step that is
  unreachable ends the walk, `corpus.divergence_of` on each pair, `value-mismatch` with the
  first path, else `parity` when the walk covered both traces, `oracle-gap` when the legacy
  stopped early.
- `normalise(answer)`: per step the event as taken (without the coordinates a name resolved to),
  the screen event reduced to `event`, `screen`, `popup`, `labels` and `buttons` as
  `(text, key)`; the widgets with a masked area's `print` dropped; `said` as the screen events
  of the step, the one the observe itself asks for left out on the port. `title`, `note`,
  `message`, `template`, `seq`, `network`, the raw `widgets` and `pointer` are not compared.

## 4. Open questions and guesses (nothing below was run)

- The swap of `lv.btnm` (§2.2) rests on a store into a ROM dict rehashing it (release builds are
  `-DNDEBUG`; the assert of `map.c:148` is compiled out). If it raises, the PIN pad has no
  names: `pin.enter` and `pin.setup.choose` are `oracle-gap`, the rest stands.
- Which strings the binding's map pointers reach after a GC is not settled here (§1): the
  recorded list keeps a map alive for every `lv.btnm(self)`; the recover keyboard's map is a
  local literal (`mnemonic.py:187-223`) whose "Back" and "Done" are concatenations. The oracle
  never reads a map back, so it does not depend on it; the simulator's own redraw might.
- The words against phishing: the stand-in keystore has a secret, the port's `touch_seq` boots
  with none (`AbsentKeyStore`: no words row, `rust/model/src/lib.rs:1689-1697`). Every `pin.*`
  step with a digit typed diverges on that label until the port's driver opens a keystore with
  the same secret or the lane accepts the difference.
- The mask glyph: the port draws `●` (`spec/theme.json` `text_areas.pin.mask`), LVGL 6.0.2
  draws `*`. Dropped from the comparison (§3), said here.
- A tap on a text area moves the legacy's cursor and the oracle's nothing (§1): a case that taps
  a text area and then deletes may diverge for that reason — not a finding.
- `seq` is a counter of the carrier on both sides and is not compared; `corpus.entry_of`
  computes its signature from the raw answers (`corpus.py:270`), which differ at `geometry`
  before any trace: the row carries `divergence` for a later corpus change, out of this scope.
- The real device's caller is absent: after a `Done`/`Back`/`Next` the port's model moves to
  another screen and the stand-in releases; the walk ends there (`oracle-gap`), and resumes
  only after a `reset`. The comparable part of a case is its prefix before the first release.
- `wallet.rename`, `wallet.name_input`, `storage.name` take `suggestion=""` (the port's
  default variables hold no name); `numeric.account` takes the xpubs app's `account` (0).
- A `host` request whose popup waits for the device's own confirmation hangs on the port's side
  of the stand-in: bounded by the 5 s wait and then `unreachable`.

## 5. What the HP job runs (never run here)

    (cd rust/board && CARGO_TARGET_DIR=../../build/cargo-target cargo build --target x86_64-unknown-linux-gnu -p specte-device --example touch_seq)
    python3 tools/differential/test_touch_oracle.py -v                      # stdlib only, no simulator
    SPECTER_LEGACY_ROOT=<the tree at fa39eb7 with bin/micropython_unix> python3 tools/differential/test_touch_oracle.py -v   # + the class that boots the simulator and asks `hello`
    python3 tools/differential/touch.py probe --mode pin.enter
    python3 tools/differential/touch.py generate --seed 2026-12-31 --cases 20 --modes pin.enter,input.passphrase --out cases.jsonl
    tools/netns-exec python3 tools/differential/touch.py check --cases-file cases.jsonl --legacy-touch --out rows.jsonl   # port 8787 must be free
    python3 tools/differential/corpus.py summary --store <dir>              # after `add --rows rows.jsonl`

Everything is NOT_RUN. Proven: nothing. The row of a case is parity only where both sides
answered the same normalised observation at every step; `oracle-gap` is never parity.
