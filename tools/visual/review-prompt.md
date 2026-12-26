# Visual differential testing: review prompt

A prompt to give a coding agent that reviews the differences the tool found. It is meant to
be used as it stands, with the lines in angle brackets filled in. The agent reads, runs the
tooling and proposes decisions; a person makes them.

---

You are reviewing the visual differences between the legacy firmware (Specter-DIY, commit
`<legacy commit>`) and the port (specte-rs, `<branch>` at `<commit>`) found by the visual
differential testing of this repository. Read `docs/visual-parity.md` first. Work in
`<worktree>` with the lane's environment (`.venv/bin/python`).

What is there:

- `build/visual/atlas/index.html`: every compared screen with its triplet (legacy, port,
  the differences), its measures and its class. Open it in a browser if you have one;
  otherwise use the commands below.
- `build/visual/results-legacy_vs_port-legacy_sim_r1-rust_renderer_r1.jsonl`: one record
  per screen (`specte-visual-result/1`).
- `build/visual/atlas/clusters.json`: the differences clustered by their finding, each with
  its reconciliation against `spec/stories/divergences_v1.json`,
  `tools/differential/known_divergences.json`, `port/obligations.json` and the tags of
  `spec/stories/*.json`.

Do, in this order:

1. `.venv/bin/python tools/visual.py clusters --priority 0` then `--priority 1`, then
   `--priority 2`. For each cluster read `.venv/bin/python tools/visual.py packet <C-id>`:
   it prints the finding, the rules that decided the class, the screens, and writes one
   image (`build/visual/packets/<C-id>.png`) with the triplet and the crops of what differs.
   Look at the image of every cluster of priority 0 and 1.
2. For each cluster, establish the cause from the code and the spec, not from the title of
   the cluster: find the screen in `spec/screens.json` and in `spec/flows/*.json`, the
   legacy's source of the text or the widget, and the port's (`rust/board/device/src/`),
   and the port's own account of the screen in the record (`a.snapshot`, `b.snapshot`).
   Say which side departs from the spec, or that both do, or that the spec is silent.
3. Write, for each cluster, one of: a defect in the port (with the file and the line to
   change, and what the spec or the legacy says it should be); a defect in the legacy that
   the port is right not to reproduce (with the evidence); an accepted divergence (with the
   issue, file or ledger that records the decision); or a tool problem (with what the tool
   got wrong and the smallest change that fixes it).
4. Collect the proposed accepted divergences as entries for
   `tools/visual/policy/accepted-divergences.json` in a file outside the tree
   (`/tmp/opencode/visual-accepted-proposal.json`): an entry is a decision, so it carries
   `id`, `reference` (an issue, a file or a ledger that records the decision), `decided_by`,
   `date`, `reason` and `match` (`kind`, `classes`, `reason_codes`, `templates` or
   `stories`). Check them with `.venv/bin/python -c 'import sys; sys.path.insert(0, "tools");
   from visual.policy import validate_accepted; ...'` before handing them over.

Rules:

- You do not accept a divergence. The file of accepted divergences is changed by a person,
  or by you on the person's explicit instruction, with the reference of the decision in it.
- You do not change a threshold in `tools/visual/policy/*.json` to make a difference go
  away, and you do not edit `spec/`, `tests/` or `docs/prompts/` in this review.
- A difference is described by what is on the two screens (the texts, the boxes, the
  colours, with the numbers of the record), never only by its class.
- Where the tool is wrong, say so with the evidence (the image, the record, the code), and
  fix the tool in `tools/visual/` in a separate commit from anything else.

Hand over: a table of the clusters (id, priority, cause, proposal), the proposal file of
accepted divergences, the list of the defects found in the port with file and line, the
list of the tool problems, and the commands you ran with their outcome.
