# Milestones and claims

The milestones are those of decision D3 in `DECISIONS.md`. Each is a milestone of the
repository on GitHub, and each has one issue that states its acceptance.

| in order | milestone | done when | its issue |
|---|---|---|---|
| 1 | The twelve journeys from `main` | an image with the wallet, built from `main`, passes the twelve journeys on the board | #53 |
| 2 | Every story on the board | both story suites pass on the board, from the image of `main`, with the wallet | #54 |
| 3 | It runs by itself | an unattended window lands green work on `main` and leaves few decisions | #56 |
| 4 | The QR rig | a GM65 scanner reads the panel, and the port takes a QR without the host | #57 |

Beside the milestones: the tooling of decision D7 (#58).

## In course

Milestone 2. Its issue: #54.

Milestone 1 is met. Its three issues are closed: #51 (a passphrase does not change the key),
#52 (a click that names no button) and #53 (the proof run, closed on 2026-12-10). The proof run
is `docs/research/experiments/2026-12-10-m1-on-the-image-of-main.md`: twelve of twelve journeys
pass on the board, on the image of `main` at `cd4e6de` with the wallet.

On #54 a first run is made (`docs/research/experiments/2026-12-10-m2-story-suites-on-the-board.md`,
2026-12-10: 101 stories in three suites, 96 pass, 0 fail, 5 skipped because no card was in the
slot). What the milestone still needs is on the issue.

## How a lane claims its work

1. Take an issue of the milestone in course that no live lane has claimed.
2. Claim it with a comment on the issue: the lane, the worktree, the branch. A claim is
   live while its branch gets commits; after a day without one it is free again.
3. One bounded change, its own branch, a draft pull request at the first stop.
4. The agent closes when its pull request merges (D2).

## Integration points

Whoever holds one claims it with a comment on the roadmap (#50). The procedure is that of
`README.md` in this directory, for each pull request whose gate passes, back to back, with
the tree of `main` compared at the end with the tree that was gated. After each merge the
branch is deleted on the remote and locally. Bank the idle checkouts; delete the leftover
branches of merged pull requests.
