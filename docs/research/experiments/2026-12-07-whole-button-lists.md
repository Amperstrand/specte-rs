# E7: whole button lists in the generated stories

Session of 2026-12-07, research worktree `research/generative-migration`, measured on `main`
`d75cd19` (the model code is that of `4e8f9f2`), 11:12 to 11:30 UTC.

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

| class | checks | firmware screens | measured example |
|---|---|---|---|
| each button listed twice on the device | 11 | Prompt 8, HostSettings 3 | model `Cancel, Confirm`; device `Cancel, Confirm, Cancel, Confirm` |
| the same buttons in another order, the device listing Close or OK first | 12 | QRWithSD 6, ExportMnemonicScreen 5, QRAlert 1 | QRWithSD, "Derived 32-byte entropy": model `Save to SD card, Close`; device `Close, Save to SD card`. ExportMnemonicScreen: model `Show as QR code, Save to SD card (plaintext), OK`; device `OK, Show as QR code, Save to SD card (plaintext)` |
| the same buttons, some listed twice on the device and in another order | 7 | Bip85MnemonicScreen 5, XPubScreen 2 | XPubScreen: model `Save to SD, Create wallet, Close`; device `Close, Save to SD, Create wallet, Save to SD, Create wallet` |
| the device shows Back and Done on a text-input screen; the model lists no button | 5 | InputScreen 5 | "Enter a name for this seed": model none; device `Back, Done` |
| the model lists buttons the device does not show | 4 | Menu "Select a file" 2 (the model lists two `Default` entries, the device lists no file); WalletScreen 2 (the model lists the previous and the next arrow) | |
| different buttons on both sides, at two differences the landing already records | 3 | RecoverMnemonicScreen 2 (gen.041, gen.042: Back on the recovery screen), Menu 1 (gen.011: the rename flow) | gen.041: model `No, stay here, Yes, leave`; device `Back, Next word, Done` |

No committed story compares a whole button list (0 of the 120 stories use `buttons_exact`), and
the gate passes 61 of 61 on the three executors: the gate sees none of these.

## What this shows

- For the two models the whole list is the stronger form, at no cost: two more defects die, and
  the two models agree on every list.
- Against the firmware the harness's whole list is not usable as it is: the firmware reports
  every tappable widget, the keyboard's keys among them, where the spec model lists the logical
  buttons. A comparison that leaves keys and bare symbols out passes 345 of 387 checks and
  leaves 42: five classes of difference between the spec model and the firmware that no story
  shows today. Whether the firmware or the model is right is a decision per class; the double
  listing on Prompt and HostSettings is to be understood before it is compared (the device may
  carry the labels on two widgets).

## Proposed changes (not made)

1. Harness (`python/specter_harness/expectations.py`, a file that judges work): a third form of
   the button comparison for the firmware: the whole list in order, after the keyboard keys and
   symbols without a word are left out. With it, the generated stories could carry whole lists
   on every executor.
2. Spec model, as candidates for the owner's divergence work: the button lists of the
   text-input screens (`wallet.name_input` and its kin: Back, Done), the order on QRWithSD,
   ExportMnemonicScreen, QRAlert, Bip85MnemonicScreen and XPubScreen, the arrows of
   WalletScreen, the file entries of "Select a file".
3. The generated tier for the spec model and rust_sim with whole lists: 14 mutants instead of
   12. The option exists (`--exact-buttons`); the standing use is a decision (GEN-020).

## Limits

- The firmware's lists come from traces of another run than the whole-list run: the same
  stories, the same commit, the subset form. A story that fails early on the firmware
   contributes few checks; 387 checks in 45 stories.
- The alignment is by order after the initial observation and by title; a screen whose title
   differs is where a story stops.
- The 42 checks are classified by `tools/specgen/button_diff.py` from the printed lists; the
  classes "listed twice" and "another order" are read from the lists, not from the firmware's
  code.
- Mutants: 15 of the 23 definitions apply at this commit.

## Steal these five

1. A subset test cannot see a button that must not be there; between the two models the whole
   list costs nothing and kills two more seeded defects.
2. Against the firmware, compare the logical buttons: the firmware lists the keys of its
   keyboards.
3. Whole lists turn up five classes of spec-versus-firmware differences that the gate's 61
   stories do not show.
4. A story's path on the firmware is read from the traces of the run with the weaker form,
   because there the stories run furthest.
5. `tools/specgen/verify_tier.py --exact-buttons` measures all of it in one command.
