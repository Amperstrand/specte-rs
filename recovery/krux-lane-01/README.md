# Recovery of the Krux lane 01 (KRUX-MODE-08), 2027-01-02

This branch is a backup, not a pull request. It carries, as a git bundle in base64, the six commits of the lane that are not in `main`: `20dc937`, `5eeebc6`, `4c3865e`, `78cc844`, `6bb4562` and `4cdc4dc` — the simulator's camera frame, the capture's title, the Robot journey of a plaintext mnemonic QR, the tap on the panel, the journeys of the touch, and the pages. The lane's first seventeen commits are in `main` already: PR #669 merged them as `b03f32a` on 2027-01-01 at 19:13:25Z and the branch `lane/krux-frontend-01` was deleted after the merge; its head, `e3e2a51`, is still fetchable as `refs/pull/669/head` and carries those seventeen.

The bundle was put here by a recovery session through the GitHub connector, which types text: so the commits travel as base64 in parts, each with a hash, and nothing here is a commit of the lane. The bundle needs `b91e733` (the seventeenth commit, in the pull request's head) and gives `lane/krux-frontend-01` at `4cdc4dc` exactly.

## Restore (a clone of `main`, and a credential to push)

    git clone https://github.com/Amperstrand/specte-rs && cd specte-rs
    git fetch origin pull/669/head:refs/remotes/origin/pr/669
    git fetch origin recovery/krux-lane-01-20270102
    r=origin/recovery/krux-lane-01-20270102
    for p in $(git ls-tree --name-only $r recovery/krux-lane-01/parts/); do git show $r:$p; done > /tmp/lane.b64
    base64 -d /tmp/lane.b64 > /tmp/lane.bundle
    sha256sum /tmp/lane.bundle    # c940c233b0a8c7dadf2c842497a01100c741f5b23d3b5ea9577fa824ccc85f7a
    git bundle verify /tmp/lane.bundle
    git fetch /tmp/lane.bundle refs/heads/lane/krux-frontend-01:refs/heads/lane/krux-frontend-01
    git log --oneline -7 lane/krux-frontend-01    # 4cdc4dc on top of 20dc937, on b91e733

## What is here

- `parts/lane-later-6.bundle.b64.part00` … `part04`: the bundle, 26,815 bytes; 100 lines of base64 each, the last has 53; concatenate in order and decode.
- `BUNDLE.sha256`, `PARTS.sha256`: the hashes.
- `HANDOFF-krux-lane-01.md`: the state of the lane and the order to resume it (also issue #681); the record of the session is issue #680; the sandbox outage is issue #682.

## Whose work the landing is

The lane's own session was alive on 2027-01-02 at 06:45–06:48Z, porting these six commits onto `main` `2f72096` on a local branch `krux/07-camera-touch`. The landing is its work; this branch only makes sure nothing is lost. The comparison evidence (5.5 MB) is not here: it was delivered to the owner as a download, and the lane's checkout has it under `build/krux/comparison`.
