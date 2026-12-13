# The oracle of a gate run is the pristine checkout of the commit the spec names (2026-12-12)

Coordinator `w16:p4R`: issue #82, pull request #180 (`tools/gate.sh`, a file of D1). Measured
2026-12-12 21:27Z, by hand, on the tree of the pull request (`origin/main` `e214b62` merged
into it), through `tools/netns-exec` as the gate runs the step. Nothing ran on a board.

## The word

The owner's word of 2026-12-12 21:06Z ("clean up and fix etc"), as the session of Herdr pane
`w16:p51` read it (on #50 as `7660059080`, on #180 as `7660059514`): the oracle is taken from
a pristine checkout of `fa39eb7`, its submodule `f469-disco` at the commit the superproject
names; the tree at `/root/src/specter-diy` stays as it is; #180 gets that checkout and lands; a
red that follows is written on the pull request (D10). This is the word of D1 for the change.

## The checkout

`/root/src/worktrees/specter-diy-oracle-fa39eb7`, made by the session of pane `w16:p51` (its
note is beside it, `specter-diy-oracle-fa39eb7.md`): a standalone clone at `fa39eb7` with every
submodule at the commit its superproject names (`f469-disco` `ada1de2`, `micropython`
`728f6335`, `embit` `eb6104f`, `secp256k1`, `lvgl`), built through `heavy`
(`make mpy-cross unix`) at 21:20Z: `bin/micropython_unix`, sha256
`110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0`, 2,592,184 bytes.
`/root/src/specter-diy` is not touched.

## What the change is

One line in `tools/gate.sh`, before the first step: the root of the legacy is
`SPECTER_LEGACY_ROOT` when the environment names one, and the pristine checkout otherwise.
No file of the harness changes. The step "legacy oracle is what the spec names" runs before
the legacy suite and is red when the root is not the oracle the spec names.

## What the step says

With the root the gate names by default:

    oracle.spec_names: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (rust/model/spec.json, spec/theme.json)
    oracle.legacy_tree: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (/root/src/worktrees/specter-diy-oracle-fa39eb7: src, manifests and f469-disco clean, frozen current)
    oracle.simulator_names: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (frozen application, asked of the simulator)
    oracle.binary: sha256 110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0 (/root/src/worktrees/specter-diy-oracle-fa39eb7/bin/micropython_unix, 2592184 bytes, built 2026-12-12 22:19)
    oracle: agree

Exit 0. With the tree of before named in the environment (`SPECTER_LEGACY_ROOT=/root/src/specter-diy`):

    oracle.binary: sha256 38c55f9d97c4f639a44ce713ae129f31b1453c59a5483fe4da533d3b122af03e (/root/src/specter-diy/bin/micropython_unix, 2588088 bytes, built 2026-12-09 11:57)
    oracle: DIFFERS: /root/src/specter-diy has changes under src, manifests and f469-disco that the commit does not name: f469-disco

Exit 1. The gate is red then, as it was on this host since #180 was written.

## What differs from the oracle that ran until now

The interpreter only, in the words of the session that built the checkout: the binary that ran
until now (`38c55f9d`, built 2026-12-09) was made from `micropython` `6bdf1b6`, which neither
commit of `f469-disco` names; `f469-disco/libs` does not differ between `6388913` and
`ada1de2` (two files differ: `.gitmodules` and the pointer of `micropython`), so the
application code of every story is the same.

## What ran

- `tools/test_oracle_identity.py`: 18 tests OK.
- The tests of the steps of the gate (`tools/test_gate_*.sh`, eleven files): 141 cases, every file exit 0.
- The legacy suite on the checkout, by the session of pane `w16:p51`: 109 tests, 109 passed.
- The gate of the union: on the pull request, by the coordinator.

## What is not decided here

The default of the harness (`python/specter_harness/legacy_sim.py`, `keywords.py`, `spec.py`,
and four tools of `rust/board/tools`) is still `/root/src/specter-diy`: a tool run by hand
outside a gate reads that tree unless it names the root. Moving those defaults is a change of
its own in files that are treated as D1, and is not made here.
