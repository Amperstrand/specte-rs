# Model exploration: generated stories, their coverage, what they reveal

Experiment 2 of the generative-migration program (see `docs/windows/2026-12-06-unattended.md`),
after `2026-12-06-transition-identity.md` (E1).
Run 2026-12-06 20:20 to 22:35 UTC on ai-legion, worktree branch `research/generative-migration`
at `76d2683` (same spec as `main`). Uncommitted, all new files:

- `tools/specgen/explore.py` (the explorer), one test file `rust/model/tests/generated_divergences.rs`,
  the generated tier `spec/stories/generated.json` and its suite `tests/robot/generated/generated.robot`.
- Nothing under `tools/*.py` (judging files), `python/specter_harness/`, `spec/flows`, `spec/menus`,
  `spec/screens` or `rust/model/src` was changed. The only change outside new files is
  `rust/model/spec.json`, which `tools/compile_spec.py` regenerates.

## Question

E1 says 79 live, simulator-only rows are never fired by the 114 committed stories. How many of
them can any story reach at all, what does a machine-written story for them look like, and what
happens when the generated stories are replayed on the other implementations (Rust model, legacy
firmware simulator) with expectations that come from the Python model?

## Method

1. **Explorer.** From a starting setup, the explorer runs the unmodified Python interpreter
   (`SpecModel`) and applies, on every screen, everything a user can do there in story vocabulary:
   every button (also disabled ones), PIN 1234 and 9999, one text per input screen, the test
   mnemonic, key rows, digits, and the host requests of the committed stories plus three more.
   It is a cheapest-first search: every action costs one, the row a path selects first is
   recorded with that path.
2. **Abstraction.** Two screens are the same for the search when state, navigation stack (top and
   length up to 3), wallets, host-flow context and the truth value of all 57 guard atoms of the
   spec agree (every comparison, bare variable and flag node of every compiled guard, plus
   `pin == "1234"`, `pin == "9999"`). Variables no guard reads are ignored.
3. **Stop rule.** The search stops when no new row has appeared for 6 levels of cost.
4. **Roots.** The three committed setups lead to the same first screen (a fresh device), so they
   are one root. It is explored twice: once restricted to what the legacy harness can replay
   (no network switch, no typing on the recovery screen, no reboot or wipe confirmation, no click
   on a button the screen does not show, onboarding by recovering the test mnemonic), once with
   everything the model accepts. Three more roots start from an initialised device (`device`:
   PIN set, no key; `last-attempt`: one PIN attempt left; `new-pin-warning`: three left, no key).
5. **Stories.** The first paths form a trie; one story walks a branch, returns to the branching
   screen with the clicks the model shows (breadth first over the buttons), and takes the next
   branch. A new story starts when no click path leads back (a host request changed the device,
   a reboot ended the flow). Every step carries the model's expectations (screen template, title,
   buttons; the text of prompts and alerts; the answer of a host request). The three commands
   the tables answer without a screen (`fingerprint`, `xpub`, `listwallets`) fire no row, so the
   search keeps their first path under a key of its own. Tags: none more = replayable on the firmware;
   `model-only` (uses `backup`, which the firmware does not understand, or types on the recovery
   screen); `spec-only` (needs an initialised device, which the legacy simulator never is).
6. **Oracles.** (a) `tools/validate_spec.py` and `tools/coverage.py` over all 323 stories.
   (b) The Rust model: a new integration test replays every generated story and reports every
   step whose expectation differs (the existing `stories.rs` stops a story at its first
   difference). (c) The legacy firmware (`legacy_sim`, MicroPython build of `specter-diy`
   `8eab8c3`) through the generated Robot suite for the 37 firmware-replayable stories.

Reproduce (about 10 minutes):

```
cp build/specgen/rust-tests/*.rs rust/model/tests/   # the two Rust tests are kept out of the tree at close-out
.venv/bin/python tools/specgen/explore.py --cache build/specgen/explore-cache.json \
    --stories spec/stories/generated.json --json build/specgen/explore.json   # 113 s + 17 s
.venv/bin/python tools/validate_spec.py && .venv/bin/python tools/coverage.py
.venv/bin/python tools/gen_robot.py && .venv/bin/python tools/compile_spec.py
(cd rust/model && cargo test -q --offline --test generated_divergences)       # writes build/specgen/rust-divergences.txt
env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec .venv/bin/robot --pythonpath python \
    --log NONE --report NONE --outputdir build/robot-legacy-generated --variable SPECTER_TARGET:legacy_sim \
    --include generated --exclude spec-only --exclude model-only tests/robot/generated/generated.robot
```

## Result

### Coverage inside the model

| | committed stories (114) | + generated stories (209) |
|---|---|---|
| rows fired, all (`coverage.py`) | 113 / 259 | 175 / 259 |
| keys `(from, do, arg)` counted as simulator-testable | 97 / 171 = 56.7 % | 149 / 171 = 87.1 % |
| live simulator rows (E1 definition) | 101 / 180 | 164 / 180 |
| screens seen | 71 / 105 | 86 / 106 |
| host commands exercised | 8 / 18 | 9 / 18 |
| `validate_spec.py` | 0 errors, 0 / 114 fail | 0 errors, 0 / 323 fail |

- The exploration reaches **189 of 259 rows**. Every reached row is live by the static analysis;
  **16 live rows no path reaches** (next section); every row a committed story fires is reached.
- **63 reached simulator rows are fired by no committed story.** Examples with their first path:
  the wipe after the last PIN attempt (`core:10`, `core:12`: 9999, OK), the mnemonic exit dialog
  and both of its answers (`core:25` to `core:27`: Enter recovery phrase, type, Back), the
  passphrase screen (`keys:53` to `keys:55`), Cancel on the recovery-phrase warning (`keys:56`),
  every key-storage row (`keys:54` to `keys:70`: Save key, Load key, Delete key with their
  alerts), the xpub export formats (`keys:22` to `keys:32`), the BIP-85 numeric screens and
  "Use now" (`keys:41` to `keys:53`), wallet rename Done and Back (`wallets:24`, `wallets:25`),
  Delete wallet Cancel (`wallets:26`), Export wallet descriptor (`wallets:21`), the `backup`
  prompt (`host:22`, `host:23`), reboot and wipe Confirm (`keys:96`, `keys:98`).
- Per story class: the 37 firmware-replayable stories fire 173 rows (148 of the 180 live
  simulator rows), the 42 model-only 181 (156), the 130 spec-only 188 (163). The initialised
  roots reach the main menu in one step instead of five, so their stories are short.
- 209 stories, 2257 steps (mean 10.8, longest 52): click 1688, pin 338, key 85, host 78,
  mnemonic 40, text 28. 188 steps carry the text of a prompt or an alert, 15 the answer of a
  command without a screen.

### 16 live rows no path reaches, and why

| rows | why |
|---|---|
| `host:18`, `host:19` (setlabel Confirm/Cancel), `host:20`, `host:21` (slip77) | the interpreter answers these prompts in its own code and never looks at the table; for slip77 it answers `success` to Cancel as well |
| `keys:10` (`numeric.account` digits) | the `digits` action of the story vocabulary bypasses the table (`SpecModel.act`) |
| `wallets:32`, `wallets:34` to `wallets:38`, `wallets:41` | the signing pipeline prompts (non-default sighash, already signed, unknown wallet): the interpreter's `sign` knows one PSBT shape and one wallet; the alert's Close row is never asked |
| `wallets:30`, `wallets:31` | `wallet.confirm` without the host-request flag: the interpreter only enters this screen with the flag set, so the two flag rows always win |
| `wallets:6` (click on the wallet title) | the row matches the literal label `title` only; no keyword produces that click |
| `core:20` (`mnemonic.new` "toggle") | a click row for a key that is no button; the model accepts the literal click, the device has nothing to press |

These rows count as simulator-testable in `coverage.py`. They are dead by construction of the
harness, not by an untested path.

### Dead ends (20 distinct): buttons the model shows that refuse the click

- "Next" key on the four PIN screens, "fix" and "Next word" and Done-while-invalid on the
  recovery screen, "Toggle transcribe" on the mnemonic QR: rendered, no row.
- Prev arrow on the wallet address screen at index 0: rendered enabled, its row is guarded by
  `index > 0`.
- OK on `alert.settings_confirm_error` and `alert.qr_settings_confirm_error`: the only row is
  guarded by `not mnemonic_loaded`, so with a loaded key the alert cannot be left (spec defect).
- File lists (`storage.select_file`): the model lists wallets as files; clicking them has no row.
- `dyn.error`: the dynamic error alert has a Back button and no row to leave it.

### Rust model against the Python model (209 generated stories)

The 114 committed stories pass in both. Of the generated ones, **26 stories differ: 10 refused
actions, 72 differing expectations**, from four causes:

| # | cause | evidence | side |
|---|---|---|---|
| R1 | **27 variables have a default only in the Python harness.** `DEFAULT_VARS` in `specter_harness/spec.py` has 45 entries; the compiled spec (`tools/compile_spec.py`, `default_variables`) has 18. Unset in Rust, a string is not the empty string: `recover_text != ''` is true on an untouched recovery screen (Rust shows the leave dialog; Python and the firmware go straight back: `gen.034` steps 2 and 3 pass on the firmware), and Done on the rename screen with nothing typed renames the wallet to the empty string (Rust lists it as a nameless button); the alert "Mnemonic is saved!" keeps `{{first word}}.txt` | exit dialog `gen.037`, `gen.079`, `gen.178`; nameless wallet `gen.005`, `gen.044`, `gen.088`, `gen.127`, `gen.197`; alert text `gen.022`, `gen.061`, `gen.106`, `gen.144`, `gen.175` | Rust and Python (the spec defines no initial value) |
| R2 | a mnemonic sent over USB from the main menu: Rust tries to tap Confirm on the main menu and refuses | `gen.002`, `gen.041`, `gen.085`, `gen.124`, `gen.179`, `gen.180`, `gen.181` | Rust |
| R3 | the `error` target: Python titles the alert with the row's `error` text before the colon (`Keystore error`), Rust always `Error!` (`lib.rs`, the `target == "error"` branch) | `gen.171` | Rust (the firmware shows the exception name) |
| R4 | addwallet of a foreign wallet, Confirm: Python returns the last screen of the flow (the wallet prompt), Rust and the firmware the first (the warning) | `gen.029`, `gen.068`, `gen.113`, `gen.151`, `gen.204`; the firmware agrees with Rust (`gen.029`) | Python |

### Firmware simulator against the model (37 firmware-replayable stories, 6.5 min)

**20 pass, 17 fail**, in nine classes. With the onboarding done by recovering the test mnemonic,
the wallet-level host flows agree with the firmware: `sign` reaches the transaction screen on
the right wallet; `addwallet Legacy` shows the wallet prompt.

| # | class | stories | what differs | side |
|---|---|---|---|---|
| F1 | placeholders shown literally | `gen.012` (alert text `{{Mnemonic\|Data}} is saved as`; firmware: `Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-0.txt`), `gen.015`, `gen.016`, `gen.017` (title `{{Derived private key\|…}}`; firmware: `Derived 32-byte entropy`, `Derived private key`), `gen.019` (alert text `Name: {{name}}`; firmware `Name: abandon`), `gen.030`, `gen.031` (title `{{inputs summary}}`; firmware: `Inputs:\n0.98999026 tBTC\nfrom "Default"`); later in `gen.006`: `{{recommended script}}` as a button, where the firmware lists four wallet types | 7 | model |
| F2 | a second Back from the wallet list shows the list again | `gen.005` s14: model wallet list, firmware main menu | 1 | spec (D1) |
| F3 | one OK too many after the mnemonic is saved | `gen.022` s17: model shows the export screen again, firmware the Settings menu | 1 | spec (D2) |
| F4 | Cancel on "First enter your old PIN code" | `gen.038` s4: model back to Device settings, firmware to the top menu. Source: `src/specter.py` `update_devsettings`, after `await self.keystore.change_pin()` comes `return` | 1 | spec (D3) |
| F5 | a wrong old PIN, then OK on the error alert | `gen.037` s7: model lock screen, firmware onboarding menu (the failed unlock ends the settings flow) | 1 | spec (same `return`) |
| F6 | Back on the recovery screen after a word was typed | `gen.035`, `gen.036`: model the leave dialog, firmware stays on the screen (the first Back closes the keyboard) | 2 | spec / harness |
| F7 | the file list | `gen.020`: model lists the wallets as files, firmware only Cancel | 1 | model |
| F8 | addwallet of a foreign wallet, Confirm | `gen.029`: first popup is the warning (R4) | 1 | Python |
| F9 | the text of a save alert stops before the file name | `gen.006` s11: model `Extended public key is saved to the file:\n\n`, firmware the same with `73c5da0a-84h-1h-0h.txt`; `gen.008` s9: `File was successfully saved under:\n\n`, firmware with `specter-diy-73c5da0a-0-0.txt` | 2 | model |

Four more come from three earlier runs of the same kind (34 to 37 stories each, before the
explorer excluded them from the firmware-replayable class): the simulator process ends on
reboot and on wipe, so a story cannot continue after them (BrokenPipeError); `backup` as a
request does not exist on the firmware (its prefix is `bip39:`, `src/apps/backup.py`), which the
model answers with the backup prompt (no popup within 30 s); typing text into the recovery screen
is not supported by the legacy harness ("screen has no text area"); the first run also clicked
rows the screen does not show ("Blinding key" on Regtest, the "toggle" row), which the model
accepts. The three commands without a screen pass on the firmware: `fingerprint`, `xpub`,
`listwallets` answer what the tables say.

A story stops at its first failing step, so the classes behind it stay hidden: `gen.006` and
`gen.022` fail on an alert text before they reach the placeholder class or the stack defect.

The improvement session found and fixed three of these independently (IMP-020, in a detached
worktree on the same commit): the `{{Derived private key|…}}` title, OK on the two
settings-error alerts, and Cancel after Load key / Delete key. The others are new.

### Defects and gaps this experiment adds to the list

Spec (flow tables), each a one-line change, each reached within 20 steps:

- **D1** `wallets:228` (`wallet.menu` + "Change the name" pushes `wallets.list`) and `wallets:222`
  (`wallet.menu` entered without a push): every rename visit leaves one `wallets.list` on the
  navigation stack. Model stack after two visits and two Backs: `[menu.main, wallets.list,
  wallets.list]` where the firmware has `[menu.main]`.
- **D2** `core:60` (Save to SD pushes `mnemonic.export`) and `core:65` (Confirm goes to the
  alert without a push): the alert's Back pops the prompt's target, the export screen's own
  entry stays, so OK returns to the export screen instead of Settings.
- **D3** after the change-PIN flow (Cancel or a wrong old PIN) the tables return to Device
  settings or the lock screen; the firmware returns to the menu that opened Device settings.
- **D4** OK on the two settings-error alerts is unreachable with a loaded key.
- **D5** the backup command has no wire prefix in the spec: the harness sends `backup`, the
  firmware expects `bip39: <recovery phrase>` (`src/apps/backup.py`).
- **D6** the navigation stack after a rename and after a save is one entry longer than the
  firmware's (F2, F3): D1 and D2 above are the rows.

Model (both interpreters): placeholders of menus, titles and alert texts are not resolved
(`{{recommended script}}`, `{{Derived private key|…}}`, `{{inputs summary}}`, `{{name}}`,
`{{Mnemonic|Data}}`); the text of a save alert has no file name; the file lists show wallets;
the `error` title differs (R3); the host flow returns the wrong popup (R4). The harness's
`message` expectation is an exact test against every text of the screen, not a substring.

Harness: 27 variables are initialised only in the Python harness (R1); the `digits` action and
four host prompts never reach the table; the legacy simulator cannot type into the recovery
screen and ends on reboot or wipe; the title click has no keyword.

### Cost of one cycle

| step | time |
|---|---|
| exploration, 5 roots (21 312 to 77 416 screens each, all stopped by the saturation rule) | 113 s |
| stories (trie walk with click navigation) | 17 s |
| `validate_spec` + `coverage` over 323 stories | 0.5 s |
| Rust differential test, 209 stories, 2219 steps | 6 s |
| legacy simulator, 37 stories | 6.5 min |

### Negative result: static stack-aware liveness

The first design computed, per screen and stack, which variables later guards can read (a
fixpoint over the tables with the stack), to drop the others from the abstract state. It works
(23 variables stay live on the main menu: the stack makes most of them reachable through some
return path) but costs 1.47 s for one context (678 710 successor calls), so it is useless inside
a search. The predicate abstraction over guard atoms was cheaper to build and precise enough:
7 315 screens at depth 14 instead of 26 021 with raw variables.

## Limits

- The saturation rule is a heuristic, not a completeness proof: "no path reaches" means no path
  of cost up to the stopping point. The cheapest path to a row is what a story gets; a costlier
  path might reach a row through a context the rule never saw (16 rows are in this case, each
  with a construction reason above, none with an unexplained one).
- Expectations come from the Python model, so a generated story is a differential test between
  implementations, not a test of the firmware. To turn a failing generated story into a
  regression test its expectations must be re-recorded on the firmware (what
  `tools/crawl_legacy.py` does).
- The `rust_sim` executor (Rust navigation with the Slint renderer) was not run: it needs a
  `specte-sim` build that was not attempted in this window. The Rust model was tested directly.
- The legacy simulator is always a fresh device: the 130 spec-only stories (16 more live rows)
  have no firmware counterpart. A snapshot restore in the simulator would close this.
- Stories stop at the first failing step on the firmware, so one story reports one divergence.

## Proposed changes (not made: judging files, harness and spec need the owner's word)

1. Put the 27 missing initial values into `default_variables` of the spec and make
   `tools/validate_spec.py` refuse a variable the Python harness initialises and the spec does not
   (one source of initial state for both interpreters).
2. Fix D1 to D5 in the tables.
3. Resolve choice placeholders (`{{a|b|c}}`) and `{{recommended script}}`, `{{inputs summary}}`,
   `{{network_short}}` in both models, or list them as known-unrendered.
4. Let the `host` action report the first popup of the flow in the Python model (R4), let the
   Rust model import a mnemonic from the main menu (R2) and title error alerts from the row (R3).
5. Drive `digits` and the four host prompts through the table, or declare those rows
   non-testable in `coverage.py`.
6. Keep a generated tier in the gate only for stories that pass on all three executors, and
   generate it with this explorer (209 stories for 113 s of model time) instead of hand-writing
   edge stories. The mutation check of `2026-12-06-generated-stories-vs-seeded-defects.md` says
   what that buys.
