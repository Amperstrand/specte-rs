# The identity of the legacy oracle, asked by the gate (#82)

Work unit 6 of the completion window of 2026-12-10, lane `specte-rs-evidence`. **A proposal
that needs the owner's word: `tools/gate.sh` is one of the files of D1.** Nothing here is
merged, and `tools/gate.sh` was not run.

## What was measured

2026-12-10, 17:40 UTC, on this host, by hand: `tools/oracle_identity.py` inside a private
network namespace (`tools/netns-exec`), the legacy simulator asked once and stopped. The
output is kept as it came in `oracle-identity.host.txt`:

    oracle.spec_names: 8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf (rust/model/spec.json, spec/theme.json)
    oracle.legacy_tree: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (/root/src/specter-diy: src, manifests and f469-disco changed, frozen current)
    oracle.simulator_names: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (frozen application, asked of the simulator)
    oracle.binary: sha256 38c55f9d97c4f639a44ce713ae129f31b1453c59a5483fe4da533d3b122af03e (/root/src/specter-diy/bin/micropython_unix, 2588088 bytes, built 2026-12-09 11:57)
    oracle: DIFFERS: /root/src/specter-diy has changes under src, manifests and f469-disco that the commit does not name: f469-disco; the legacy tree is at fa39eb7 and the spec names 8eab8c3; the application the simulator runs names fa39eb7 and the spec names 8eab8c3

Exit status 1.

## What it says

- The spec names `8eab8c3`; its two files agree.
- The legacy tree, `/root/src/specter-diy`, is at `fa39eb7`.
- **Its `f469-disco` is not what `fa39eb7` records.** `git status` says ` M f469-disco`. The
  commit records `ada1de27…` for it; `6388913b…` is checked out. Inside it, `micropython` is at
  `6bdf1b69…` where `47169231…` is recorded. The build freezes `f469-disco/libs` with `src` and
  `manifests`.
- The application frozen into the binary names `fa39eb7`: the running simulator says so.
- The binary is `38c55f9d…`, 2,588,088 bytes, built on 2026-12-09 at 11:57. No version control
  of this repository keeps it. It is newer than every `*.py` under the three directories the
  build freezes (`frozen current`): that is a comparison of file times, and no more.

So the legacy suite of the gate judges the stories against a tree that says `fa39eb7` while
the spec names `8eab8c3`, and that tree is not quite the commit it is at. The commit is what
`docs/research/experiments/2026-12-09-oracle-fingerprints.md` measured the day before; the
state of `f469-disco` was not in that measurement. Nothing under `build/` says either.

## What is proposed

- `tools/oracle_identity.py`: says the four facts above, one line each, and holds them
  together. Exit 0 when they agree, 1 when they differ, 2 when one could not be read. It
  reads only; which of two commits is the reference is the owner's decision, and the tool
  does not make it.
- `tools/test_oracle_identity.py`: 18 tests, on a small legacy tree and a simulator that is
  asked nothing (its answer is given to the tool).
- Five lines in `tools/gate.sh` (two of comment, the `step`, and the command on two lines),
  at the head of the block that runs the legacy simulator:

```bash
  step "legacy oracle is what the spec names"
  tools/netns-exec env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout -k 10 120 .venv/bin/python \
    tools/oracle_identity.py | tee -a "$LOG" || fail "oracle identity"
```

  `tee -a "$LOG"` is the fourth rule of #82: the identity is written into `build/gate.log`.
  The digest is recorded and held against the one the simulator says it ran; it is compared
  with no digest from before, because none is kept.

## What merging it does on this host today

The step exits 1, the gate says `GATE FAILED: oracle identity`, and every pull request is
red until one of the two commits is made the reference:

- **the spec is the reference (`8eab8c3`)**: the legacy root goes to `8eab8c3`, its `f469-disco`
  to what that commit records, and its simulator is built again from it. The binary changes,
  and so does its digest; the step then records the new one.
- **the tree is the reference (`fa39eb7`)**: the pin of the spec changes (`spec/theme.json`,
  then what is compiled from it), and `f469-disco` goes back to what `fa39eb7` records. That
  is the reference of the story catalogue: the owner's.
- **the step records and does not fail** (`|| fail "oracle identity"` dropped): the gate
  stays green with an oracle the spec does not name, and `build/gate.log` says which.

None of the three is chosen here.

## Not run

`tools/gate.sh`: it judges the work, and a change to it waits for the owner's word.

## After it

`tools/manifest.py` (#174) leaves `oracle.simulator_names`, `oracle.legacy_tree` and
`oracle.binary` null in the manifest of a gate, because nothing under `build/` says them
today. It does not read the four lines this step writes either: a reader for them is a
change to follow in #174, once this lands.
