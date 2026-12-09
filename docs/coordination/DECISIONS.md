# Decisions of the owner in force

Each entry is one of the owner's decisions, with the day it was given and where. An entry
ends when a later one here says so. A rule found elsewhere that contradicts an entry does
not count: the entry does, and the session that found the rule says so in its report.

All entries below were given on 2026-12-09, in an interview with the owner in the session
of the lane of #25.

## D1. What merges without a word

A pull request merges when the full gate passes and its evidence is on it. No word is asked
for that. The owner's word is still needed, each time, for a change to a file that judges
or reports the work: `tools/gate.sh`, `tools/supervisor.py`, `tools/status.py`,
`tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`.

The owner's reason: the project moves fast, and work is to be merged at regular points, so
that branches do not drift. Offered a longer list of protected files (the spec and the
stories, the code that handles keys), the owner chose only these.

## D2. One milestone per agent

An agent closes when its pull request merges. At an integration point everything green is
merged, and new agents start from the new `main` with a fresh context and one milestone.

## D3. The milestones, in order

1. The twelve journeys pass on the board, from an image of `main` with the wallet (#53).
2. Both story suites pass on the board, from the image of `main`, with the wallet (#54).
3. It runs by itself: unattended windows land green work and leave few decisions (#56).
4. The QR rig: a GM65 scanner facing the panel and the S20 phone for pictures (#57).

## D4. The profile of the board

The board's firmware is built at `opt-level = "s"` (#45, which closes #38). The owner
decided on the table of six builds measured on the board, in the comments of #45.

In a second interview the same day, in the session of the board lane (the window of #48),
the owner confirmed `"s"` and named the next lever: `opt-level = "z"`, for the day an image
comes within 150 KB of the 2 MiB of the flash, and only after a run of the journeys on the
board with it (`docs/research/experiment-backlog.json`, IMP-047).

## D5. The supervisor

The supervisor's unattended windows run beside the lanes, with a rule that makes the two
writers to `main` take turns (#55). Until that rule exists, the supervisor does not run
while an integration point runs.

## D6. Testing by a human

In the evening; 19:00 UTC is the usual slot. What needs a hand at the bench is listed in
one issue (#39), by the agents, and nothing waits for a hand that is not on that list.

## D7. Cost and tooling

Cost is not a constraint. Tooling that lets later agents operate faster and with fewer
tokens is wanted (#58).

## D8. One place for every agent

`AGENTS.md` points to the milestones, the direction and the decisions, so that agents
coordinate and do not work on the same thing twice.
