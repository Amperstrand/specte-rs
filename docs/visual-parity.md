# Visual parity: what the two firmwares show, compared mechanically

The visual differential testing of specte-rs: a tool that shows, at every step of every
story, what the legacy firmware (Specter-DIY) and the port draw on the panel, measures the
differences, names a class for each screen, clusters the differences by their likely cause,
and lays them out for a decision. It is the third plane of parity after behaviour
(`docs/parity.md`, the hard gate) and the research that said what look-and-feel is for
(`docs/research/screenshot-golden-ui.md`, `docs/visual-ab.md`).

The doctrine is unchanged by this tool: **behaviour is a hard gate, look-and-feel is a soft
gate, and rendering is free** (the fonts first of all). Nothing here judges the work:
`tools/gate.sh` does. A class is a finding for a person, and an accepted divergence is a
decision recorded with its reference. The tool never accepts one, and never changes a pixel.

What it was built for, and what it is checked against: a review that costs a person (or a
model) a line per cluster instead of 1700 pairs of images; and a self-check that puts defects
into real captures on purpose and holds what the tool says against what it must say.

## 1. The method

```
capture   both implementations, every step of the stories: one PNG at rest per step, with the
          device's own account of the screen (the snapshot), the elements it says it draws, and
          the provenance of the capture; what a new run needs and whose inputs did not change is kept
compare   every pair of captures of a step: the measures (pixels, elements, colours, contrast,
          texts, controls, security fields, QR codes), the class, and a triplet image; the measures
          are kept by content (the two captures, the policy, the tool), so that a screen measured once
          is not measured again
cluster   the findings, by cause: one cluster per (measure, code, screen, what), with the most
          severe class it decided as its priority; reconciled with what the spec already records
causes    the causes behind the clusters: a row the port does not draw, a value not put into a
          text, the letters of another size; each with where to look (the spec's row, the port's
          function, the obligation), whether it is the port's or the legacy's, and its root
calibrate the causes held against screens whose answer is known (a defect of the port, a failure
          of the legacy, a harmless difference): a known defect not found is said
repro      a package per cause: the screen, the rule it breaks, where to look, and a story to run
          again when the cause is said to be fixed
history   one entry per revision: the classes by kind, the causes, what was fixed and what is new
explore   the transitions of the spec into the states no story exercises, taken as candidates
atlas     one folder, opened from the disk: the clusters, every screen, the two originals
decide    a person: a defect to fix, a divergence to accept with its reference, or a tool problem
```

### Commands

```sh
uv pip install --python .venv/bin/python -r tools/visual/requirements.txt     # once (docs/research/visual-diff-tooling.md)
.venv/bin/python tools/visual.py capture --all --repeat 2 --workers 6     # both executors, runs r1 and r2; again: what changed only
.venv/bin/python tools/visual.py compare --all --workers 6            # from nothing ~10 min, again seconds (section 9); results-*.jsonl
.venv/bin/python tools/visual.py compare --a legacy_sim@r1 --b rust_renderer@r1 --repeat-run r2 --stories crawl.009   # a selection
.venv/bin/python tools/visual.py causes --priority 0                  # the causes: build/visual/causes.json (~7 s)
.venv/bin/python tools/visual.py calibrate                            # against the known: build/visual/calibration.json
.venv/bin/python tools/visual.py history                              # an entry per revision: build/visual/history/
.venv/bin/python tools/visual.py repro all --priority 0              # a package per cause; `repro K-... --check` runs its story again
.venv/bin/python tools/visual.py explore --limit 16                   # the states no story exercises, as candidates captured and compared
.venv/bin/python tools/visual.py atlas --limit 60                     # ~45 s; build/visual/atlas/index.html
.venv/bin/python tools/visual.py clusters --priority 0
.venv/bin/python tools/visual.py packet C-...                         # a cluster: the rules, the screens, one image
.venv/bin/python tools/visual.py validate-policy
.venv/bin/python tools/visual.py self-check                          # the mutations: ~80 s, exit 1 on a failure
.venv/bin/python tools/visual.py scorecard                           # what a session pays and gets: build/visual/scorecard.json
.venv/bin/python tools/visual.py framebuffer --run t1 --stories crawl.009   # what a dump of the panel costs on the console (no board)
.venv/bin/python tools/visual.py status
.venv/bin/python tools/visual/test_visual.py                         # the unit tests (57, 6 s, no capture needed)
.venv/bin/python tools/visual.py photo --profile near --executors rust_renderer   # synthetic photographs
```

`capture` needs the loopback console binary (`SPECTER_VISUAL_LOOPBACK`), the legacy oracle
(`SPECTER_LEGACY_ROOT`) and the netns of the harness (`tools/netns-exec`); the rest runs on
the captures alone, off line. Everything it writes is under `build/visual/` (git-ignored; 231 MB
for the full run of 2026-12-26: captures 98 MB, triplets 68 MB, atlas 65 MB).

### Artifacts

| what | where | schema |
|---|---|---|
| captures | `build/visual/captures/<executor>/<run>/<story>/{manifest.json,steps/*.png}` | `specte-visual-capture/1` |
| results | `build/visual/results-<kind>-<a>-<b>.jsonl`, one record per screen (and per host screen); a selection of the stories (`--stories`, `--file`) writes `...-partial.jsonl` and leaves the run's file alone | `specte-visual-result/1` |
| triplets | `build/visual/triplets/<story>/<phase><NNN>[_k].png`: legacy, port, the differences; a comparison other than the run's (a candidate, a photograph, two captures) adds `__<kind>__<a>-<b>` to the name | |
| atlas | `build/visual/atlas/{index.html,results.jsonl,clusters.json,p0-clusters.json,checkpoint.json,sheets/}` | `specte-visual-atlas/1` |
| packets | `build/visual/packets/<cluster or story>.png`: the crops of what differs, both sides | |
| self-check | `build/visual/self-check.json` | `specte-visual-self-check/1` |
| the cache of facts | `build/visual/cache/facts/<xx>/<key>.json`: a key is the digests of the two captures, the policy's thresholds, the kind, the phase and the tool | |
| causes | `build/visual/causes.json` | `specte-visual-causes/1` |
| calibration | `build/visual/calibration.json` (the cases: `tools/visual/calibration.json`) | `specte-visual-calibration/1` |
| repro packages | `build/visual/repro/<K-id>.{json,png}`; the story to run again: `build/visual/stories/repro-<slug>.json`, captured into run `repro` | `specte-visual-repro/1` |
| history | `build/visual/history/<name>.json` | `specte-visual-history/1` |
| exploration | `build/visual/explore.json`; the candidates taken, kept out of the stories: `build/visual/candidates/` | `specte-visual-exploration/1` |
| scorecard | `build/visual/scorecard.json` | `specte-visual-scorecard/1` |
| policies | `tools/visual/policy/{framebuffer-v1,optical-v1,accepted-divergences}.json` | `specte-visual-policy/1` |

A capture's manifest carries, per step: the action, the snapshot of the device, the stable
image (`png`, `sha256_file`, `pixels_sha256`, `frame_sha256`, `frame_runs`, `frame_ms`,
`probe_changed`, `seq`), the transition image, the host screens, and what the story expected
of the step. A record carries the measures (`pixel`, `layout`, `color`, `legibility`,
`semantic`, `field_diff`, `qr`, `repeat`, `left_out`), the class with its `codes` and
`reasons`, and every finding by measure, whatever the class came to: a screen has one class
(the most that matters) and may have findings of several measures, and a cluster is made of
findings, not of classes.

## 2. The measures, and the thresholds

Four kinds of comparison, one policy each decides in:

| kind | what is held against what | policy | pixels decide |
|---|---|---|---|
| `legacy_vs_port` | the legacy oracle against the port | framebuffer-v1 | no: the fonts are free; reported |
| `port_vs_candidate` | the port against a candidate of the port | framebuffer-v1 | yes |
| `same_implementation` | two captures of one implementation | framebuffer-v1 | yes (does it repeat?) |
| `optical` | a render against a photograph of the panel | optical-v1 | yes, after rectifying and aligning |

`framebuffer-v1.json` (why each figure is in the file): pixelmatch at a perceptual threshold
of 0.10 with anti-aliasing detection; a budget of 3% of the pixels changed and SSIM at least
0.95; a thing at the same place within 8 px; a block of another size beyond 10% of its
width; a line of text in another size of font beyond 15% of its height; a colour without a
counterpart nearer than ΔE2000 5; text standing out from its background at 4.5:1 at least
(WCAG AA). `optical-v1.json`: 0.20, 2%, 0.90, 3 px, 10%, 15%, ΔE 12, 3:1, and what a
photograph costs besides (section 6).

How wide a line of text came out is not judged between the legacy and the port (the font's);
it is judged everywhere else: a candidate, two captures of one implementation, a photograph,
where a line that is not as long as it was has lost its end.

## 3. The classes, in the order the questions are asked

| class | question | examples |
|---|---|---|
| `INVALID_CAPTURE` | can this be compared as the panel it says it is? | another resolution; one colour only |
| `FUNCTIONAL_DIFFERENCE` | did one side fail the story? | an action raised on one side |
| `MISSING_SCREEN` | is the screen there on both sides? | the story stopped earlier on one side |
| `UNMATCHED_STATE` | are the two on the same screen of the spec? | another template on one side: `pin` on a, `menu` on b |
| `NONDETERMINISTIC_CAPTURE` | is the screen one thing to compare? | it moves by itself (over 200 px); two captures of one implementation differ |
| `SECURITY_CRITICAL_DIFFERENCE` | is a security-critical thing different? | the screen, the title or the message of a security-critical screen; a control; a security field; what the code decodes to; on such a screen, where the pixels decide, any pixel changed (`security_changed_ratio_budget`: 0 under framebuffer-v1, where the render is one thing every time); a line of text changed there, where the fonts are not free to differ |
| `SEMANTIC_DIFFERENCE` | is something else said, or can something else be done? | a text, a control, their order; an expectation of the step not met on one side; on a security-critical screen, with `security_template` in the codes |
| `LAYOUT_DIFFERENCE` | is something elsewhere, of another size, not there? | `moved`, `resized`, `font_size`, `a_only`, `b_only`; text that does not stand out on one side |
| `COSMETIC_DIFFERENCE` | only the colours? | the bar of state: (5,165,199) against (0,202,241) |
| `NEEDS_REVIEW` | beyond the budget, and nothing names it | |
| `EXACT_MATCH`, `WITHIN_TOLERANCE` | the same, to the pixel; the same within the policy | |
| `ACCEPTED_DIVERGENCE` | is this difference a recorded decision? | an entry of `accepted-divergences.json` |

## 4. What is drawn at random, or moves by itself

Between the two runs of one implementation (`r1` against `r2`) the pixels that moved are
found and masked on both sides, and the texts and security fields that moved between the two
snapshots (`moved_between`) are left out of the comparison of texts: a PIN pad in another
order, a mnemonic drawn at random, an address of a random key. What moved is reported
(`repeat`, `left_out`), never judged. A screen that moves by itself between two captures a
moment apart over 200 px is `NONDETERMINISTIC_CAPTURE` (the legacy simulator's progress
screens: 1073-1182 px; the port's captures are still); under that it is a caret (62 px on the
legacy simulator's input screens), said in the reasons and otherwise judged.

A popup the host asked for is judged as the screen it is, under its own template: a
transaction to sign is a screen where a difference is security-critical, whatever the screen
underneath it is. The capture keeps what the device said of it (`snapshot`, `template` of the
host screen) since 2026-12-26; a capture of before kept only the kind of screen the device
calls it, and its popups are judged by the pixels and the elements under the template that
kind names (`POPUP_TEMPLATES`, `tools/visual/compare.py`). A frame between two screens is
compared when both sides kept one; what one side kept alone is said on the record of the
screen at rest (`transition_only`) and is no screen missing.

## 5. Accepting a divergence

`tools/visual/policy/accepted-divergences.json` is changed by a person, or by an agent on a
person's explicit instruction. An entry is a decision:

```json
{"id": "menu-font", "reference": "#NNN in Amperstrand/specte-rs", "decided_by": "the owner",
 "date": "2026-12-26", "reason": "the port's pixel font against the legacy's FreeFont: rendering is free",
 "match": {"kind": "legacy_vs_port", "reason_codes": ["font_size"], "templates": ["menu"]}}
```

`validate-policy` refuses an entry without a reference, a decider, a date, or a `match`, and
`reconcile` never takes a known divergence of behaviour (`tools/differential/known_divergences.json`,
which is about verdicts under a tag) or a stand-in for a decision about a look: both are shown
as *related*, and neither accepts anything. A threshold is never moved to make a difference
go away; a measurement that says a figure is wrong goes into the policy's `why` with the
figure.

## 6. The optical path (synthetic photographs, to be confirmed on the panel)

`tools/visual.py photo` makes a photograph of every captured screen without a camera: the
screen in a dark case, off centre, sheared a little, blurred, noised, with its exposure and
white balance moved and a spot of glare (`tools/visual/photo.py`; profiles `near`, zoom 1.3,
and `far`, zoom 3.4). `compare --kind optical` finds the panel on the rows and columns that
cross it (the median of three of each), rectifies it, aligns it to the whole pixel by phase
correlation, softens both sides by 1.2 px (a render has edges of one pixel that no lens
gives), leaves the codes out (their pixels are not what is judged; what they decode to is),
evens the lighting out, and then measures.

Measured by the self-check of 2026-12-26 (`tools/visual.py self-check`, section 8: the
photographs of three screens of the port, near and far): the same screen and its photograph
differ on 0.16-0.22% of the pixels with SSIM 0.956-0.958; a warning not drawn on 2.33% with
SSIM 0.892. What the policy does with that: the pixels decide (a budget of 2% and a floor of
0.90 stand between the two); the matching of lines does not (6 lines of the same screen
without a counterpart on the other side through the near photograph, none through the far
one, 20 where a warning is not drawn: the softening breaks the thin lines of the pixel font
differently on the two sides); contrast is not judged on a photograph. **Not caught:** a line clipped at
its end (an address that lost its last quarter is `WITHIN_TOLERANCE` through the near
photograph); what catches that is what the code beside it decodes to against the address the
device reports, or the device's own text. The profiles are a model: nothing was photographed,
and the figures are to be confirmed before they decide anything on a device.

## 7. The first full run (2026-12-26)

The report of the run, with what its findings rest on, is
`docs/research/experiments/2026-12-26-visual-parity-first-run/`: 1733 screens of 170
stories; 1075 `LAYOUT_DIFFERENCE` (the floor: the port's pixel font against the legacy's on
every screen with a title), 623 `SEMANTIC_DIFFERENCE`, 32 `SECURITY_CRITICAL_DIFFERENCE` in
8 clusters, 3 `NONDETERMINISTIC_CAPTURE`, no screen missing; 170 clusters: P0 8, P2 66,
P3 96; 57 new, 113 recorded and open, 0 accepted. The two to look at first are the port's:
it does not draw the message of its alerts (About this device; a key stored), and its
snapshot reports the template of the spec with its placeholders.

## 8. What proves the tool sees a defect

`tools/visual.py self-check` puts 12 defects into real captures of the port, one at a time,
and runs them through the pipeline, 20 cases (2026-12-26: 19 passed, 0 failed, 1 skipped, 80 s):

| defect put in | comparison | must get | got |
|---|---|---|---|
| a screen that is not drawn | port against the candidate | INVALID_CAPTURE | ok |
| a capture at another resolution | the same | INVALID_CAPTURE | ok |
| a control 12 px elsewhere | the same | LAYOUT_DIFFERENCE | ok |
| a control of another colour | the same | COSMETIC_DIFFERENCE | ok |
| a control not there | the same | SEMANTIC_DIFFERENCE | ok |
| a title 1.3 times as large | the same | LAYOUT_DIFFERENCE | ok |
| a line run past the edge of the panel | the same | LAYOUT_DIFFERENCE | ok |
| an address clipped (its last quarter) | the same | SECURITY_CRITICAL_DIFFERENCE | ok |
| a warning's text not drawn | the same; the legacy against the port | SECURITY_CRITICAL_DIFFERENCE | ok, ok |
| a code that says something else | the same; the legacy against the port | SECURITY_CRITICAL_DIFFERENCE | ok, ok |
| the title of the PIN screen not saying which entry it is | the same; the legacy against the port | SECURITY_CRITICAL_DIFFERENCE | ok, ok |
| a figure of a transaction with a character not drawn | port against the candidate (a popup the host asked for: a transaction to sign) | SECURITY_CRITICAL_DIFFERENCE | ok |
| the keypad of the PIN screen in another order between two captures (the control) | the port's two captures | WITHIN_TOLERANCE, the keypad left out | ok |
| a screen and its photograph (near; far) | optical | WITHIN_TOLERANCE | ok, ok |
| a warning not drawn, through the photograph | optical | SECURITY_CRITICAL_DIFFERENCE | ok |
| an address clipped, through the photograph | optical | measured | not caught (section 6) |

The unit tests (`tools/visual/test_visual.py`, 57 cases, 6 s, no capture needed) hold the
policy, the semantics (a bech32 address is kept only with a valid checksum), the measures on
synthetic screens (the same screen twice is the same; a moved button; a taller line; ΔE2000
of the two bars; phase correlation; the panel found in a photograph and brought back), the
order of the classes, the clusters, the mutations and the photograph; and since the second
generation (section 9) the elements of the two sides (what is said of a screen, what is
paired, what is drawn twice), the cache of facts, the selection of the stories, a defect put
into the elements of a real screen, which must be caught where a harmless change is not, and
on one screen whose answer is known: its cause with its obligation, the calibration, the history
and the package.

Defects of the tool itself found on 2026-12-26 while the self-check was made to pass, and
fixed; they are the reason it exists. The background of a screen was taken for its most
common colour, which on the menu is the colour of the buttons (54% of the panel) and on a
photograph the white of a code: the menu's title and buttons were invisible to the layout
measure (now the median of the margins). A colour new on one side was not reported when the
other side's colours still had counterparts (now both ways round). The screens of one
cluster were counted once per finding (1038 for a screen with 60 lines off: now once). A
cluster was marked "accepted elsewhere" by a known divergence of behaviour that holds under
one of its stories' tags, whatever the finding (now such a record is related, and accepts
nothing).

## 9. The second generation (2026-12-26)

What the first run cost to review (170 clusters, 655 screens to look at, 11 minutes to compare
again) brought four additions and three measurements. The report, with everything its numbers
rest on, is `docs/research/experiments/2026-12-26-visual-parity-gen2/`.

**Kept by content.** A capture is kept when its inputs did not change (the story, the executor's
binary and its revision, the device's spec); a measured screen is kept by the digest of its two
captures, the policy's thresholds, the kind of comparison, the phase and the code that measures.
`capture --all` again keeps what it can and says how many it captured and how many it kept;
`compare` again reads the facts of every screen it measured before.

**The elements of the two sides.** The captures keep what each implementation says it draws
(the legacy: its simulator's trace; the port: `!widgets`), and `compare` pairs them (by what they
say, then by the row of the spec they lie in, then by kind and place: `tools/visual/tree.py`).
Three rules hold it honest, each learned from a screen: the legacy's trace is what its simulator
*registered*, not all that it draws, so only a text the legacy draws and the port does not, and a
control the port draws twice, decide a class; an element instantiated may be invisible (the
anti-phishing words of the PIN screen before a digit), so the legacy's image as captured is
looked at before a text is said to be drawn; and of a popup or a transition the elements are not
those of the screen at rest, so nothing is said of them.

**The causes, held against the known.** A cluster says what differs; a cause says why and where
to look (`tools/visual/causes.py`): a row the port's inventory says it never draws (and the
obligation that tracks it), a row it never reaches (and that no obligation tracks), a value not
put into a text, the letters of another size at the same nominal size (one root under every
layout cluster), a difference that is the legacy's own. `calibrate` holds the causes against
screens whose answer is known (`tools/visual/calibration.json`): a defect of the port that the
tool does not find, or a harmless difference it calls a defect, is said by name.

**A package to run again.** `repro <K-id>` writes the screen, the rule, where to look and a
story of one step past the shortest prefix that reaches the screen; `--check` runs it and says
whether the difference persists.

**The history.** `history` writes one entry per revision (the classes by kind, the causes, what
was fixed and what is new) and the difference from the entry before.

Measured on 2026-12-26 between 15:15 and 17:35 CET on one host, shared with other sessions (load
average 12–26 during the runs: the figures are of a loaded host, on both sides of the table
where both were taken that day; 568 s of the first generation is of the morning, alone):

| what | the first generation | the second | how |
|---|---|---|---|
| compare, from nothing | 568 s, 8 workers | 640 s, 6 workers | `compare --no-cache`, 1733 screens with their elements, the cache written |
| compare, again | 568 s (the same) | 5 s | `compare` again: 1733 screens read, none computed |
| capture, a run of 170 stories on both sides | 1914 s (310 story-runs) | 2139 s (340 story-runs, the elements in each) | the first capture of `t1`/`t2` |
| capture, after a change to the port's binary | all of it | 797 s (222 story-runs; 458 kept) | the recapture of `t1`/`t2` |
| capture, nothing changed | all of it | 1.0 s | the 340 story-runs of `r1`/`r2` decided kept; an unlocked run compares its inputs per story (2.1 s for the first, the digests of the two binaries) |
| clusters to read (P0+P2) | 74 | 71 of 187 clusters, under 77 causes (54 roots) | `causes` |
| causes of priority 0+1 | 8 clusters (32 screens) | 10 causes (538 screens), all the port's | `causes --priority 0` |
| repro packages | none | 10 (a P0 cause each, 8.6 kB of JSON and an image) | `repro all --priority 0` |
| what proves it sees a defect | the mutations: 19/0/1 | the mutations: 19/0/1; the calibration: 11 of 11 cases agree | `self-check`, `calibrate` |
| compare, the first run with the cache on | every screen computed | 1733 screens are 760 distinct comparisons (the same screen met in many stories): each computed once, the rest read as they came (`r1`/`r2`: 771 computed in 251 s) | a screen's key is the content of its captures and what the devices said of them |

What the same captures say of the tool itself: on `r1`/`r2` (no elements in those captures)
the classes moved on 5 screens of 1733 and nowhere else (security 32 → 27, layout 1075 → 1080):
the wallet policy texts said another way, which are one finding now and decide nothing. On
`t1`/`t2`, with the elements, 547 screens are security-critical where the pixels and the device's
account alone saw 32: the anti-phishing words the legacy draws on every PIN screen, the switch
to 24 words, the address under its code (section 12).

## 10. Limits

- No OCR: a text is known through the device's snapshot. What a device does not report (the
  address on the port's address screen) is seen as pixels and elements, not as text.
- Between the legacy and the port the pixels are reported and do not decide: there the class
  is decided by the device's account and by the elements, and the pixel measures serve the
  clusters.
- `legacy_vs_port` has a floor: every screen with a title is `LAYOUT_DIFFERENCE` (the fonts
  are free). The clusters, by cause, are what to read there, not the count of a class.
- A photograph does not show a clipped line (section 6); the optical profiles are synthetic.
- The capture is of the screen at rest; what is shown for a frame between two screens is the
  `transition` capture, compared when both sides have it.
- What the device says of a popup is in the captures since 2026-12-26 only (section 4); the
  run of that day judged its 11 popups by the pixels and the elements.
- A fingerprint is not among the security fields the tool finds (section 2 of the policy:
  `security_critical_fields`); an amount, a fee, a key, a path and an address are.
- What the stand-ins say the other tools cannot see on a story (`port/obligations.json`,
  85 `STANDIN.*`), this tool cannot see either where it is not on the panel.
- The elements are what each implementation says it draws. Of the legacy that is what its
  simulator registered (a caption drawn by a button's own code is not in it); of the port what
  `!widgets` lists. A pixel that both accounts leave out is seen by the pixels only.
- Two captures of one implementation (`same_implementation`) do not repeat on the screens where
  something is drawn at random by design (the keypad of the PIN screen; a secret the story makes
  at each run): the class says so, and the causes say that it is by design.
- A walk of the states no story exercises reaches a screen of the right kind, not the state
  itself: the captures do not say which state of the spec a step is in, and a screen of the same
  template may be another state (the menus). The harness refuses a control the spec has no
  transition for from the state it is in.

## 11. Reviewing the differences with a coding agent

`tools/visual/review-prompt.md` is the prompt, to be used as it stands: the agent reads the
clusters by priority, looks at one packet image per cluster (the crops of what differs, both
sides: `tools/visual.py packet <C-id>`), establishes the cause from the spec and the two
codes, and hands over a table of proposals (a defect with the file and the line; a divergence
to accept with its reference; a tool problem) and a proposal file for
`accepted-divergences.json`, which it does not write itself. A cluster costs a line, a packet
a picture; the whole P0 list of the first run is 8 lines and 8 pictures.

## 12. The differences of 2026-12-26 that are the port's, seen in the images

From the causes of `t1` against `t1` of the legacy, each looked at in its triplet; for the
owner to decide, not filed by the tool:

| screen | what the legacy shows and the port does not | the port's own account |
|---|---|---|
| `wallet_address` | the address under its code, in groups (`bcrt1q zj262/nq …`): the band under the code is the background alone on the port | the row `message` is unreached; no obligation tracks it |
| `wallet_address` | `Settings` under `Close`: on the port `Close` is above `Settings`, and both are drawn twice (their row of the spec and again below) | the rows `menubtn`, `close` unreached |
| `pin` | the anti-phishing word under the digits (drawn by the legacy from the first digit), and the `using #colour keystore #` subtitle | `rows_not_drawn`: `words`, `subtitle`; two obligations open |
| `mnemonic_new` | `Use 24 words` beside its switch, and the hint under the words | `rows_not_drawn`: `switch_label`, `instruction` |
| `host_settings` | the hint under a setting's label (`control_hint`) | `rows_not_drawn`; an obligation open |
| `derivation_input` | `Back`, and the `m/` before the path | `prefix` never drawn; `Back` not among the controls |
| `menu` (a file chosen) | the section `SD CARD` and its `NO FILES FOUND` when the card is empty | |
| `alert`, `prompt` | a value not put into a text (`{{name}}`; `Message: ____`) | a placeholder in the snapshot |

The legacy's own, not the port's: the `#ff9a00` markup of the PIN subtitle, `Firmware version
unknown` in About (the simulator's environment), a traceback on `legacy_failure`.
