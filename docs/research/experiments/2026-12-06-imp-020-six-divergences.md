# IMP-020: six divergences between the spec model and the firmware, fixed and pinned by stories

2026-12-06, the second improvement session (OpenCode), on the owner's word ("go"). Backlog
entry `IMP-020`. Status: on `main` as `d40c9ca`, landed on 2026-12-07 at 07:06 UTC on the owner's
word for the landing, and pushed at 07:18 UTC on the owner's delegated judgment. The work was
done in a detached worktree,
`/root/src/worktrees/specte-rs-imp-020`, and its six source files are kept as a patch in
`2026-12-06-process-improvement/imp-020.patch`. Nothing in the tools, in the harness or in the
Rust sources was changed.

The run began on `76d2683`. While it ran, a Hermes session opened a night window
(`docs/windows/2026-12-06-night-unattended.md`) and `main` moved three commits, to `7de5d96`: the
Rust model and simulator gained two widget types, and both maps were regenerated. The flow
sources, the stories and the generated suites did not change, so the worktree was moved to
`7de5d96` and everything was verified a second time there.

Over the night `main` moved again, to `ede8a6a` (docs and research tooling only). The worktree
was moved there and the landing gate ran in it (Landing, below).

## Question

Six paths on which the spec model and the firmware differ were confirmed on the firmware
(`2026-12-06-experiment-a-crawler-identity.md`). Does each become one hand-written story with
what the firmware shows, and one bounded change to the spec, with the other stories staying
green?

## A correction that came first

The first version of the six evidence lines named the two sides the wrong way round in five of
them, and derived a decision for the owner from it (mirror or fix the legacy). There is no such
decision: in all six the firmware is right and the spec is wrong or incomplete. The direction is
proved by `python/specter_harness/expectations.py:46-73` (`expected` is the story's expectation,
`device shows` is the device under test) and by `tools/validate_spec.py:103` (the device of the
spec replay is the `SpecModel`). The record was corrected before any spec row was written. One
line of the backlog entry was missed then (the USB error); it is corrected with this result.

## What was changed

| path, as the firmware shows it | spec model before | change |
|---|---|---|
| BIP-85, Raw entropy, one byte: alert `Application error`, `Only 16-64 bytes can be generated with BIP-85` | `qr_with_sd` with a template as its title: the way out of the byte count had no condition | state `alert.bip85_bytes`; an automatic transition from the result state when the count is below 16 or above 64 (`src/apps/bip85.py:164-165`) |
| BIP-85, WIF key: `Derived private key` | `{{Derived private key\|Derived master private key\|Derived N-byte entropy}}`, one state for three results | state `bip85.wif` |
| BIP-85, master private key: `Derived master private key` | the same template | state `bip85.xprv` |
| Settings, storage, Delete key, Cancel: the storage menu | alert `Success!` | the entries for Load key and for Delete key push the storage menu and remember which was chosen; `Cancel` returns to it |
| Device settings, Communication, USB communication, Confirm, OK, with a key loaded: the settings menu | no transition for `OK` | two transitions: to the settings menu once one of its items is done, to the main menu while its first item is still running |
| Wallet: next, Settings, Show detailed information, Back: `Receiving address #0` | `Receiving address #1` | the index is reset to 0 on each of the three ways back to the address screen |

In numbers: three flow files, 233 lines added and 35 removed; states 105 to 108; transitions
259 to 272; stories 114 to 120 (the six are in `spec/stories/divergences_v1.json`, in the gate
tier). No Rust source changed: the Rust simulator renders all of it from the compiled spec.

Two model facts decided the shape of the rows. The model evaluates a typed byte count as text,
so a range cannot be a condition on the way out of the input screen; the result state is entered
first and an automatic transition moves to the alert, which both models evaluate the same way.
And the byte count row that was there, `"$account_input or 32"`, was never a number: the model
keeps a template it cannot evaluate as text, so it is replaced by two rows (an empty entry is
32; otherwise the typed number).

## Rows beyond the recorded paths, and what the firmware said

The recorded paths do not reach every row the change needs: what follows a byte count in range,
what follows a chosen file, where `Cancel` goes after `Load key`. Those rows were first written
from the legacy source and then put to the firmware as probes. A probe is a temporary Robot suite
with an expectation on every step, generated into scratch, run on the legacy simulator and
replayed in the spec model.

| what the source said | the firmware |
|---|---|
| an empty byte entry is 32; 16 to 64 are accepted with the title `Derived N-byte entropy` | agrees (32 and 64 are shown; 15 and 65 are refused) |
| the wallet menu's `Back` and the export menu's `Back` reset the index | agrees |
| a chosen file under Delete key: alert `Your key is deleted.`, `OK`, the storage menu; the file is gone | agrees |
| a chosen file under Load key: alert `Your key is loaded.`, `OK`, the settings menu | agrees |
| Load key, `Cancel`: the storage menu | **disagrees**: the settings menu. The storage menu returns after any load attempt (`src/keystore/flash.py:344-349`: its `return True` is outside the `if`). Corrected. |
| the USB error's `OK` with a key loaded: the settings menu | **half right**: the settings menu once one of its items is done (recorded after a network switch; seen again after re-selecting the same network and after a visit to the storage menu), the main menu while the first item is still running. Corrected. |

The rule behind the last line is the legacy's call structure: the settings menu handles one item
per call and returns itself, and the main loop makes it the current menu only after that first
return (`src/specter.py:392-437`, `:212-214`). An expected error restarts the current menu
(`:125-144`). The model has no notion of a current menu, so the nine rows on which a settings
item is done now set `settings.is_current`; entering and leaving the menu clear it.

## Verification

All run by hand from the worktree on 2026-12-06 with the final spec, first on `76d2683` and
again on `7de5d96`. The gate script itself was run once, for the landing, in the worktree only
(Landing, below); the shared checkout's `build/gate.log` was never written by this session.

| check | result |
|---|---|
| `tools/validate_spec.py` | integrity errors: 0; stories failed: 0 of 120 (6 of 6 failed before) |
| `tools/compile_spec.py --check`, `tools/gen_robot.py --check` | up to date |
| gate tier, 61 stories: spec model / Rust simulator / firmware | 61 passed, 0 failed, on each, on both bases |
| nightly tier, 59 stories: spec model / Rust simulator / firmware | 59 passed, 0 failed, on each, on both bases |
| `cargo test` | ok on both bases; every story is replayed in the Rust model |
| the six new stories on the firmware | passed on ten runs |
| `tools/port_map.py --check` on the merged tree | exit 1: `unknown id 'bip85.result'` |
| `tools/legacy_map.py --check` on the merged tree | exit 1: stale, because transitions were added and removed |
| the patch | six files, made against `7de5d96`; the commit `d40c9ca` is the same change on `ede8a6a`, plus the two regenerated maps |

The two map checks are the expected red of a change to the spec. Both maps are regenerated
after a gate run, by `tools/gen_port_map.py` and by `tools/legacy_map.py --write`, which is what
the supervisor's reconcile does and what the night window did after its own landing.

The Rust simulator was built from the worktree and named by `SPECTER_RUST_SIM`; see finding 1.

## Landing

Re-based to `ede8a6a` and gated in the worktree on 2026-12-07, with a private build directory
(`CARGO_TARGET_DIR`, and `SPECTER_RUST_SIM` naming that binary), so that neither the shared
simulator binary nor a shared library was written:

1. full gate: FAIL on the two map checks only; 61 of 61 on each executor;
2. `tools/gen_port_map.py` and `tools/legacy_map.py --write`;
3. full gate: PASS; `validate_spec` 0 of 120 failed; the 59 nightly stories pass on each executor;
4. committed as `d40c9ca` (eight files), `main` fast-forwarded, pushed at 07:18 UTC.

The port map counts 91 rows done, 56 without a test and 1 without a UI element. The gate of the
shared checkout was not run there, so its own gate line still describes the tree before the
commit, although `main` and `origin/main` are at `d40c9ca`.

## What this run found

1. **A `rust_sim` run can judge a simulator built from another checkout.** Every checkout on this
   host builds into `/root/.cargo-target` (`/root/.cargo/config.toml:3`), and the harness takes
   the first `specte-sim` it finds there or in `rust/target`
   (`python/specter_harness/rust_sim.py:37-47`), without asking where it was built. The first run
   of the new suite on the Rust port failed 6 of 6 with exactly the old behaviour: the binary
   there had been built minutes earlier by another lane. Named by `SPECTER_RUST_SIM`, the same
   suite passed 6 of 6. `IMP-022`.
2. **The storage menu's round trips in the model.** After Save key and its alert the model keeps
   a stale entry on the stack, so `Back` lands in the storage menu once more; the firmware needs
   one press. The model's file list shows the wallet names, not the keys saved on the device.
   And a story cannot choose a file: the story vocabulary has no `select`, so the three rows that
   follow a chosen file (one older, two of this change) cannot be reached by any story through
   the harness. `IMP-023`.
3. **The validator accepted a row the model cannot evaluate.** `"$account_input or 32"` was
   stored as text and no check said so. `IMP-024`.
4. **A sibling alert with the same gap.** `alert.qr_settings_confirm_error` has one way out,
   for a device without a key; with a key loaded nothing is recorded. Not changed.
5. **A method note for probes.** The firmware derives an address behind a loader and updates
   the screen in place; a probe step without an expectation can read that loader's event and see
   the previous index. Probes carry an expectation on every step; the stories always did.

## Not done

The full gate of the landing ran in the worktree, not in the shared checkout, so the
checkout's own gate line still describes the tree before the commit; one gate run there brings
the status line in step with `main`. The patch was not applied under the night window's grant;
the landing waited for the owner's word of 2026-12-07.

A fact for whoever arms the production supervisor: its one queued unit, `divergence:text-saved`,
is not a path of IMP-020. It groups `crawl.010` and `edge.038`, which fail in the spec model on
one point, the alert `alert.xpub_saved` (`Saved!` with `Close` where the story expects `Success!`
with `OK`). That is the path `docs/handoff/hermes.md` calls a trap: the stories are wrong and
the firmware is right (Experiment A). IMP-020 changes no xpub row. The window note calls the unit
"the path of the OpenCode IMP-020 lane"; it is not, and a unit sent on it is set a wrong story
to make pass (`IMP-021`).

The rows that follow a chosen file are verified by probes only. The stale stack entry (finding 2)
is not fixed: it is outside the six paths and no recorded story reaches it.

## Evidence

All in `2026-12-06-process-improvement/`:

- `imp-020.patch`: the six source files of the change, made against `7de5d96` (the commit
  `d40c9ca` is the same change on `ede8a6a`, plus the two regenerated maps).
- `imp-020-gate-landing.log`: the log of the landing gate (its second run, PASS) in the worktree.
- `imp-020-gate-tier.json`: every story's verdict on the three executors, gate tier and nightly tier.
- `imp-020-story-traces-firmware.json`: the firmware's own traces of the six stories.
- `imp-020-probe-rounds.json`, `imp-020-probes.robot`: five probe rounds on the firmware, and
  in the spec model where it was asked; round 1 and round 2 hold the two disagreements.
- `imp-020-model-trace-save-then-back.json`: the model's stack after Save key.
- `imp-020-make_probes.py`, `imp-020-run_probes_in_model.py`, `imp-020-trace-story.py`,
  `imp-020-collect-evidence.py`: the scripts of this run.
- The worktree of the unit was removed after the push; the change is on `main` and
  `origin/main`.
