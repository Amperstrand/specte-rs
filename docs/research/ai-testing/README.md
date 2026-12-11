# AI-driven testing against a legacy oracle: research report (2026-12-06)

Lane `research/ai-testing`, worktree `/root/src/worktrees/specte-rs-research`, based on main
`8c60cd2`. Legacy oracle: `/root/src/specter-diy` @ `8eab8c3` (the spec's `legacy_commit`).
Nothing in this branch is pushed or merged; every change here is a proposal with evidence.

Labels used below: **[verified]** run in this lane and measured, **[documented-untested]** read in
code or logs but not executed here, **[hypothesis]** plausible, not shown, **[proposed]** a change
this lane recommends (and, where said, has a patch for).

## 1. Summary

The method proposed in the mission brief (autonomous exploration, behaviour discovery,
deterministic stories, differential TDD against the legacy firmware) is already built and running:
tap, crawler, executable spec, Rust model and simulator, three-executor Robot gate, port map and an
unsupervised supervisor. The useful question was therefore not "how do we build this" but "where
does it lose truth and time". One lane, one day, found the following, in order of value.

| # | Finding | Label |
|---|---|---|
| 1 | Long legacy sessions die: the tap kept every visited screen alive, free heap fell by 43 KB per cycle on average (a cycle opens the master-public-key screen once), the simulator was dead in the 6th cycle. Fixed, with a red-then-green regression story; gate PASS. | verified |
| 2 | The tap is not a finger where a screen re-installs callbacks: `Confirm` on the three communication settings screens produces an unhandled `TypeError` alert through the tap and `Settings updated!` through a real pointer click (2 of 3). The committed crawl carries these as 3 false crash edges. Elsewhere real clicks agreed with the tap on 23 of 23 edges. | verified |
| 3 | The crawler cannot type: `perform()` rejects `do: "type"`, so all 5 text-input screens are dead ends and the whole story corpus contains exactly one text step. | verified |
| 4 | The oracle is cheap and the agents are not allowed to use it: the legacy suite costs 70-82 s for 55-60 tests and the whole gate 1.3-2.7 minutes, yet lane agents are told the legacy tree "cannot be opened" and must not run the gate. | verified |
| 5 | 31 of 38 red supervisor units in the ledger came from one worktree-setup bug, 35 of 38 from infrastructure altogether; more supervisor time goes to its own setup than to the port. | verified (ledger) |
| 6 | QR input and QR output are both drivable and checkable today (inject on the harness's scanner channel, capture the payload in the snapshot, decode the pixels with zbarimg), and no story uses it. | verified |
| 7 | Crawls do not converge: 80 sessions gave 68 screens/173 edges, 120 gave 72/223 and 73/226, still growing at session 120. | verified |

The demonstration that matters is finding 1: a behaviour nobody had a story for was found by a
guided session, written as a story that failed on the oracle, fixed in the harness, and confirmed by
the full gate, in under an hour. Section 5 gives the exact steps.

## 2. What was measured, and how

All runs used the harness from the worktree through `tools/netns-exec` (port 8787 is taken in the
root namespace), with a private cargo target (`CARGO_TARGET_DIR=/tmp/opencode/specte-research/cargo-target`)
so the supervisor's binary under test was never touched. Scripts are in `scripts/`, raw results in
`evidence/`. The scripts are scratch quality. Run them from the worktree root as
`RESEARCH_WT=$PWD tools/netns-exec .venv/bin/python docs/research/ai-testing/scripts/<name>.py`;
outputs go to `RESEARCH_OUT` (default `/tmp/opencode/specte-research/out`, created on demand).

Experiment map:

| Experiment | What it did | Scripts |
|---|---|---|
| A | Drive the legacy simulator directly: timings, screenshots, real pointer input, storage, QR | `a1_boot.py`, `a4_fidelity.py`, `a5_snapshot.py`, `a6_qr.py`, `make_research_tap.py` |
| B | Fresh crawls with the committed crawler; navigation graph | `tools/navgraph.py` (in the repo) |
| C/D | Suite timings over repeated runs; trace differential spec vs rust_sim vs legacy | numbers in 3.2 and 4.6 |
| E | Real-pointer replay of a tap-driven walk; heap probe of one long session | `e1_real_replay.py`, `e2_heap.py`, `e3_toggles.py` |
| F | One discovered behaviour taken through story, red, fix, green, gate | `spec/stories/research.json`, `tools/legacy_sim/trace_sim.py` |

## 3. Baseline: what exists and what it costs

### 3.1 The artefacts [verified]

- Spec at `8c60cd2`: 105 states, 259 transitions, 22 menus, 18 host commands, 114 stories
  (55 in the gate, 59 in the nightly tier). With this lane's story: 115.
- Coverage line of the gate: transitions 113/259 fired (97/171 of the simulator-testable ones,
  56.7%; 58 need hardware fixtures); states 71/105 seen (25 hardware-only); host commands 8/18.
- Port map: 86 of 145 rows done, 58 `no test`, 1 `no ui element`; 38 of 105 state rows are never
  exercised by any story; 55 stories are proven on all three executors.
- Stories by action: `pin` 236, `click` 509, `digits` 15, `host` 19, `key` 14, `mnemonic` 7,
  `text` 1 (in `wallets.rename`).

### 3.2 The oracle is fast [verified]

| Target | 55 stories | 60 nightly stories | Runs |
|---|---|---|---|
| spec model | 0.88-1.13 s | - | 3 |
| rust_sim | 4.45-4.61 s | 5 s | 3 + 1 |
| legacy_sim (real firmware) | 69.75-70.76 s | 82 s | 5 + 1 |

13 runs, 0 failures, 0 flaky. Per legacy test: Start Device 0.34 s + Stop Device 0.30 s of
hard-coded sleep is 54% of the 1.18 s median; a step costs about 29 ms. The two outliers
(7.2-7.3 s) are `Device Should Show` waiting out its full 3.0 s quiet period on screens that
update in place.

### 3.3 The supervisor spends most red units on itself [verified, ledger of 2026-12-06]

`build/supervisor/ledger.jsonl`, 58 entries, last one at 15:00 CET: 38 red, 2 parked, 18 green.

- 31 reds: the `.venv` link setup for the new worktree failed (30 x `worktree setup failed:
  [Errno 17] File exists`, 1 x `FileExistsError` on the same link). One bug, since fixed.
- 1 false red from the proof run touching protected paths (`rust/model/spec.json`, `.venv`),
  fixed in `4b5110f`.
- Remaining reds: 3 supervisor errors (`git add ... :(exclude).venv` exit status, a rebase
  conflict, a `git fetch` killed by SIGTERM), 1 protected-path edit by an agent
  (`tools/status.py`), 2 genuine gate failures (`port_map --check`, `cargo test`).
- So 35 of the 38 reds were infrastructure. Green units: 15 of 18 on the first attempt; duration
  min 485 s, median 937 s, max 1430 s. On the first 15 green units the agent took 5.5-22.6
  minutes and the gate 1.3-2.7 minutes.

### 3.4 The crawler does not converge and cannot type [verified]

| Crawl | Sessions | Seconds | Screens | Edges |
|---|---|---|---|---|
| committed `build/crawl/legacy_sim/crawl.json` | 80 | 685 | 68 | 173 |
| `8c60cd2` crawler, stock tap | 120 | 1103 | 72 | 223 |
| `c0091bf` crawler, stock tap | 120 | 1119 | 73 | 226 |
| `8c60cd2` crawler, fixed tap, 16-generation form | 120 | 1124 | 73 | 226 |
| `8c60cd2` crawler, fixed tap, final form | 120 | 1123 | 73 | 226 |

The last session of each 120-session run still adds edges (1 and 3). Two runs differ by one screen and
three edges, so the graph is not a fixpoint and "fresh versus committed" drift (this lane measured
+4 screens and +50 edges) is mostly time spent, not firmware change.

`tools/crawl_legacy.py` `perform()` accepts `do` values `text`, `digits`, `mnemonic`; the
InputScreen steps it generates use `do: "type"`, so every text input raises
`ValueError: unknown step` and is a dead end: `Name your wallet`, `Enter a name for this seed`,
`Enter derivation path`, `Enter your passphrase:`, `Enter new wallet name`.

Not a dead end for the crawler, but one for any walk that must not change state: `NumericScreen`
(`Enter account number`, `Enter END account number`, `Enter START account number`, `Enter
derivation index`) has only a keypad and no Cancel. The crawler leaves it by typing digits and
confirming, which changes the account number or the derivation index.

## 4. Findings in detail

### 4.1 Long sessions die in the tap, not in the firmware [verified]

`e2_heap.py` runs `Master public keys > Single key > Close > Back` in one session and reads
`gc.mem_free()` after an explicit collection at every return to the main menu.

| Tap | Free heap after boot+PIN | Per cycle | Registries after 5 cycles | Outcome |
|---|---|---|---|---|
| before the fix (`8c60cd2`) | 303,904 B | 43 KB on average (individual cycles -13 to -73 KB; three other runs -41 to -53 KB) | buttons 25, labels 25, callback entries 156 + 127 | dead in cycle 5, the 6th (`memory allocation failed`, then `OSError: 4`) |
| after the fix (`cae64ca`) | 303,104 B | -4 B per cycle over 25 cycles | 4, 4, 15 + 15, constant | alive after 25 cycles |

Cause: `tools/legacy_sim/trace_sim.py` keeps `_ON_RELEASE_INNER`, `_CB_ARGS`, `SCREEN_BTNS` and
`SCREEN_LBLS` as dicts keyed by `id()` holding strong references to every callback wrapper,
button and screen for the life of the process. The two callback dicts are read exactly once, in
`_register()` at button registration, and never again. `weakref` does not exist in this
MicroPython build, so liveness cannot be tested.

Why nobody saw it: every story starts a fresh device and the crawler boots per path. Anything
longer (stateful exploration, property-based sequences, persistence stories, the E1 walk) dies
within 20-25 screen loads once a memory-hungry screen is involved.

Outside the tap: a driver that crashes leaves `micropython_unix` and its `/tmp/specter-sim-*`
directory behind (four leftover directories at one point in this lane; all removed).

**Measured again on 2026-12-09, before this branch was to be merged (recovery session).** The
simulator boots with about twice the free heap it had that day (560 KB after boot and PIN against
304 KB), so the story of eight cycles passes on the tap of `main` too: eight visits cost about
300 KB and no longer exhaust it. The leak is unchanged. `e2_heap.py` over 15 cycles, on the tap
of `main` (`460931c`): 499 KB free at the first return to the menu and 118 KB at the fifteenth,
27 KB lost per cycle on average (37 KB where nothing else is collected), registries growing from
9 to 65 buttons and labels and from 44 to 436 callback entries. With the fix, same tree: 529 KB
free at every return, +25 bytes per cycle, registries constant at 4, 4, 15 and 15. The story was
therefore lengthened from 8 to 30 cycles, so that it fails again on a tap that leaks: on the tap
of `main` it ends in `TimeoutError: no ack for command {'cmd': 'click', 'text': 'Back'}`, the
simulator no longer answering; with the fix it passes in the nightly suite on the spec model, on
rust_sim and on legacy_sim (60 of 60 each). Since #81 a story that passes through a stand-in in
the Rust model is named in `rust/model/tests/fallbacks.json`; this one is named there with three.

### 4.2 The tap is faithful until a screen re-installs a callback [verified]

The tap's `_press` calls the button's registration-time callback and passes `set_value(True)` for
value buttons. Screens that call `set_event_cb` again after construction therefore behave
differently under the tap and under a finger. Measured on `Device settings > Communication` with
the switch flipped on by a real click, then `Confirm`:

| Item | Tap click on Confirm | Real pointer click on Confirm |
|---|---|---|
| USB communication | `Alert 'Error!'`, unhandled `TypeError: 'bool' object isn't iterable` | `Alert 'Success!'` "Settings updated!" |
| SD card | same traceback | `Alert 'Success!'` "Settings updated!" |
| QR scanner | same traceback (`hosts/qr.py:702 settings_menu`) | `Alert 'Error'` "Failed to configure scanner!" (handled; the simulator has no camera) |

Screenshots: `evidence/a4-tap-after-confirm.png`, `evidence/e3-usb-after-confirm.png`,
`evidence/a4-real-after-confirm.png`. The committed crawl has the three `Error!` edges.

Where callbacks are installed once, the tap is exact: a depth-3 walk over 10 screens (wallets,
master public keys and its five derivations, export formats, BIP-85) found 23 edges with the tap
and the same 23 edges, same destinations and same discovery order with every press done by
`xdotool` into the private Xvfb. No button on those screens lies outside the 480x800 display.

Places in the legacy tree that re-install callbacks after construction (blast radius of the tap
gap, [documented-untested] except the three rows above): `src/gui/screens/settings.py:36-37,83-84`,
`src/gui/components/qrcode.py:59,85-135` (the animated QR controls), `src/gui/screens/transaction.py:27`,
`src/apps/wallets/screens.py:26,143`, `src/apps/xpubs/screens.py:47,49`, `src/gui/screens/mnemonic.py:63,89`,
`src/gui/screens/input.py:145,280,361,446`.

Two smaller blind spots of the snapshot: switch states are not reported (`HostSettings.switches`
is a list), and keyboard keys have no geometry, so real input cannot press them from a snapshot.
Real pointer input itself works: coordinates are the snapshot's absolute geometry, the window
sits at 0,0 in the 480x800 Xvfb, and `zbarimg` decodes the rendered QR byte-for-byte equal to the
captured payload.

### 4.3 QR is testable end to end, and untested [verified]

- Input: the harness already owns the scanner channel (TCP 22849, single client, opened at boot);
  `d._backend.qr.send_line(data)` with `\r\n` terminates the frame. A second socket is ignored.
- Flow: `Scan QR code` > inject the spec's PSBT > `TransactionScreen` (`Inputs: 0.98999026 tBTC
  from "Default"`, `Fee: 11139 satoshi (0.11%)`) > `Confirm` > `QRAlert 'Transaction is signed!'`.
- Output: a research hook on `QRCode.set_text` puts the payload in the snapshot (`qr: {len,
  head}`); the signed PSBT is 356 base64 characters. The pixels decode to the same string.
- The USB `sign` response in the same session is also 356 characters. Byte equality was not
  established (the comparison script crashed before printing): [documented-untested].
- The QR output is not equal to the spec's `commands.sign.example.response` vector (that vector is
  longer); which of the two is right for the port is an open question for the owner.
- Garbage on the scanner gives `Alert 'Host error'` with the text `Can't find matching app for
  this request:\n\n b''`: a Python repr shown to the user (cosmetic legacy defect).
- A descriptor scanned as QR is not accepted by this firmware version.

### 4.4 Storage and reboot [verified]

After PIN and key creation the store is 6 files, 635 bytes: `fs/flash/keystore/{enc_secret,pin,secret}`,
`fs/flash/network`, `fs/qspi/*`, `fs/ramdisk/{qr,sd,usb}`, `fs/sd`. Booting the same store takes
0.12 s and asks for the PIN. The key is not persisted (RAMKeyStore); recovering it from the
mnemonic takes 1.37 s. PIN, network, label and wallets persist. Branching from a copied store
works (a label set in one branch is not visible in the other). This is the territory of the
test-quality lane (`wipe.*`, `pin.wrong_until_wipe`, reboot restart), so it was not turned into
stories here.

### 4.5 Timings of the simulator itself [verified]

Boot to first screen 0.30 s, main menu 0.45 s, snapshot re-emission 51 ms, click to next screen
60-150 ms. Snapshot and restore of a process therefore buys nothing for speed; a copied store
does (0.12 s).

### 4.6 Models are not the oracle in three places [verified]

- `sign_*` stories: the spec and rust_sim show placeholder text (`{{inputs summary}}` title, a
  placeholder signature) where the firmware shows real transaction data.
- spec versus rust_sim differ only in `note` null versus `""` and one popup flag (55 stories).
- models versus legacy: 45 of 55 traces have the same path after normalising the PIN keypad; 7
  differ by an extra or missing intermediate snapshot. Legacy versus itself: 6 of 55 traces gain
  or lose a snapshot between runs. Strict trace equality on the legacy target would be flaky;
  screen-level expectations are not.

## 5. Experiment F: one behaviour through the whole loop [verified]

1. A tap-driven exploratory walk (`e1_real_replay.py`) died at the sixth master-public-key
   screen; `e2_heap.py` isolated and quantified the collapse (4.1).
2. The observation became a story, `spec/stories/research.json` `edge.xpub-repeat`: boot, PIN,
   `Generate new key`, then 8 x (`Master public keys`, `Single key`, `Close`, `Back`), every
   expectation copied from a recorded edge story that already passes on all executors.
   `tools/compile_spec.py`, `tools/gen_robot.py`, `tools/validate_spec.py`: story replays in the
   spec model, integrity errors 0.
3. Red on the oracle: `robot --variable SPECTER_TARGET:legacy_sim
   tests/robot/nightly/research.robot` failed at the 4th opening with `Alert 'Error!'` (the
   firmware's exception handler catching `MemoryError`).
4. Fix in `tools/legacy_sim/trace_sim.py` (commit `477424f` and its follow-up, about 40 lines):
   callback-wrapper entries are dropped one screen generation after creation (a screen builds
   its buttons before it is loaded, so the entry is consumed in the generation it was made in);
   a screen class drops the widget bucket of its previous instance when a new instance is
   loaded. A first version kept callback entries for 16 generations: it passed every suite but
   still lost 30 KB per cycle for the first cycles, so the window was cut to one generation
   and everything below was re-run on the final form.
   The story is tagged `edge` (nightly tier). Its expectations are copied from a recorded story
   and every step was executed on the oracle, but D03 (the legacy approves stories) is the
   owner's call; nothing here changes the gate's own suite.
5. Green: the story passes on legacy_sim; nightly 60/60 on legacy_sim and rust_sim;
   `tools/gate.sh all` PASS with 55/55 on spec, rust_sim and legacy_sim and a regenerated
   `port/map.json` (`evidence/gate-final-tap.log`); a 120-session crawl with the final tap
   reaches 73 screens and 226 edges in 1123 s, the same as with the stock tap and with the
   16-generation form (`evidence/crawl-tap-final.log`).

Residual risk of the fix [hypothesis]: a class that keeps two live instances alive and shows them
alternately without re-registering buttons would lose the hidden instance's buttons. The gate, the
nightly tier and the 120-session crawl cover 73 screens and saw no such case, and the legacy GUI
layer has no such pattern: of its 13 direct `load_screen` call sites, 12 construct a fresh instance
and the 13th is `close_popup`, which reloads the same instance; no screen reloads itself. The
apps' screen decorators were not traced line by line. A stricter variant is possible if `weakref`
is ever enabled in the simulator build.

## 6. Recommendations, in order of return

1. **Adopt the tap fix (`477424f` and `cae64ca`) and the regression story.** Cost: a cherry-pick. Return: long
   sessions become possible, which is the precondition for stateful and property-based testing
   on the oracle. [proposed, patch ready]
2. **Fix the crawler's `type` step and re-crawl.** One token in a tuple. Return: five screens
   with real user input stop being dead ends; stories can then contain text. [proposed]
3. **Make the tap honest on re-installed callbacks.** Either route presses through
   `lv.event_send` (availability in this binding untested), or keep the tap and add a small
   real-pointer replay lane as a cross-check (the real-click part of `scripts/e1_real_replay.py`
   is about 30 lines: `xdotool` into the private Xvfb at the snapshot's coordinates) for the classes listed in 4.2, and
   correct the three false edges. Exposing switch state and keyboard-key geometry in the snapshot
   is the same piece of work. [proposed]
4. **Give lane agents the oracle.** Read-only access to `/root/src/specter-diy` at the pinned
   commit plus one legacy Robot run (70-82 s) would cost 8-9% of a median green unit (937 s) by
   the ledger's own numbers; today the brief forbids both and the agents say so themselves.
   [proposed]
5. **Supervisor: check protected paths and worktree state before the unit starts.** 35 of 38
   reds were infrastructure (31 `.venv` link setups, 1 proof run, 3 supervisor errors); each
   costs a full unit slot. [proposed]
6. **Add QR stories.** Scanner injection and payload capture exist in `scripts/make_research_tap.py`
   (a short hook); a story `scan PSBT > Confirm > payload equals the USB sign response and
   decodes from the pixels` would cover UI and host paths that no story touches today. Decide
   which signed-PSBT vector is canonical (4.3). [proposed]
7. **Drop the hard-coded sleeps in Start/Stop Device** (0.64 s of a 1.18 s median legacy test):
   about 35% off every legacy run, including the gate. [proposed]
8. **Use `tools/navgraph.py` as the coverage picture for humans and agents.** It shows dead ends,
   drift against the committed crawl and port-map exercise in one page
   (`docs/research/ai-testing/navgraph-crawl-2026-12-06.html`). [proposed, in the repo]

## 7. Where AI acceleration is real here, and where it is not

- Real: turning one guided session into a story, a fix and a green gate took under an hour from
  the first observation and no human input (section 5). The same loop on 4.2 and 4.3 is ready to run.
- Real: measurement. The heap slope, the suite timings, the ledger statistics and the trace
  differential were each a small script; none needed a model change.
- Not real yet: the supervisor. Its units cannot see the oracle, so they write stories from
  recordings and the inventory, and 3 of 18 green units needed more than one attempt.
- Not addressed: hardware-only rows (58 transitions, 25 states) and the Slint renderer (27
  state rows are "done" on a screen the Slint window does not fully draw).

## 8. Not done

- Hardware runs; anything on `ai-legion-small`.
- `lv.event_send` press mode (hook exists in the research tap, never exercised).
- Byte equality of the USB and QR signed PSBT; which vector is canonical.
- Real-pointer replay outside the 10 screens of 4.2; scrolling was never needed on them.
- A patch for the crawler `type` bug, the supervisor checks or the Robot sleeps: described, not
  written, because those files are outside what this lane should change.
- Token and cost accounting for supervisor units beyond the ledger's durations.

## 9. Artefacts

| Path | Content |
|---|---|
| `tools/navgraph.py` | self-contained navigation graph of a crawl: `--list`, `--selftest`, `--base`, `--portmap`; HTML + pan/zoom/click |
| `navgraph-crawl-2026-12-06.html` / `.png` | rendered graph of the `8c60cd2` stock-tap crawl (72 screens, 223 edges) |
| `scripts/` | the experiment scripts, as run (`h.py` is the shared helper) |
| `evidence/e2-stock.json`, `e2-noretain.json`, `e2-fixed-tap.json` | heap per cycle: before the fix, research prototype, final form (25 cycles) |
| `evidence/e1-tap.json`, `e1-real.json` | the two walks of 4.2 (edges, screens, geometry) |
| `evidence/*.png` | tap Confirm traceback, real Confirm success (USB, SD), real Confirm scanner error, signed-transaction QR |
| `evidence/gate2.log`, `gate-final-tap.log` | gate PASS with the 16-generation form and with the final form |
| `evidence/crawl-tap-k16.log`, `crawl-tap-final.log` | 120-session crawls with both forms of the fix |
| `evidence/nightly-*-final-tap.log` | nightly tier with the final form: 60/60 on legacy_sim and rust_sim |
| `evidence/output-xpub-repeat-red.xml`, `-green.xml` | Robot output of the regression story before and after the fix |
| `evidence/cd/` | Experiment C/D driver, trace comparison script and progress log (suite timings, trace differential) |
| `spec/stories/research.json` | story `edge.xpub-repeat` (nightly tier) |
| commits `c1fef27` to `cae64ca` | on `research/ai-testing`, not pushed: navgraph, tap fix and story, report, scripts and evidence |

Reproduce the main claim from the worktree root:

```
tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE \
  --variable SPECTER_TARGET:legacy_sim tests/robot/nightly/research.robot     # PASS (30 cycles)
git show origin/main:tools/legacy_sim/trace_sim.py > tools/legacy_sim/trace_sim.py  # a tap without the fix
# the same Robot command now FAILS: the simulator no longer answers a click on Back; then restore the fix:
git checkout -- tools/legacy_sim/trace_sim.py
CARGO_TARGET_DIR=<private target dir> tools/gate.sh all                          # PASS
```

On 2026-12-06, with a simulator that booted with 304 KB free, the story of eight cycles failed at
the fourth opening. On the simulator of 2026-12-09, which boots with 560 KB free, eight cycles pass
on a tap that leaks, which is why the story now has thirty (4.1). The heap probe shows the leak on
either simulator: `tools/netns-exec .venv/bin/python docs/research/ai-testing/scripts/e2_heap.py`
(with `CYCLES=15`), about 27 KB lost per cycle without the fix and none with it.

## 10. To land this branch

Written on 2026-12-09, when the branch had been merged with `main` (`460931c`) and gated green but
was not landed: four lanes were changing the same generated files that evening. For whoever lands
it, when `main` is quiet:

1. `git merge origin/main` into the branch. The conflicts are generated files; take the version of
   `main` for each.
2. Write them again from the merged sources, in this order: `tools/compile_spec.py`, then
   `tools/gen_robot.py`; `tools/gate.sh all` (it writes `build/robot-*/output.xml`); then
   `tools/gen_port_map.py`, which writes `port/map.json` from those outputs (it refuses to write
   without them, and a map written from the outputs of an older tree is wrong); then
   `tools/legacy_map.py --write`, the legacy map taking its counts from the port map; then
   `tools/gen_port_map.py --check` and `tools/legacy_map.py --check`.
3. `rust/model/tests/fallbacks.json` names `edge.xpub-repeat` with 3. A story that passes through
   a stand-in in the Rust model is named there (#81), or `stories_replay_in_the_model` fails.
4. `tools/gate.sh all` again, on the committed result: `== gate result: PASS`.
5. The nightly suite is not in the gate. `tools/netns-exec .venv/bin/robot --pythonpath python
   --log NONE --report NONE --variable SPECTER_TARGET:legacy_sim tests/robot/nightly` (and on
   `spec` and on `rust_sim`): 60 of 60 on each.
