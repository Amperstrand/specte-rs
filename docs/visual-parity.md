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
          device's own account of the screen (the snapshot) and the provenance of the capture
compare   every pair of captures of a step: the measures (pixels, elements, colours, contrast,
          texts, controls, security fields, QR codes), the class, and a triplet image
cluster   the findings, by cause: one cluster per (measure, code, screen, what), with the most
          severe class it decided as its priority; reconciled with what the spec already records
atlas     one folder, opened from the disk: the clusters, every screen, the two originals
decide    a person: a defect to fix, a divergence to accept with its reference, or a tool problem
```

### Commands

```sh
uv pip install --python .venv/bin/python -r tools/visual/requirements.txt     # once (docs/research/visual-diff-tooling.md)
.venv/bin/python tools/visual.py capture --all --workers 6            # both executors, runs r1 and r2 (32 min)
.venv/bin/python tools/visual.py compare --all --workers 8            # ~11 min; build/visual/results-*.jsonl, triplets
.venv/bin/python tools/visual.py atlas --limit 60                     # ~45 s; build/visual/atlas/index.html
.venv/bin/python tools/visual.py clusters --priority 0
.venv/bin/python tools/visual.py packet C-...                         # a cluster: the rules, the screens, one image
.venv/bin/python tools/visual.py validate-policy
.venv/bin/python tools/visual.py self-check                          # the mutations: ~80 s, exit 1 on a failure
.venv/bin/python tools/visual.py status
.venv/bin/python tools/visual/test_visual.py                         # the unit tests (31, no capture needed)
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
| results | `build/visual/results-<kind>-<a>-<b>.jsonl`, one record per screen (and per host screen) | `specte-visual-result/1` |
| triplets | `build/visual/triplets/<story>/<phase><NNN>[_k].png`: legacy, port, the differences | |
| atlas | `build/visual/atlas/{index.html,results.jsonl,clusters.json,checkpoint.json,sheets/}` | `specte-visual-atlas/1` |
| packets | `build/visual/packets/<cluster or story>.png`: the crops of what differs, both sides | |
| self-check | `build/visual/self-check.json` | `specte-visual-self-check/1` |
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
| `FUNCTIONAL_DIFFERENCE` | did one side fail the story? | an action raised; an expectation of the step not met |
| `MISSING_SCREEN` | is the screen there on both sides? | the story stopped earlier on one side |
| `UNMATCHED_STATE` | are the two on the same screen of the spec? | the title is not the title |
| `NONDETERMINISTIC_CAPTURE` | is the screen one thing to compare? | it moves by itself (over 200 px); two captures of one implementation differ |
| `SECURITY_CRITICAL_DIFFERENCE` | is a security-critical thing different? | the screen, the title or the message of a security-critical screen; a control; a security field; what the code decodes to; the pixels beyond the budget on such a screen; a line of text changed there, where the fonts are not free to differ |
| `SEMANTIC_DIFFERENCE` | is something else said, or can something else be done? | a text, a control, their order; on a security-critical screen, with `security_template` in the codes |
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
moment apart over 200 px is `NONDETERMINISTIC_CAPTURE` (the port's progress screens:
1073-1182 px); under that it is a caret (62 px on its input screens), said in the reasons and
otherwise judged.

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

Measured on 12 photographs of three screens of the port (2026-12-26): the same screen and
its photograph differ on 0.04-0.91% of the pixels with SSIM 0.925-0.963; a warning not drawn
on 2.18-2.53% with SSIM 0.876-0.889. What the policy does with that: the pixels decide; the
matching of lines does not (0-15 lines a screen without a counterpart, the same screen or a
warning not drawn alike: the softening breaks the thin lines of the pixel font differently on
the two sides); contrast is not judged on a photograph. **Not caught:** a line clipped at
its end (an address that lost its last quarter is `WITHIN_TOLERANCE` through the near
photograph); what catches that is what the code beside it decodes to against the address the
device reports, or the device's own text. The profiles are a model: nothing was photographed,
and the figures are to be confirmed before they decide anything on a device.

## 7. The first full run (2026-12-26)

Legacy oracle `fa39eb7f9787c59a2a7f47e7970b2f281be606cd` against the port at `e943e53e`
(branch `tools/visual-diff`): 170 stories on two executors in two runs, 680 manifests,
0 capture errors (1914 s with 6 workers for 310 of the 340 story-runs); 1734 screens
compared in 628 s with 8 workers; 168 clusters.

| class | screens | |
|---|---|---|
| LAYOUT_DIFFERENCE | 1070 | the floor: the port's pixel font against the legacy's (a title 17 px against 28 px) on every screen with a title |
| SEMANTIC_DIFFERENCE | 623 | texts beside the content on security-critical screens, controls, punctuation |
| SECURITY_CRITICAL_DIFFERENCE | 32 | 8 clusters, below |
| NONDETERMINISTIC_CAPTURE | 8 | 3 progress screens that move by themselves; 5 xpub screens whose security field is drawn at random between the runs |
| MISSING_SCREEN | 1 | `edge.010` step 5: a transition the port does not show |

By priority: P0 8 clusters (32 screens), P2 60, P3 100. By status: 57 new, 111 recorded and
open (an obligation of the renderer or of a divergence names them), 0 accepted.

**P0, the clusters to look at first** (ids in `build/visual/atlas/clusters.json`):

| screens | what | status |
|---|---|---|
| 9 | `alert`: the legacy simulator crashes on BIP-85 at an index too large ("Something unexpected happened... Traceback ... embit/bip85.py, in derive_mnemonic"); the port shows its own screen | new: a defect of the legacy, recorded in the stories of the divergences |
| 5 | `alert` About this device: the legacy shows "Firmware version unknown / Commit: fa39eb7... / Firmware mode: Simulator / Read protection... / Build type: Unix"; the port draws the title and the button only, and its snapshot reports the message of `spec/flows/core.json` with its placeholders (`Firmware version {{version}} ... {{mode}}`) | new: a defect of the port (the message is neither filled nor drawn) |
| 2 | `alert` Success ("Your key is stored now. Name: My key"): the port draws the title and OK only; its snapshot says `Name: {{name}}` (`spec/flows/keys.json`) | new: a defect of the port |
| 5 | `wallet_address`: the legacy shows "Receiving address 0", the port does not | recorded, open: `UI.wallet_address.row.*` |
| 4 | `wallet_info`: the legacy shows "Policy: Native Segwit single key", the port "Native Segwit, single key" | recorded, open: `UI.wallet_info.row.policy` |
| 5 | `derivation_input`: the legacy has a Back control, the port has not | recorded, open: `UI.derivation_input.row.prefix` |
| 1 | `wallet_address`: the legacy shows the grouped address text; the port's snapshot has no text for it | recorded, open; the port's account of an address screen omits the address (`rust/board/device/src/session/panel.rs`) |
| 1 | `wallet_confirm`: "Policy: Legacy single key" on the legacy only | recorded, open: `UI.wallet_confirm.row.policy` |

**P2, the largest:** the port's "using internal storage" on every PIN screen (373); the
legacy's "Firmware version unknown" in the menu where the port says "1.10.5" (108); the
port-only hint on the mnemonic screen, "Hint: click on any word above to edit it." (111);
lines and blocks of the menu at other places (a line of the legacy's menu unmatched on 247
screens, a block on 231); the `[ space ]` control of the legacy's keyboard the port has not
(16).

**P3, the floors:** the bar of state (5,165,199) against (0,202,241), ΔE 10.1, on 1326
screens; the port's (0,202,241) on 1325; the legacy's button colour (106,132,153) on 219;
text below 4.5:1 on both (the headers, about 2.1:1).

A coverage fact of the run: no screen of the `transaction` template was captured on the port
in these 170 stories (the 11 host screens are menus), so the review of a transaction is not
in what this run saw.

## 8. What proves the tool sees a defect

`tools/visual.py self-check` puts 12 defects into real captures of the port, one at a time,
and runs them through the pipeline (2026-12-26: 18 passed, 0 failed, 2 skipped):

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
| a figure of a transaction with a character not drawn | the legacy against the port | | skipped: no transaction screen in the captures |
| the keypad of the PIN screen in another order between two captures (the control) | the port's two captures | WITHIN_TOLERANCE, the keypad left out | ok |
| a screen and its photograph (near; far) | optical | WITHIN_TOLERANCE | ok, ok |
| a warning not drawn, through the photograph | optical | SECURITY_CRITICAL_DIFFERENCE | ok |
| an address clipped, through the photograph | optical | measured | not caught (section 6) |

The unit tests (`tools/visual/test_visual.py`, 31 cases, 6 s, no capture needed) hold the
policy, the semantics (a bech32 address is kept only with a valid checksum), the measures on
synthetic screens (the same screen twice is the same; a moved button; a taller line; ΔE2000
of the two bars; phase correlation; the panel found in a photograph and brought back), the
order of the classes, the clusters, the mutations and the photograph.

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

## 9. Limits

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
- What the stand-ins say the other tools cannot see on a story (`port/obligations.json`,
  85 `STANDIN.*`), this tool cannot see either where it is not on the panel.

## 10. Reviewing the differences with a coding agent

`tools/visual/review-prompt.md` is the prompt, to be used as it stands: the agent reads the
clusters by priority, looks at one packet image per cluster (the crops of what differs, both
sides: `tools/visual.py packet <C-id>`), establishes the cause from the spec and the two
codes, and hands over a table of proposals (a defect with the file and the line; a divergence
to accept with its reference; a tool problem) and a proposal file for
`accepted-divergences.json`, which it does not write itself. A cluster costs a line, a packet
a picture; the whole P0 list of the first run is 8 lines and 8 pictures.
