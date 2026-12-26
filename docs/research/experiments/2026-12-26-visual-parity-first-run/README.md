# The first full run of the visual differential testing (2026-12-26)

A report: it says what was true at its commits, and is not rewritten. The method, the
classes and the thresholds are in `docs/visual-parity.md`.

Read with the tooling of `tools/visual/` as it lands with this report. The artifacts of the run (the
captures, the triplets, the atlas: 231 MB) are not committed; this folder keeps what the
findings rest on.

## The screens, by class

Legacy oracle `fa39eb7f9787c59a2a7f47e7970b2f281be606cd` against the port at `e943e53e`
(branch `tools/visual-diff`): 170 stories on two executors in two runs, 680 manifests,
0 capture errors (1914 s with 6 workers for 310 of the 340 story-runs); 1733 screens
compared in 568 s with 8 workers; 170 clusters.

| class | screens | |
|---|---|---|
| LAYOUT_DIFFERENCE | 1075 | the floor: the port's pixel font against the legacy's (a title 17 px against 28 px) on every screen with a title |
| SEMANTIC_DIFFERENCE | 623 | texts beside the content on security-critical screens, controls, punctuation |
| SECURITY_CRITICAL_DIFFERENCE | 32 | 8 clusters, below |
| NONDETERMINISTIC_CAPTURE | 3 | progress screens of the legacy simulator that move by themselves (1073-1182 px) |

By priority: P0 8 clusters (32 screens), P2 66, P3 96. By status: 57 new, 113 recorded and
open (an obligation of the renderer or of a divergence names them), 0 accepted.

**P0, the clusters to look at first** (their ids in `p0-clusters.json`; in a checkout that has the run, `build/visual/atlas/clusters.json`):

| screens | what | status |
|---|---|---|
| 9 | `alert`: the legacy simulator crashes on BIP-85 at an index too large ("Something unexpected happened... Traceback ... embit/bip85.py, in derive_mnemonic"); the port shows its own screen | new (related: the stand-in of `bip85.index_too_large`, the legacy's own story): a defect of the legacy simulator |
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
lines and blocks of the menu at other places (a line of the legacy's menu unmatched on 240
screens, a line of the port's on 216, a block at another place on 231); the `[ space ]` control of the legacy's keyboard the port has not
(16).

**P3, the floors:** the bar of state (5,165,199) against (0,202,241), ΔE 10.1, on 1326
screens; the port's (0,202,241) on 1325; the legacy's button colour (106,132,153) on 219;
text below 4.5:1 on both (the headers, about 2.1:1).

A coverage fact of the run: the 11 screens the host asked for are popups (7 prompts, 2
confirmations of a wallet, 2 transactions to sign), judged as screens of their own kind; all
11 are `LAYOUT_DIFFERENCE` (the font), and no security difference was found on them. A
transaction typed on the device itself is not in these 170 stories.

## What proves the tool sees a defect, at that commit

`tools/visual.py self-check` on 2026-12-26: 19 passed, 0 failed, 1 skipped, 80 s (the cases
and what each must get: `docs/visual-parity.md`, section 8; skipped: an address clipped,
seen through the photograph, which the policy says is not caught). `tools/visual/test_visual.py`:
37 passed.

## The files

- `p0-clusters.json`: the eight clusters of priority 0, as the atlas wrote them.
- `p0-alert-a-line-on-the-legacy-only.png`: the packet of the cluster of the alerts the
  legacy draws the message "Firmware version unknown / Commit ... / ..." on and the port
  does not: `crawl.033` step 4 (About this device), `edge.011` step 4 and
  `settings.navigate` step 4 (the same alert reached on other stories).

## To read the run again

In a checkout with the captures: `.venv/bin/python tools/visual.py atlas --limit 60`, then
open `build/visual/atlas/index.html`; a cluster as one image:
`tools/visual.py packet <C-id>`. To capture again: `tools/visual.py capture --all --repeat 2` (the
loopback console binary and the legacy oracle, `docs/visual-parity.md`, section 1).
