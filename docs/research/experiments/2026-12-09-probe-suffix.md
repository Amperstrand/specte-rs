# IMP-008, probes after each step: the gate lets 5 of 14 planted defects through, and the probes notice 2 of them (3 with the whole screen)

Experiment of 2026-12-09, from 17:10 CET, on host ai-legion, by the session of the owner (Herdr
pane `w16:p3W`, worktree `specte-rs-rust-anything`, branch `imp-008/probe-suffix`). On
`origin/main` at `549e920`. A first run at `0dadbef`, before `549e920` changed how the spec model
of Python names a request of the host (#71), gave the same numbers. From
`2026-12-09-rust-anything.md`, M3. The raw outputs are in the directory beside this file. The unit
is #94; what was found on the way is #92 and #93. Since #111 three of the stories of the
parked branch are on `main`, and the gate lets 2 of the 14 through; a section below says which.

## Question

IMP-008: on 2026-12-06 seven planted defects were alive, and nothing said whether a change to the
stories helped. rust-anything follows every transition with calls that read the state it reaches.
If every story read the state after each of its steps, would the suites notice what they let
through? And where they would not: because the probes read too little, or because no story goes
there?

## Method

1. `docs/research/experiments/probe_suffix.py` gives every story a twin, `<id>.probed`, with
   probes before each of its steps that acts and at its end: one step that expects the exact list
   of the buttons on the screen, then the host commands `fingerprint`, `listwallets` and
   `getlabel`, each with the answer it gives there. The answers are recorded once, from the spec
   model of Python on the pristine copy. 124 twins, 898 probe points.
2. The twins live in `spec/stories/zz_probes.json` of a copy, never of a checkout. Both replays
   run stories and twins together: `tools/validate_spec.py` in the Python model, the Rust story
   test in the Rust model. Each planted defect of `seeded_defects.py` is applied to the copy, the
   spec is compiled, both replays run, and the tool prints two columns: what the repository
   notices, and what the probes add (twins that fail while their story passes).
3. Probe set 1 reads the buttons and the three host answers. Probe set 2 (`--whole-screen`) also
   expects the title, the note and the message of the screen, exact. The stories expect a message
   in 4 of their 792 screen expectations.
4. A twin that fails on the pristine copy is no defect: it is a place where a model does not
   answer as the recording says. Its probe step is blanked and the place is listed.
5. `--reach` counts, on the Python model, the stories that stand in each state where a surviving
   defect would show.

The copy carries one line that `main` does not have (#92): the spec model of Python keeps the
frame a host command pushed although no screen opened, and the probes are such commands. Without
the line no twin could run. `--stale-frame` shows it on any checkout.

## Result

23 planted defects; 14 apply to `main`. The other 9 (SD-07, SD-15 to SD-20, SD-23, SD-24) edit
code that `main` does not have: `seeded_defects.py` was written against the tree of the
test-quality lane (a section below says where that tree is). One of the nine, SD-19, plants the
defect of #92 by removing its fix; on `main` there is nothing to remove. The column "what it plants" quotes the script.

| defect | what it plants | what the repository notices | set 1 | set 2 |
|---|---|---|---|---|
| SD-01 | missing confirmation button | 3 Rust tests of the wallet lane | nothing | not run |
| SD-02 | cancellation that incorrectly performs the action | 2 Rust tests, one nightly story | nothing | not run |
| SD-03 | incorrect state after an action (wipe keeps secrets) | 2 Rust tests of the wallet lane | nothing | not run |
| SD-04 | guard removed (menu item shown when it must not be) | nothing | 95 twins, 53 of the gate tier | the same 95 |
| SD-05 | extra dangerous button | nothing | 95 twins, 53 of the gate tier | the same 95 |
| SD-06 | confirmation check bypassed (PIN mismatch accepted) | a hand-written story | nothing | not run |
| SD-08 | cancellation that incorrectly produces a signature (PSBT) | a hand-written story | nothing | not run |
| SD-09 | cancellation that incorrectly produces a signature (message) | a hand-written story | nothing | not run |
| SD-11 | wrong text on a main screen | 80 stories of the three tiers | nothing | not run |
| SD-12 | guard removed (recovery phrase offered without a key) | nothing | nothing | nothing |
| SD-13 | security threshold removed (no wipe after wrong PINs) | nothing | nothing | nothing |
| SD-14 | button without function | one recorded and one nightly story | nothing | not run |
| SD-21 | wrong text on a confirmation prompt (wipe) | nothing | nothing | 2 twins, 1 of the gate tier |
| SD-22 | wrong number on an alert (PIN attempts left) | a hand-written story | nothing | not run |

- The regular gate lets 5 of the 14 through: SD-04, SD-05, SD-12, SD-13, SD-21. Probe set 1
  notices 2 of them, probe set 2 notices 3.
- SD-04 and SD-05 are noticed at once by every twin that stands on the home menu. The first is
  `bip85.derive_mnemonic.probed`, through the buttons of the menu. The gate tier is the
  hand-written and the recorded stories.
- SD-21 lived in the message of the wipe prompt. Two stories stand there, one of the gate tier
  (`crawl.036.probed`); with the whole screen read, both notice.
- SD-12 and SD-13 are out of reach of any probe, because no story goes where they show
  (`reach.txt`; of SD-12 more below: it shows nothing, its guard is never false):

      95 stories stand on the home menu
      28 stories stand in the settings menu, the recovery phrase offered
       0 stories stand in the settings menu, the recovery phrase not offered
       5 stories stand on the PIN screen, attempts left
       0 stories stand on the PIN screen, the wipe due
       2 stories stand on the wipe prompt

- On the pristine copy both models agree at every probe point of set 1: 124 twins pass in the
  Python model and in the Rust model, 0 disagreements. With the whole screen there is one place,
  `host.setlabel.probed`, and it is the one of #93.

SD-01, SD-02 and SD-03 were alive on 2026-12-06. The Rust tests that notice them now are in
`rust/model/tests/crypto.rs`: `the_wipe_ends_the_lock`, `a_wipe_unloads_the_wallet`, and for
SD-01 `a_key_reaches_the_wallet_by_where_it_comes_from`.

Set 1 ran in 2 min 53 s and set 2 in 1 min 18 s, with a warm build directory and 4 jobs; the
lowest MemAvailable was 8,624 MiB. The 124 twins have 4,546 steps.

## The parked branch of the test-quality lane

The 9 plants that do not apply to `main` are not stale. `seeded_defects.py` was written against
the tree of the test-quality lane, and that tree is parked: `origin/amperstrand/test-quality`,
commit `9a00b70` (banked on 2026-12-09 at 13:01, "as they stood on 2026-12-06"), about 130
commits behind `main`, no pull request. The same script, unchanged, on a copy of that commit
(`parked-branch.txt`):

- 23 of 23 plants apply. 22 are killed, 1 is alive: SD-12. No plant is noticed by the nightly
  stories only.
- The baseline is green there (`integrity errors: 0`, `cargo test` ok) and the run restored its
  copy. It took 55 s.

The branch holds 12 hand-written stories that `main` does not have. Four of the five that `main`
lets through are killed there by one of them:

| story, new on the branch | kills |
|---|---|
| `home.menus_exact` | SD-04, SD-05, SD-11 |
| `pin.wrong_until_wipe` | SD-13, SD-22 |
| `wipe.cancel` | SD-02, SD-04, SD-05, SD-07, SD-14, SD-19, SD-21 |
| `wipe.cancel_no_key` | SD-02, SD-14, SD-21 |
| `wipe.confirm` | SD-01, SD-02, SD-03, SD-14, SD-21 |
| `host.addwallet_foreign_fingerprint`, `host.addwallet_foreign_path`, `host.addwallet_no_origin` | SD-17 |
| `host.addwallet_without_prefix` | SD-16, SD-18, SD-23, SD-24 |
| `host.request_without_app` | SD-07, SD-15, SD-16 |
| `host.unknown_mnemonic_cancel` | SD-07, SD-20 |
| `host.xpub_invalid_path` | SD-07, SD-15 |

SD-06, SD-08 and SD-09 are killed there by stories that `main` has too. SD-12 is alive there as
on `main`: no story stands in the settings menu of a device without a key (`parked-reach.txt`: 0
of 126).

`wipe.cancel` is also the story that holds the line of #92: it sends `fingerprint` at step 12,
presses Back at step 13 and expects the home menu at step 14. The plant SD-19 removes the line,
and the story fails at step 14.

What landing the branch costs, from a dry merge against `main` (`parked-merge.txt`): conflicts
in `python/specter_harness/spec.py`, `rust/model/src/lib.rs` and `rust/model/tests/stories.rs`.
`device.py`, `legacy_sim.py`, the compiled spec (to be generated again), the story file and its
Robot suite merge by themselves. The changes of the branch to both models are of 2026-12-06;
`main` has changed both since, #71 on the naming of a request among them, and the `host.*`
stories were written against the model of the branch.

## Three of the twelve stories, carried to `main`

The owner's word of 2026-12-09 was to salvage the parked branch where it makes sense (#103). Each
of its 12 stories was replayed on its own on `main`, in both models; the candidates then ran on
the legacy simulator (`carried-estimate.txt`). Three pass everywhere as they are. They are on
`main` since #111, word for word and in the order of the parked file:

| story | its title on the branch |
|---|---|
| `wipe.cancel` | Wipe the device: Cancel returns to the Settings menu and keeps the key |
| `wipe.cancel_no_key` | Wipe the device from the first-boot menu: Cancel returns to that menu |
| `home.menus_exact` | Main menu and Settings menu on regtest: exactly these entries, no Blinding key and nothing else |

What they are worth, from the script of the planted defects, unchanged, on two copies of the same
base (`carried-stories.txt`):

| | `main` at `253947a`, without the three | the same, with the three |
|---|---|---|
| its summary line | `seeded defects: 23, alive 5 ['SD-04', 'SD-05', 'SD-12', 'SD-13', 'SD-21']` | `seeded defects: 23, alive 2 ['SD-12', 'SD-13']` |

The verdicts that change are those of SD-04, SD-05 and SD-21, and no other. `wipe.cancel` passes
through one stand-in in the Rust model, the number the story test reported, and says so in
`rust/model/tests/fallbacks.json`.

What the other nine wait for:

- `wipe.confirm` and `pin.wrong_until_wipe` pass in both models and on `rust_sim`, and fail on the
  legacy simulator with a broken pipe (`carried-legacy-sim.txt`): the simulator process ends when
  the firmware reboots after a wipe. The parked lane changed `device.py` and `legacy_sim.py` to
  boot the same storage again. That is the harness, which is the owner's word (#109).
- `host.addwallet_foreign_path` passes in the Python model and fails in the Rust model.
- Five fail in both models at the same step: `host.xpub_invalid_path`,
  `host.addwallet_foreign_fingerprint`, `host.addwallet_no_origin`, `host.request_without_app` and
  `host.unknown_mnemonic_cancel`. The sixth, `host.addwallet_without_prefix`, crashes the Python
  model (#105) and fails in the Rust model at step 6. With #71, #99, #106 and #107 on `main`, the
  models do not answer those requests as the firmware does.

How the estimate went wrong twice before it was right, since it is the lesson of this section: a
replay that ends without its summary line is no pass. The twelve were first replayed in one run,
and the last of them crashed the Python model, so it stood as passing. And the Rust model reads
its stories from the compiled spec, so a Rust run made before `tools/compile_spec.py` had not
seen them at all.

## SD-12 is not a defect: the guard it removes is never false

The section above counts SD-12 among the two that `main` lets through. It should not. The plant
takes the guard `has_show_mnemonic` off *Show recovery phrase* in the Settings menu. That guard
is never false:

- Nothing gives the flag a value: 272 transitions and 127 stories at `9beb203`, and no `set` and
  no setup names it.
- Both models start it at True (`python/specter_harness/spec.py:81`,
  `rust/model/spec.json:148`), and the Rust model reads the same guard (`spec.json:659-661`).
- The firmware asks `hasattr(self.keystore, "show_mnemonic")` (`src/specter.py:403` at
  `fa39eb7`); of the keystore classes in its `src/keystore/` every one but the base `KeyStore`
  is `RAMKeyStore` or under it, and `RAMKeyStore` defines the method (`ram.py:367`).

So the item is offered with the guard and without it, in every state of every story. A story
could see the plant only by setting the flag false in its setup: a device that does not exist.
The story that ask 3 of #94 asks for, the Settings menu of a device without a key, would find
the item offered as the 30 stories that stand in that menu do (`--reach`). No story is missing
for SD-12.

What is real is the other way round, and the generative lane has it: the model offers the item
to a device without a key, where the firmware never shows that menu. That is GEN-012 of
`2026-12-06-generative-migration-backlog.json`, a line of the spec and the owner's word.

The script has a third verdict for such a plant since this commit, `equivalent`. It is found
from the sources before anything is planted (`constant_true`): nothing is run, and the summary
line counts it apart from the alive.

| the script of the planted defects | its summary line |
|---|---|
| as it was, on the tree of #111 | `seeded defects: 23, alive 2 ['SD-12', 'SD-13'], nightly only 0 [], tree restored: True` |
| as this commit changes it, on `9beb203` | `seeded defects: 23, alive 1 ['SD-13'], nightly only 0 [], equivalent 1 ['SD-12'], tree restored: True` |

The verdict is read from the tree, not fixed for SD-12: on a copy where a story sets the flag
false, where a transition gives it a value, or where a model names it, the plant is made
(`sd12-equivalent.txt`). The tool of the twins follows: `--only SD-12` plants nothing.

Two lines of the earlier evidence are read right with it. `probe-set-1.txt` says `planted defects
run: 23`; 9 of the 23 did not apply and did not run, and the line counts what ran since this
commit. And the description of the plant in the script, "recovery phrase offered without a key",
is what it was meant to simulate; it does not do that.

## What this says

1. A probe reads more of each state a story reaches; it does not reach a state no story reaches.
   898 reads were added, and they noticed the two survivors that live on the home menu, where 95
   stories stand. Of the two others, one had its story all along and waits for the simulator
   (#109); the other, SD-12, is no defect (the section above).
2. The text of a screen is the least read thing in the stories: a message in 4 of 792 screen
   expectations. One survivor lived only in a message, and the buttons of its screen were right.
3. Both models answer the same at every state the stories reach, for what was asked here: 898
   points, in one run of each replay.
4. A planted-defect script is only as current as the tree it was written against. This one
   reached `main` (2026-12-07) before the code that nine of its plants edit, which is parked;
   and its record of 2026-12-06 stopped being true when another lane landed the tests (3 of the
   7 that were alive).
5. A measurement of `main` says what `main` notices, not what exists. The answer to the first
   four points was written on 2026-12-06 and is parked: there 22 of 23 plants are killed; here 5
   of the 14 that apply were let through, 1 since three of its stories were carried over. And a
   plant that is let through is not always a hole: one of the 14, SD-12, changes nothing.

## Limits

- The planted defects are defects of menus and flows. Nothing here measures the crypto.
- The twins follow the steps of their stories. They explore nothing.
- The expected answers are recorded from the spec model of Python. A twin says: the Rust model
  answers as the Python model does on the pristine copy. Wrong alike, a twin passes.
- `fingerprint` is an answer from a table in both models (`python/specter_harness/spec.py:877`:
  the fingerprint of the test mnemonic whenever the story sets `test_mnemonic`), so it says in no
  story whether a key is on the device. SD-03 is noticed by the wallet tests, not by a probe.
- The twins ran in the two models. No executor was asked; the board reads `buttons_exact` since
  #78, and nothing here ran on it.
- The numbers hold for the copy with the line of #92. Without it, a story that pressed Back after
  a host command without a screen would read one screen in the Python model and another in the
  Rust model.

## Next

The asks are in #94. Where the parked branch stands in the order of landings is #50.

1. Done for the line of #92: it is on `main` (#99), and `wipe.cancel`, the story that keeps it,
   since #111.
2. The parked branch: three of its 12 stories are on `main` (#103, #111). `wipe.confirm` and
   `pin.wrong_until_wipe` pass in both models and wait for the legacy simulator to boot again
   after a wipe (#109). The seven `host.*` stories wait for the models to answer as the firmware
   does (#71, #88). What is left of the branch is the owner's decision (#50). `main` now notices
   12 of the 13 plants that apply to it.
3. SD-12: no story is missing. The guard it removes is never false, so the script calls the
   plant `equivalent` and counts it apart (the section above). What it leaves is GEN-012 of the
   generative backlog: the model offers the item to a device without a key.
4. Whether the twins become a generated suite. A set costs one run of `validate_spec.py` and one
   of `cargo test`. A standing form changes `spec/stories` or `tools/gen_robot.py`, which are
   owner-gated. It matters less now: of the two that are left, one has a story that waits for
   #109.
5. Done for #93: since #107 the Rust replay reports the popup of the request itself.

Withdrawn from the first version of this record: to re-anchor the nine plants to `main` (they
are right where they are, and all of them apply on the parked branch), to write a story for
the PIN screen when the wipe is due (`pin.wrong_until_wipe` exists, and waits for #109), and
the story of SD-12, the Settings menu of a device without a key (no story can see that plant:
the section above).

## Reproduce

On any checkout, read-only:

    python3 docs/research/experiments/probe_suffix.py --pristine . --reach
    python3 docs/research/experiments/probe_suffix.py --pristine . --stale-frame

On two copies of `549e920` (the tool refuses a checkout):

    mkdir -p /tmp/x/tree /tmp/x/pristine
    git archive 549e920 | tar -x -C /tmp/x/tree
    git archive 549e920 | tar -x -C /tmp/x/pristine
    .venv/bin/python docs/research/experiments/probe_suffix.py --tree /tmp/x/tree \
        --pristine /tmp/x/pristine --python .venv/bin/python --out /tmp/x/set1.json --jobs 4
    .venv/bin/python docs/research/experiments/probe_suffix.py --tree /tmp/x/tree \
        --pristine /tmp/x/pristine --python .venv/bin/python --out /tmp/x/set2.json --jobs 4 \
        --whole-screen --only SD-04 SD-05 SD-12 SD-13 SD-21

Without `--target` cargo builds beside the copies, a cold build of the model crate; pass a warm
build directory to keep the run short.

For the two runs of `carried-stories.txt`, the script of the planted defects, unchanged, with a
warm build directory; once with the `main` of the run, once with the commit that carries the three
stories:

    mkdir -p /tmp/x/tree /tmp/x/pristine
    git archive <commit> | tar -x -C /tmp/x/tree
    cp -r /tmp/x/tree /tmp/x/pristine
    env CARGO_TARGET_DIR=<warm build directory> CARGO_BUILD_JOBS=4 \
        python3 docs/research/experiments/seeded_defects.py --tree /tmp/x/tree \
        --pristine /tmp/x/pristine --python python3 --out /tmp/x/seeded.json

For `sd12-equivalent.txt`, the same command with the script as it is now (the verdict
`equivalent` is found before anything is planted), and the tool of the twins on the one plant:

    .venv/bin/python docs/research/experiments/probe_suffix.py --tree /tmp/x/tree \
        --pristine /tmp/x/pristine --python .venv/bin/python --out /tmp/x/sd12.json --jobs 4 \
        --only SD-12

The two stories that wait for #109, on the legacy simulator, in a copy with the nine stories left
parked appended, the spec compiled and the suites generated again:

    tools/netns-exec .venv/bin/robot --pythonpath python --variable SPECTER_TARGET:legacy_sim \
        --test wipe.confirm --test pin.wrong_until_wipe tests/robot/generated/legacy_v1.robot

The files beside this record: `probe-set-1.txt` and `probe-set-1.json` (probe set 1, 23 defects),
`probe-set-2.txt` and `probe-set-2.json` (probe set 2, the five), `reach.txt`, `stale-frame.txt`;
and of the parked branch: `parked-branch.txt` (the script of the planted defects on a copy of
`9a00b70`), `parked-reach.txt`, `parked-merge.txt`. Of the carried stories: `carried-estimate.txt`
(the twelve in both models and on the legacy simulator), `carried-stories.txt` (the script of the
planted defects before and after, same base), `carried-legacy-sim.txt` (the two that fail on the
legacy simulator). Of SD-12: `sd12-equivalent.txt` (the sources, the two runs, the control).
