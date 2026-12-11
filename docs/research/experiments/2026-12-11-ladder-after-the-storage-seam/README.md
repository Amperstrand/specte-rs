# The ladder after the storage seam: the port names the file it saved, the spec model does not (#172)

Date: 2026-12-11. Session `w16:p48`, after the merge of #172 (`2fc4e42`, on `main` `a8fb90c`), on
the owner's word to land and clean up later. The two checks a change under `spec/` and the
stories calls for were not run before that merge; they were run on `main` right after it, and
this note is what they said. The before side is the parent, `a8fb90c`, the same tier.

## What was run

| side | commit | tree | run (UTC) | robot legs |
|---|---|---|---|---|
| after | `2fc4e42` | `d2e62461bac4aa06102a77e3b1af4a793b38a556` | 08:59:03 to 09:15:54 | all three |
| before | `a8fb90c` | `c34aa57686b189448f72b95b7b507c441c02cc44` | 09:19:13 to 09:27:47 | skipped |

`tools/specgen/verify_tier.py --out build/specgen/verify-<side> --build-sim`, each side in a
worktree of its own with its own venv and build directory, on ai-legion. The evidence of each
side is beside this note, as the tool wrote it: `snapshot-parity.txt`, `rust-divergences.txt`,
`report.md`.

Both sides exit 2: the models disagree. That verdict was already the recorded state of `main`
(IMP-001's neighbourhood: 52 differing fields in 11 stories, `popup` 37 and `response` 15, after
requests of the host).

## The numbers, side by side

| | before, `a8fb90c` | after, `2fc4e42` |
|---|---|---|
| tier | 202 stories, 2,464 steps | 207 stories, 2,481 steps |
| Python model, every story replays | 0 integrity errors, 0 of 343 failed | 0 integrity errors, 0 of 348 failed |
| Rust model against the stories' expectations | 0 differing | **41 differing** |
| whole snapshots against the Python model | 52 differing fields in 11 stories | **94 differing fields in 46 stories** |
| by field | popup 37, response 15 | popup 37, response 15, **message 41, buttons 1** |
| Robot spec | not run | 37 of 38 passed |
| Robot rust_sim | not run | 30 of 38 passed |
| Robot legacy_sim | not run | 19 of 38 passed |

**The old red is untouched.** The `popup` and `response` differences, taken as a multiset of
(field, what Python shows, what Rust shows), are identical before and after.

**What is new is 42 fields in 36 stories, and all of it is one thing: after a save, the Rust model
names the file and the Python model shows no name.** 40 of the 41 `message` fields are a save
screen. The forty-first and the one `buttons` field are one story, `gen.169`: with no key loaded,
the Rust model shows "Keystore error / Recovery phrase is not loaded" with OK, the Python model a
"Keystore error" with no text and Back.

## Which side is right: the firmware says

The tier's expectations are made from the spec model. On the legacy simulator, the real firmware
fails the same stories against those expectations, and what it shows is what the Rust model
shows (`firmware-save-screens.txt`, from the after run's own `robot-legacy_sim/output.xml`):

| story | the expectation (from the spec model) | the legacy firmware | the Rust model |
|---|---|---|---|
| gen.010 | "Extended public key is saved to the file:\n\n" | 'Saved!', "…to the file:\n\n73c5da0a-84h-1h-0h.txt" | the same as the firmware |
| gen.013 | "File was successfully saved under:\n\n" | 'Success!', "…saved under:\n\nspecter-diy-73c5da0a-0-0.txt" | the same |
| gen.017 | "{{Mnemonic\|Data}} is saved as\n\n" | 'Success', "Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-0.txt" | the same, but the alternation printed |

And the source of the legacy names the file in every save:

- `src/apps/xpubs/xpubs.py:192`: `"File was successfully saved under:\n\n%s" % filename`, title "Success!";
- `src/apps/xpubs/xpubs.py:307`: `Alert("Saved!", "Extended public key is saved to the file:\n\n%s" % filename, …)`;
- `src/apps/bip85.py:133` and `:184`: `"Mnemonic is saved as\n\n%s" % fname`, `"Data is saved as\n\n%s" % fname`;
- `src/keystore/flash.py:220`: `raise KeyStoreError("Recovery phrase is not loaded")`, and `src/keystore/core.py:6`: `NAME = "Keystore error"`.

So #172 moved the port onto the legacy on the save screens, and the ladder shows the Python
spec model lagging behind both. It is not a regression of the port.

## Why, in the source

- The spec's save rows carry the name since #172: `alert.bip85_saved` (`spec/flows/keys.json:209`)
  reads `"{{Mnemonic|Data}} is saved as\n\n{{file}}"`, and `keys.json:56,65,74` and
  `host.json:294` carry `{{file}}` too.
- The Rust model fills `{{file}}` with the name the legacy's own function gives
  (`rust/model/src/saves.rs`: one function per save, cited to the file and line of the legacy).
- The Python spec model has a variable `file`, empty from its defaults
  (`python/specter_harness/spec.py:105`), and nothing in the model sets it when a story saves.
  `template()` fills what it has and leaves the rest visible: that is the alternation printed
  (#208), and that is the empty name.
- No committed story reads the message after a save. They assert
  `screen=alert title=Success buttons=["Close"]` (`tests/robot/generated/divergences_v1.robot:60`),
  which all three executors show. So the gate is green on every leg, and only the generated tier,
  which compares whole snapshots, saw it.

## The nightly tier, on the same tree

Green three times: 60 tests, 60 passed, 0 failed on the spec model, on `rust_sim` and on
`legacy_sim` (`tests/robot/nightly`: `recorded_edges`, `research`). `nightly.txt` says how it was
counted: from each leg's `output.xml`, by the status of every test and by the summary.

## What is owed

1. **The Python spec model names the file of a save**, by the same function the Rust model uses,
   and says the text of a keystore error. It is a file that judges (`python/specter_harness/`):
   the owner's word under D1, in a worktree apart. Until then the ladder stays red by these 42
   fields, and a tier generated from the spec model expects a nameless save screen.
2. The alternation `{{Mnemonic|Data}}` printed by both models where the firmware says one word: #208.
3. The alert of an error: Back and no way out in the spec model, OK in the legacy: #194.

## What this note does not say

- Nothing of the board: the two legs are simulators. The firmware's build and its size are
  another record's.
- The `popup` and `response` differences are not explained here, only shown to be the same
  before and after.
- The before side ran without its three Robot legs (3 minutes against 17): the comparison of
  those legs is against the counts recorded before, not against a run of this session.

## Added at 11:45Z: the two runs of #223, the same tier on the head and on the parent

The coordinator `w16:p4N`, after the merge of #223 (the unit of #188, `0ed9aed` on `main`). The
change of #223 is under `spec/` and in the stories, so the ladder ran on its head. The tier it made
is not the one of this note (the tier is made from the tables of the moment: five commits on `main`
since `2fc4e42`, and the exploration reached 277 stories where it reached 207), so the same tier ran
on the parent too: the two sides are compared on one set of stories.

| side | commit | tree | run (UTC) | robot legs |
|---|---|---|---|---|
| the head of #223 | `ed59d46` | `9beafd51c07b76fa3032745ee631fa48550a3732` | 10:55:27 to 11:15:08 | all three |
| the parent | `0b5a7a1` | `7bedd2267b15fe68fe2a098e89dfd8b1e5ed2b14` | 11:22:15 to 11:26:57 | `legacy_sim` skipped |

`tools/specgen/verify_tier.py --build-sim`, each side in a worktree of its own with its own venv and
build directory, on ai-legion; the parent with `--stories` and the tier of the head. The evidence of
each side is beside this note, as the tool wrote it: `after-ed59d46/` and `parent-0b5a7a1/`
(`report.md`, `rust-divergences.txt`, `snapshot-parity.txt`).

| | the parent, `0b5a7a1` | the head, `ed59d46` |
|---|---|---|
| tier | 277 stories, 2,982 steps, 52 replayable on the firmware | the same tier |
| Python model, every story replays | 0 integrity errors, 0 of 437 failed | 0 integrity errors, 0 of 441 failed |
| Rust model against the stories' expectations | 53 differing | 53 differing; the same lines |
| whole snapshots against the Python model | 137 differing fields in 76 stories | the same 137 lines |
| by field | buttons 1, message 61, popup 43, response 16, title 16 | the same |
| Robot spec | 51 of 52 passed | 51 of 52; the same story failing |
| Robot rust_sim | 42 of 52 passed | 42 of 52; the same ten failing |
| Robot legacy_sim | not run | 31 of 52 passed |
| what the committed stories fire | 147 of 319 transitions, 79 of 111 states | 153 of 319 transitions, 81 of 111 states |

Both sides exit 2: the models disagree, as before. **The change of #223 moved nothing between the
models**; it fires six transitions and two states more. The nightly tier on the head is green three
times: 60 tests, 60 passed, 0 failed on each executor (`nightly-223.txt`).

**The class `title` is new to this record, not to `main`.** Sixteen fields in four stories
(`gen.010`, `gen.062`, `gen.121`, `gen.172`): after `addwallet Legacy` on the screen of the wallet
`Default`, the spec model shows the menu of `Legacy`, the Rust model the menu of `Default`, and the
firmware `Default` too. The parent has the same sixteen lines, and the tier of the run above had no
such story. Filed as #226.
