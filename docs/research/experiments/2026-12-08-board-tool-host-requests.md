# E11: the board tool judges a request of the host and a text entry (GEN-029); what the tier's `backup` request turned out to be

Date: 2026-12-08, 19:03 to 20:35 UTC. Lane: research (generative migration); the review of
pull request #40 in the same cycle. Backlog: GEN-029, GEN-030, GEN-013, GEN-026.

## Question

1. Can the board tool (`tools/run_stories.py --target serial`) send a request of the host over
   the console of the port, and judge its answer, so that the 131 steps the board left unjudged
   in E10 are judged on hardware?
2. Why does the tool trip on a text entry on the port? E10 wrote `KeyError: 'text'` and blamed
   the port's report of its keys.
3. From the review of #40: why do 30 steps of the generated tier differ between the two models
   with #40, where none differed before it?

## Method

- Read where a story step goes: `rust/board/device/src/session.rs` (the device has carried a
  request of the host since #25: `{"cmd":"host","request":..,"confirm":..}`; with a label the
  request is driven to its end by tapping that label on every screen of it, and the answer is
  the `host` event's `result`), `python/specter_harness/device.py` (`host_query` goes through
  `self.usb.query`, which is `None` on the board), `tools/run_stories.py` (no step of the host;
  the answer never passed to the expectation), `python/specter_harness/expectations.py`
  (`check_expectation` takes the answer as an argument).
- Reproduced question 2 on the loopback of the device crate, the example that is all console,
  built for the host from `main` and driven through a pseudo-terminal: gen.003 passes 15 steps
  and stops at its text step with the traceback kept.
- Changed five files (the list is in the pull request): the board driver has an object for the
  request of the host; the story tool has the step and judges the answer; the crawler's step
  table; a console server for the loopback; the generator's requests.
- Measured on the loopback: the 36 firmware-replayable stories of the tier, the file of E10
  (buttons by presence), through the story tool as it is pointed at a board.
- Asked the same requests by hand to the spec model (its one-shot path, the one the generator
  uses), to the device crate over its console, and read what the legacy does at `8eab8c3`.

- Regenerated the tier with the corrected generator (cold, 6 min 20 s) and ran the whole ladder on
  the new file, to measure what the change does.
- Measured on the board: the seat `f469-specter-film` taken at 20:14:08 UTC and released at
  20:35:22 UTC under this lane's name, after the mission lane's series of fifteen soak runs had
  ended; the same file and the same command as on the loopback, against the image the mission
  lane had left on the board (its v6, with the real wallet), no write to the flash. The run was
  read line by line while it ran (lesson 2.16).

## Result

### On the loopback (the device crate of `main` `fc23409`, #40 in)

36 stories, 506 steps: **398 steps judged; 24 stories pass, 5 fail, 7 are skipped at the step
that needs an SD card, none is left unjudged** (E10, on the board: 375 steps judged, 22 pass,
0 fail, 14 not judged). 651.8 s; 6.8 to 55.8 s a story, median 11.8 s.

- Text entries are typed and judged: gen.003 passes 17 of 17 steps, gen.006 34 of 34.
- The five stories with a request of the host are judged, and fail at that request, on the
  screen after it:

| story | the request, as the story sends it | what the device answered | the story expects after it | the device shows |
|---|---|---|---|---|
| gen.002 | a recovery phrase, Confirm | `success` | `mnemonic_prompt` "Imported mnemonic:" | the menu |
| gen.026 | `addwallet Legacy&…`, Confirm | `success` | `wallet_confirm` | the menu |
| gen.027 | `addwallet Legacy&…`, Cancel | `error: User cancelled` | `wallet_confirm` | the menu |
| gen.029 | `addwallet Foreign&…`, Confirm | **`success`** | `prompt` "Warning!" | the menu |
| gen.030 | `sign <PSBT>`, Cancel | `error: User cancelled` | `transaction` | the menu |

In all five, the errors are the screen and the title after the request and nothing else: where
the story expects an answer, the answer matched.

### On the board (the mission lane's image v6, the port with the wallet)

The same file, the same command, against the board: **398 of 506 steps judged; 24 stories pass,
5 fail, 7 are skipped for the SD card, none is left unjudged**: the loopback's result, story for
story. 730.3 s; 6.8 to 60.3 s a story, median 13.3 s. The five failures are the five of the
table, at the same steps, with the same two errors each; the answers are those of the table.
E10 this afternoon, on the same board with the same image and the tool of before: 375 steps
judged, 22 pass, 0 fail, 14 stories not judged.

### The tier regenerated with the corrected generator, on the whole ladder

The exploration ran whole (202 stories, 2,471 steps, 0 integrity errors). Sixteen stories
changed, all among those with a request of the backup kind: the ten bare `backup` steps are
gone, fifteen steps carry `bip39: <phrase>` (in place of the bare recovery phrase the spec model
takes for the same thing), and gen.028 is a story the firmware can replay (37, was 36).

| check | tier of before (with #40) | tier regenerated |
|---|---|---|
| steps on which the Rust model differs from the stories | 30, all the bare `backup` | **15, all `bip39:`** (Python "Imported mnemonic:", Rust "Load this mnemonic to memory?") |
| fields of the whole snapshots that differ, after a step | 52 in 11 stories | 52 in 11 stories |
| fields that differ while a request is open | 0 of 66 frames | 45 of 56 frames in 11 stories (the same `bip39:` requests) |
| transitions the stories fire, with the tier | 178 of 272 (152 of 177) | 176 of 272 (150 of 177) |
| mutants killed by the tier: by presence / with whole lists | 11 of 14 (afternoon's run) / 13 | 11 of 14 / 13 of 14 |
| Robot, the firmware-replayable stories: spec, rust_sim, legacy_sim | 35 of 36, 35 of 36, 17 of 36 | 36 of 37, 35 of 37, 18 of 37 |

- The legacy firmware itself, on its simulator, shows "Load this mnemonic to memory?" for
  `bip39: <words>` (gen.002's failing line on `legacy_sim`): measured, where it was read from
  the source before. The Rust model with #40 shows the same; the spec model does not: GEN-030.
- The two transitions not fired any more are the backup prompt's own (`prompt.backup`, Cancel
  and Confirm), and its state is not seen any more: the spec model reaches that prompt only
  through a request the legacy refuses. No mutant is lost.

### The same requests, asked by hand

| request | spec model, one-shot path | device crate over its console (`main` `fc23409`) | the legacy at `8eab8c3`, from its source |
|---|---|---|---|
| `backup` | `prompt.backup` "Load this mnemonic to memory?"; `success` / `error: User cancelled` | `error: Can't find matching app for this request:\n\n b'backup'` | no app claims it: `src/apps/backup.py` has `prefixes = [b"bip39:"]`; one word is no mnemonic; `HostError` (`src/specter.py`, before line 707) |
| `bip39: <12 words>` | `mnemonic.imported` "Imported mnemonic:", no answer, for Confirm and Cancel alike | `prompt.backup`; `success` / `error: User cancelled` | `prompt.backup`; `success`, or `error: Application error: Invalid mnemonic!` |
| `set_mnemonic <12 words>` | `prompt.set_mnemonic` (the spec's table lists it: "root, cross-app only") | `success`, for Confirm and Cancel alike | a call between apps with the root as the app (`cross_app_communicate`); from a host no app claims it |
| `fingerprint` | `73c5da0a` | `73c5da0a` | `src/apps/xpubs` |

## Reading

- Question 2: the fault was in the crawler's step table, `tools/crawl_legacy.py`. The condition
  admitted a step named `text` (the stories' name) and the map it looked the name up in spelled
  it `type`; the crawler's own scripts spell it `type` and were refused by the condition. Either
  name raised `KeyError`/`ValueError` before anything reached the device. E10's line about the
  port's keys was wrong: a cause written from the message, without a reproduction. Corrected
  below, in E10's own text.
- Question 1: the device's request needs no change in the firmware: #25 brought the command.
  What lacked was the harness's side, three gaps: no object to send it from, no step in the
  story tool, and the answer never judged. With them, the board judges a request of the host in
  the second it takes.
- The five failures are GEN-026 seen from the device. The stories come from the spec model's
  one-shot path, which ends a request on the screen the request opened, popup still up; the
  port answers and closes it, as the legacy does: `await show_fn(scr)` returns and the prompt is
  gone (`maybe_import_mnemonic` in `src/specter.py`; `src/apps/backup.py`). Nothing in the five
  failures is a defect of the port.
- `gen.029`, open since 12-07: a wallet whose key is not the device's is added when the user
  confirms both its screens; the device answers `success`. On the device the request has two
  screens and the label is tapped on both; the spec target still fails the story on its answer
  (GEN-013: the spec model's second path leaves the answer unset).
- Question 3: the 30 steps are one request, the bare `backup`, in five stories (gen.028, 065,
  110, 145, 200), Confirm and Cancel. The bare word is not a request the legacy knows: it came
  from a literal in the generator of the tier (`host_templates` in `tools/specgen/explore.py`),
  and the spec model answered it because it names a command by the first word of the request
  being the command's id (`python/specter_harness/spec.py`, lines 659 to 662). #40 is the first
  model to refuse it, as the legacy does. The generator now offers `bip39: <phrase>`; the
  stories with `set_mnemonic` are marked model-only, as the legacy's rule says. The spec model's
  rule is in a file that judges: GEN-030, the owner's word.

## Limits

- The tier the ladder measured is the file of before the generator's change: it still carries
  the bare `backup` in ten steps. The next generation of the tier carries `bip39:`.
- The loopback is the device crate of `main`: the port without the wallet. The board's image is
  the mission lane's build (below).
- The five failures are read against the legacy's source, not measured on the legacy's
  simulator: that executor cannot drive a request of two screens (GEN-013).
- Buttons are judged by presence, as the tool does (E10).
- The board's image is the mission lane's build of its branch, not `main`'s: its identity
  reports no firmware digest and no git commit, so "which build" is known by the lane's own
  records, not by the board.

## What went wrong in this cycle (this lane's)

- A cause was recorded in E10 from a message alone. It took ten seconds on the loopback to find
  the real one.
- The ladder for #40 was given the tier with whole button lists, and its firmware step printed
  0 of 36, which is no result: the firmware lists the keys of its keyboards among the buttons.
  The run's own report said "buttons as subset" of that file. The ladder now reads what the
  stories compare from the stories, and says so.
- Three commands of mine failed on their own text before they ran (a pattern that matched its
  own command line; `-offline`; a `pip` that was not there and ran `install` instead). None
  changed anything outside the worktree.
