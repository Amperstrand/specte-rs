# E7: whole button lists in the generated stories

Session of 2026-12-07, research worktree `research/generative-migration`, measured on `main`
`d75cd19` (the model code is that of `4e8f9f2`), 11:12 to 11:30 UTC. Corrected at 12:30 UTC
and again at 12:40: thirty-two of the 42 differences counted here were the harness's tracer,
and two more were the comparison tool's own (the section "Correction").

## Question

E6 (`2026-12-06-generated-stories-vs-seeded-defects.md`) found two seeded defects that survive
the generated stories and die only when the whole button list of a screen is compared, because a
story's `buttons` expectation is a subset test: a button that must not be there is never
reported. What happens when the generated stories carry the whole list themselves?

1. Do they still hold on the spec model and on rust_sim?
2. How many seeded defects do they kill?
3. What do they show on the firmware simulator?

## Method

- **The generator**: `tools/specgen/explore.py --exact-buttons` writes every button expectation
  of the tier in the harness's `buttons_exact` form. Nothing else changes: the same 250 story
  ids, the same 2,606 steps, the same lists (2,341 steps carry a button expectation).
- **The ladder**: `tools/specgen/verify_tier.py --exact-buttons` (`build/specgen/verify-exact/`).
  The Rust expectations test compares `buttons_exact` as the harness does, two equal lists in
  order.
- **Seeded defects**: `tools/specgen/mutate.py --defects <seeded_defects.py>` with the tier in
  each form (`build/specgen/mutation-{subset,exact}.json`). The definitions are the improvement
  session's, unmodified; 15 mutants apply at this commit, 8 definitions find no anchor.
- **The firmware's button lists**: read from the traces of the run with the subset form
  (`build/specgen/verify-first/robot-legacy_sim/traces/legacy_sim/gen.*.json`), because there
  the stories run furthest. A trace holds one observation of the initial screen and one after
  every action; it is followed screen by screen from the first check to the check where the
  story's title check would fail on the device. 45 stories, 387 screen checks. The tool is
  `tools/specgen/button_diff.py`.

## Result

**Between the models, the whole list costs nothing.** With whole lists, 0 of 2,606 steps differ
in the Rust model, and Robot passes 43 of 45 on the spec model and on rust_sim: the same two
stories fail as with the subset form (GEN-017's line break, GEN-013's one popup per host
request).

**It kills two more seeded defects.**

| tier | mutants killed, of 15 |
|---|---|
| committed stories (120) | 8 |
| generated, buttons as a subset | 12 |
| generated, whole button lists | 14 |
| generated, subset, plus E6's comparison with the unmutated model's list | 14 |

The two are SD-04 (a menu item shown on every network) and SD-05 (an extra `Wipe device`
button). SD-12 survives every form: it changes nothing the model shows.

**On the firmware simulator no story passes: 0 of 45** (25 of 45 with subsets). Every story
fails at its first screen. On the PIN screen the firmware reports `Next`, the ten digit keys and
the clear symbol; the spec model lists `Next`.

| form of the comparison | screen checks equal, of 387 |
|---|---|
| the whole list, as the harness compares it | 191 |
| without the keyboard keys (digits, letters), the keyboard control `fix` and symbols without a word | 345 |

The 42 checks that remain:

| class | checks | firmware screens | measured example | cause (read afterwards, below) |
|---|---|---|---|---|
| each button listed twice on the device | 11 | Prompt 8, HostSettings 3 | model `Cancel, Confirm`; device `Cancel, Confirm, Cancel, Confirm` | the tracer |
| the same buttons in another order, the device listing Close or OK first | 14 | QRWithSD 6, ExportMnemonicScreen 5, WalletScreen 2, QRAlert 1 | QRWithSD, "Derived 32-byte entropy": model `Save to SD card, Close`; device `Close, Save to SD card`. ExportMnemonicScreen: model `Show as QR code, Save to SD card (plaintext), OK`; device `OK, Show as QR code, Save to SD card (plaintext)` | the tracer |
| the same buttons, some listed twice on the device and in another order | 7 | Bip85MnemonicScreen 5, XPubScreen 2 | XPubScreen: model `Save to SD, Create wallet, Close`; device `Close, Save to SD, Create wallet, Save to SD, Create wallet` | the tracer |
| the device shows Back and Done on a text-input screen; the model lists no button | 5 | InputScreen 5 | "Enter a name for this seed": model none; device `Back, Done` | the spec model |
| the model lists a file the device does not show | 2 | Menu "Select a file" 2 (the model lists two `Default` entries, the device lists none) | | the simulator's card, or the model |
| different buttons on both sides, at two differences the landing already records | 3 | RecoverMnemonicScreen 2 (gen.041, gen.042: Back on the recovery screen), Menu 1 (gen.011: the rename flow) | gen.041: model `No, stay here, Yes, leave`; device `Back, Next word, Done` | recorded differences |

### Correction: thirty-two of the 42 were the tracer's

The first version of this document (`9f7b456`) recorded the 42 as "five classes of
difference between the spec model and the firmware" and counted the wallet screen's arrows
among the buttons the model lists and the device does not show. Both readings were wrong, and
both in the instruments: the harness's tracer, and the comparison tool of this document.

**The tracer.** Reading how the traces are made
(`tools/legacy_sim/trace_sim.py`, the launcher the harness starts in the firmware simulator)
and the firmware's source (`/root/src/specter-diy` at `8eab8c3`) shows that three
classes, 32 checks, are two properties of the tracer:

1. **A button of a pair was registered twice.** The tracer cannot enumerate a screen's
   children in this build, so it registers every button the firmware creates: it wraps
   `gui.common.add_button` to register a button, and `add_button_pair` to register its two.
   The firmware's own `add_button_pair` (`src/gui/common.py`) calls `add_button` by name, and
   by then that is the wrapper. Every screen that builds a pair lists its buttons twice:
   Prompt, HostSettings, Bip85MnemonicScreen, XPubScreen.
2. **The list was in the order of creation.** `Alert` creates its Close button before a
   subclass adds another above it (`QRWithSD`, `src/apps/bip85.py`: Close at y 700, "Save to
   SD card" at y 610). The wallet screen creates its arrows after Close and places them at
   y 253. The spec lists a screen's buttons as they stand.

**The comparison tool.** The second form of `tools/specgen/button_diff.py` left the symbols
without a word out of the device's list and not out of the model's. On a keyboard that is
right (the backspace and the clear key), on the wallet screen it is wrong: the arrows are
buttons there, on both sides. The rule is the same on both sides now: on a screen that shows
ten or more single digits or letters, symbols without a word are keys.

Three commits fix the tracer (pull request #14, merged as `0b71305`): a button is registered once,
the snapshot sorts the registered buttons by their coordinates, top to bottom then left to
right, and buttons at one position keep the order of their creation. Measured
on `main` `7f74eff` with them: gate PASS 61 of 61 on the three executors; nightly 59 of 59;
the ladder clean with the tier at 35 of 36 on the spec model and on rust_sim, 17 of 36 on the
firmware, the figures of `main`. The same comparison as above, on the new traces (36
firmware-replayable stories, 339 screen checks):

| comparison | checks equal |
|---|---|
| the whole list, as the harness compares it | 203 of 339 |
| without the keyboard keys, the keyboard control `fix` and the symbols without a word | 328 of 339 |

No screen lists a button twice; QRWithSD, ExportMnemonicScreen, QRAlert, Bip85MnemonicScreen,
XPubScreen, Prompt and HostSettings equal the model's whole list on every check. The 11
left:

| class | checks | where |
|---|---|---|
| the device shows Back and Done on a text-input screen; the model lists no button | 5 | InputScreen |
| the model lists a file the device does not show | 1 | Menu "Select a file" |
| different buttons on both sides, at differences the landing records | 3 | RecoverMnemonicScreen 2, Menu 1 |
| the same two buttons in a row, the model listing `Next, Cancel` and the firmware drawing Cancel on the left | 2 | PinScreen, "First enter your old PIN code" (gen.033, gen.034) |

Read in the firmware's source. Back and Done on a text-input screen are keys of its
keyboard (`CHARSET` in `src/gui/screens/input.py`), as they are on the recovery screen, where
the spec lists them as buttons; the input rows of the spec list none, and a story clicks Done
all the same. The last class appeared with the second commit, so it is named exactly: the
spec row `pin.change.old` (`spec/flows/core.json`) lists the buttons in the order the firmware
creates them (`next_button` first), and `align_button_pair(cancel_button, next_button)` puts
Cancel on the left. On prompts the spec lists Cancel first, which is both.

## What this shows

- For the two models the whole list is the stronger form, at no cost: two more defects die, and
  the two models agree on every list.
- Against the firmware the harness's whole list is not usable as it is: the firmware reports
  every tappable widget, the keyboard's keys among them, where the spec model lists the logical
  buttons. A comparison that leaves the keys out passes 328 of 339 checks on the
  traces of the fixed tracer and leaves 11: three classes between the spec model and the
  firmware or its card, and three at recorded differences.
- Thirty-two of the 42 differences counted at first were the tracer's, and two more the
  comparison tool's own. A class of differences is read in the instruments, both of them,
  before it is recorded as a difference of the device.

## Proposed changes (not made)

1. Tracer (`tools/legacy_sim/trace_sim.py`, a file that judges work): a button of a pair is
   registered once, and the snapshot lists buttons as they stand on the screen. Two commits,
   pull request #14, measured on `7f74eff`: nothing changes for a committed story.
2. Harness (`python/specter_harness/expectations.py`, a file that judges work): a third form of
   the button comparison for the firmware: the whole list in order, after the keyboard keys and
   symbols without a word are left out. With it, the generated stories could carry whole lists
   on every executor.
3. Spec model, as candidates for the owner's divergence work: the button lists of the
   text-input screens (Back and Done, listed on the recovery screen and not on the input
   rows), the files of "Select a file", and the order of `pin.change.old`.
4. The generated tier for the spec model and rust_sim with whole lists: 14 mutants instead of
   12. The option exists (`--exact-buttons`); the standing use is a decision (GEN-020).

## Limits

- The firmware's lists come from traces of another run than the whole-list run: the same
  stories, the same commit, the subset form. A story that fails early on the firmware
  contributes few checks; 387 checks in 45 stories (339 in 36 after the merge of #13).
- The first version of this document was written from the lists; the correction comes from
  reading the tracer and the firmware's source, and was measured on another `main` than the
  first counts (the tier has 202 stories since #13).
- The alignment is by order after the initial observation and by title; a screen whose title
   differs is where a story stops.
- The 42 checks were classified by `tools/specgen/button_diff.py` from the lists; the causes
  were read afterwards from the tracer and the firmware's source.
- Mutants: 15 of the 23 definitions apply at this commit.

## Steal these five

1. A subset test cannot see a button that must not be there; between the two models the whole
   list costs nothing and kills two more seeded defects.
2. Against the firmware, compare the logical buttons: the firmware lists the keys of its
   keyboards.
3. Whole lists turned up 42 differences; 32 were the tracer's and 10 the spec model's or
   recorded, and one more was the order of one spec row. Read both instruments before the
   device.
4. A story's path on the firmware is read from the traces of the run with the weaker form,
   because there the stories run furthest.
5. `tools/specgen/verify_tier.py --exact-buttons` measures all of it in one command.
