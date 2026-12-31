# Robot regression candidates from minimized counterexamples

`robot_regress.py` turns a **confirmed and minimized** finding of the differential run into a
**candidate** Robot regression test in the repository's story schema — never into a test. The
candidate is validated by the unmodified `tools/validate_spec.py` and rendered by the unmodified
`tools/gen_robot.py`; it is written under `tests/robot-candidates/<profile>/` (or `--out-dir`),
never under `tests/robot/`; a human promotes it through the gate. Lane SPECTER-DIFF-FUZZ
(specte-rs#442, amperstrand-ops#761). Standard library only, Python 3.11+.

## Commands

```
python3 tools/differential/robot_regress.py from-finding --rows shrink.jsonl --profile specter-diy [--all] [--minimized] [--out-dir D]
python3 tools/differential/robot_regress.py validate --dir D
python3 tools/differential/test_robot_regress.py -v
```

* `--profile specter-diy|seedsigner` — the story carries it (`profile`, the tag `specter_diy` or
  `seed_signer`, the default out dir). An unknown profile exits non-zero before anything is read.
  Under `seedsigner` a row is mapped only for a mode that profile's table names **and** the spec
  model holds; this tree's `spec/flows` has no SeedSigner state (the frontend lands with
  specte-rs#642–#649), so every row is refused under it today, by name.
  `touch.py --profile seedsigner` (the both-frontend touch tier, README "The profiles of the touch
  tier") does not change this: its modes are the SeedSigner UI's screens reached from Home by taps
  (`home`, `seed.load`, `seed.mnemonic.entry`, …), none of which is a state of `spec/flows`, so its
  rows are refused here by the same rule — `not expressible: mode … is not a screen of the seedsigner
  profile in this tree's spec model` — until the frontend's states are in the spec model and listed
  in the profile's table. Its table stays empty on purpose: a mapping that does not apply is not made.
* `--all` — `INDEX.md` lists every refused row instead of one line per reason.
* `--minimized` — the caller's attestation that rows without a shrinker's proof were minimized.
  It is written into every header as *ATTESTED by the caller, not by a shrinker*. Nothing else is
  attested by it: confirmation is never attested.
* `--out-dir` — default `tests/robot-candidates/<profile>`. A directory under `tests/robot/` is
  refused.

Outputs, byte-identical for the same rows: `D/<signature>.story.json` (the story, with
`$comment`, `profile`, `candidate` metadata), `D/<signature>.robot` (a `*** Comments ***` header,
then the suite `gen_robot.render_suite` renders), `D/INDEX.md` (one line per candidate and per
refusal: signature, invariant, profile, source rows, verdict). The signature is
`rr-<16 hex>` = sha256 of (profile, kind, verdict, mode, the mapped steps) — two rows with one
finding are one candidate whose `source rows` counts them. No time, no absolute path, no seed.

`validate --dir D` runs the validator's own `integrity` and `replay` (the two functions its
`main` is judged by in `gate.sh`) on the candidate stories in place of the committed ones, and
asks whether every `.robot` is what the generator renders for the story beside it. Exit status and
last line as the gate judges `validate_spec.py`: `integrity errors: N, stories failed: F/M`, M ≥ 1.

## The rows it reads

JSON lines (or one JSON array). Supported shapes, and the fields each must carry:

| shape | recognised by | confirmed by | minimized by |
|---|---|---|---|
| `touch.py shrink` output | `shrunk` + `row` (dict) | the inner row's `verdict` | `shrunk: true` and `events == row.case.events` (`touch.py:380-408`) |
| `touch.py check` row | `kind: touch_seq` + `case` | `verdict` | nothing — needs `--minimized` |
| corpus entry (`corpus.py`, `corpus.jsonl`) | `signature` + `origin` | `status: confirmed` | `origin.minimized: true` (`corpus.py:285`, set by `corpus.py add --minimized`) |
| `corpus.py replay` row | `corpus` + `case` | — refused: it carries `id, kind, case, corpus` only (`corpus.py:424`) | — |
| run row of another kind | `kind` + `verdict` | — refused: asked of one function on each side | — |

The touch row inside (`touch.py:364-365`): `id`, `kind: "touch_seq"`, `mode`, `case`
(`case.boot.state`, `case.boot.vars`, `case.events`), `port` (`port.trace`, one reading per
event plus the boot reading, `rust/board/device/examples/touch_seq.rs:239-245`: `step`, `event`,
`pointer`, `screen` = the console's screen event with `template` and `title`,
`widgets.buttons[].text/enabled`, `said` = the acks), `verdict`, `invariants`.

A verdict confirms when it is `divergent`, or `invariant:<name>` (the port broke a property
alone, `touch.py:317-327`), or the entry's status is `confirmed`. Refused as **not confirmed**:
`parity`, `unreachable-input`, `out-of-domain`, `oracle-gap`, `driver-gap`, `not-run`, a row the
ledger claims (`known`), and `port-crashed`/`legacy-crashed`/`port-panic` (a harness error until
run again). A `*-mismatch` verdict of one run is not a confirmation: the corpus confirms by status.

## What maps, and what is refused

A story step is an action (`pin`, `click`, `text`, `digits`, `key`, `host`) and what the user sees
after it (`screen`, `title`, …; `python/specter_harness/expectations.py:38-78`).

| of the touch row | becomes | refused with |
|---|---|---|
| `down{button}` at `center` + `up` | `click` on the button's text | a tap at a corner or a pixel in/out: `not expressible: … not its center` |
| `down{key}` of one digit, not on a PIN screen | `digits` | on a `PinScreen`: `a story enters a PIN whole` |
| `down{key}` of one printable character | `text` | a private-use glyph that is neither delete nor enter |
| `down{key}` in the delete set or `\uf00c` | `key` | — |
| a `poll` while no finger is down | nothing (listed in the header) | while a finger is down: `that reading ends the tap` |
| the reading after the lift | `expect: {screen: template, title}` | a reading without template or title |
| any `clock` | — | `the story schema has no wait, and the settle after boot decides whether a press counts` |
| `move`, `reset`, `host`, `console`, a raw `x,y`, two downs, an up without a down, a finger left down | — | `not expressible: …` |

Invariants (`touch.py:246-314`): `disabled-clicked` maps — the tap on the button the screen
held disabled, expecting the screen **before** it to stay (the correct behaviour, never the
observed one). `pin-unmasked`, `delete-grows`, `digit-length-jump`, `tap-without-press`,
`digit-routed-as-key`, `reset-kept-state`, `masked-area-leaks-content` are refused: the schema
has no expectation for a mask, a length or a fingerprint, no pointer, reset or ack step. An
unknown invariant is refused by name. Fingerprinted values (`areas[].print`) are never copied.

**The spec model decides.** The mapped story is replayed by `validate_spec.replay`; a story the
model cannot walk is refused with the model's own words (`the spec model refuses the story: …`).
Today the model follows a click on a disabled button (its flow rows do not read `enabled`), so a
`disabled-clicked` candidate is refused wherever the button's row navigates — the honest outcome:
the model and the correct device disagree, and a candidate must not be emitted on a guess.

## Secrets

Boot variables named `pin`, `pin_tmp`, `mnemonic`, `passphrase`, `seed`, `recovery_phrase`,
`words` are dropped from `setup.vars`. Before anything is written the story is held against every
secret value the row holds and against every word run shaped like a mnemonic (but the test
mnemonic) and every key-like string; a hit refuses the row.

## How a reviewer promotes a candidate

1. Read `INDEX.md`; open `<signature>.story.json`. The header says the finding, the profile, the
   row shape, how minimization is proven (or that it is attested), and the harness events that
   were not rendered.
2. Check the finding against the trace of the source row: the steps are the shrunk sequence's
   taps, the expectation of the finding step is the invariant's statement.
3. The story starts at `setup.state` = the touch tier's boot mode. The Robot executors boot a
   device to `boot`; prepend the path from boot (the committed stories all start there) or say
   why the mode is where the device boots.
4. Move the story into `spec/stories/<file>.json`, run `tools/validate_spec.py`, then
   `tools/gen_robot.py` and commit the generated suite under `tests/robot/generated/`; the gate
   (`tools/gate.sh`) judges it on every target. Drop the `candidate` tag and the `*** Comments ***`
   header on the way: they say "not reviewed".
5. Reference the finding's signature (`rr-…`) and the corpus entry in the commit.

## Limits hit, and open questions

* **No mask or length expectation** in the story schema: `pin-unmasked`, `delete-grows` and
  `digit-length-jump` — the three invariants about content — cannot become stories until
  `expect` gains one (a schema change, outside this package).
* **No wait**: every tap of a shrunk touch finding is preceded by the settle clock (400 ms after
  the first reading, `touch.py:149-155`), and a story cannot state it. The tool refuses the clock
  rather than absorb it: absorbed, a `disabled-clicked` candidate would pass on a device that
  merely refused the press as stale. A `wait` action, or the owner's ruling that the settle is
  the keywords' own, unlocks every such row.
* **The model clicks disabled buttons**: see above.
* `setup.state` ≠ `boot` is replayed by the model; whether a Robot executor can start there was
  not verified on this branch.
* Under `seedsigner` nothing maps until the frontend's states are in `spec/flows` and listed in
  the profile's table.
