# The plan is shared by the whole host: where the tokens went on 2026-12-10

Date: 2026-12-10 (Hermes session, on the owner's question of that afternoon: what blocks us,
and how to go faster with fewer tokens). Read-only, from the session store of opencode
(`~/.local/share/opencode/opencode.db`, the small `session` table only).

## Question

The five-hour usage limit of the provider fell at 08:55Z on every specte-rs session at once.
Is the window spending its own budget, or sharing it?

## Method

Sessions of the store updated in the last five hours before 13:44Z, grouped by directory, with
the output and reasoning tokens each session had used since it began. The numbers are
cumulative per session, not per day: a session that is days old carries its whole life. All of
the sessions below were active in that window.

## Result

| sessions by directory | sessions | output | reasoning |
|---|---|---|---|
| `specte-rs-*` (the lanes: obligations, tx-review, session-authz) | 8 | 681,900 | 1,171,599 |
| `/root/rewrite` (interactive opencode sessions; one is titled about specte-rs) | 3 | 1,683,425 | 2,667,499 |
| `/root/src/conwrt` ("House wifi mesh status and password") | 1 | 2,482,969 | 4,078,126 |
| `/root/src/ops-charter` | 1 | 671,062 | 734,481 |
| `/root/src/qemu` | 1 | 204,537 | 257,113 |
| two replay sessions of a wake | 2 | 17,908 | 38,430 |

- The lanes of the window used about an eighth of the output and reasoning that moved on the
  plan in those five hours. The rest went to sessions of other projects on the same host and
  to interactive sessions: one session alone ("House wifi mesh status and password") had used
  nearly four times the output of every lane together.
- At 13:45Z, four opencode sessions were working at once on that plan: the coordinator, two
  interactive sessions under `/root/rewrite`, and one of another project. The coordinator's
  pane showed "Rate limit reached for requests" at that moment, and its reasoning effort was
  set to the maximum.
- Reasoning tokens exceed output tokens in every row but one, between 1.1 and 2.1 times.

## What this says

1. The limit is the plan's, and the plan is the host's: more lanes, or a lane on another
   host, do not add budget; they spend the same one faster.
2. The two levers that add budget: a plan or a key of its own for the specte-rs coordinator
   and its lanes; and the reasoning effort, which is set to the maximum where a lower one
   would do.
3. The lever that needs no budget: work that no model does (gates, simulators, builds, the
   board), on the second host, in parallel.

## Limits

- Per-session totals, not a ledger of the day: the share of the plan is a lower bound for
  the other sessions and an upper bound for none.
- The store says nothing about requests that were refused.

## Reproduce

Read-only, on the bench host:

    sqlite3 "file:$HOME/.local/share/opencode/opencode.db?mode=ro" \
      "SELECT replace(directory,'/root/src/worktrees/',''), COUNT(*), SUM(tokens_output), SUM(tokens_reasoning) \
       FROM session WHERE time_updated > (strftime('%s','now')-18000)*1000 GROUP BY directory ORDER BY 4 DESC"
