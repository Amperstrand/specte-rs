# Task: specte-wallet, second run: signing, size, README (Part 09b)

You are a Bitcoin-protocol engineer. A first run built the crate `specte-wallet` as far as
descriptors and addresses and left a handover on disk. Goal of this run, and nothing else: the
PSBT signing path working and verified, the size numbers for the board, and the crate README.
Start your first reply with the list of the section headings of this file, in order.

## Read first (read-only), in this order

1. `/tmp/opencode/specter-wallet/PROGRESS.md`: the handover of the first run. Read the sections
   STATE, OWNER DIRECTION D14, DESIGN DECISIONS, API FACTS and the Python gotchas at the end.
2. `/root/rewrite/specte-rs/docs/playbook/prompts/09-specter-core.md`: the original task. Its
   scope, its crates, its standing rules and its report format stay binding. Its steps 1 and 2
   are done; do not redo them.
3. The code: `rust/wallet/src/psbt.rs` (written, but it has never run on a PSBT),
   `rust/wallet-vectors/` (the harness), `tools/wallet_vectors/record_legacy.py` (the recorder).

## Baseline, verified by the supervisor at 22:06 from a clean build

- `cargo test -p specte-wallet -p specte-wallet-vectors`: 1501 passed, 0 failed.
- `cargo fmt --check` and `cargo clippy -p specte-wallet -p specte-wallet-vectors --all-targets
  -- -D warnings`: clean.
- The board build without an operating system succeeds:
  `cargo build -p specte-wallet --target thumbv7em-none-eabihf --no-default-features`.
  So `miniscript` 13.2.0 builds without `std` as it is used here. Write that in the README.

All three must still be true at the end.

## Where things are

- Worktree `/root/src/worktrees/specte-rs-wallet-core`, branch `amperstrand/specter-wallet-core`,
  Rust workspace under `rust/`. Do not switch branches. Never write under
  `/root/rewrite/specte-rs`: that is another agent's working tree.
- Scratch: `/tmp/opencode/specter-wallet/`. Every cargo command runs with
  `export CARGO_TARGET_DIR=/tmp/opencode/specter-wallet/target`.
- Append to the existing `PROGRESS.md`; keep its STATE section current after every step.

## What to deliver, in this order

1. **PSBT signing verified.** Record the legacy's PSBT signing calls with the existing recorder:
   single-key and the three multisig forms, and the sighash types the legacy accepts. Harvest the
   public vectors: every valid PSBT of the HWI file `test/test/data/test_psbt.json` round-trips,
   every invalid one is rejected; BIP-174 likewise. Then run `psbt.rs` on real input for the first
   time and fix what fails. A vector is never edited, deleted or relaxed to make a test pass: a
   failing vector goes into the ledger with a note.
2. **The Bitcoin Core check.** Every PSBT the crate signs must be accepted by `finalizepsbt` with
   `complete: true` on a private regtest node of your own. Take the node binary from the
   environment variable `SPECTE_BITCOIND`, default `/usr/local/bin/bitcoind` (version 27.1.0 on
   this host), and print the version you ran. Reuse the disposable-node code read-only: import
   `util/controller.py` from `/root/src/worktrees/specter-diy-testbed/test/integration` with
   `PYTHONDONTWRITEBYTECODE=1`, inside a network namespace of your own. Never use the shared node
   on port 18443. Stop your node and remove its directory before you finish.
3. **Size.** One release build for the board target and a size table (text and data) in the
   README. If `cargo bloat` is already installed, add the share of `miniscript`, `bip39` and
   `secp256k1`; do not install anything. If the machine kills the release build, report the
   numbers of the debug build.
4. **Crate README** at `rust/wallet/README.md`: what is verified and what is not; what is left
   out of the first slice; how to regenerate the vectors; the ledger of every disagreement between
   the legacy and the standards; the list of the modules of own code, each with its one-sentence
   reason (point 5 of direction D14); the vector counts per kind; and the note that the Core check
   ran on 27.1.0 while the current stable release is 32.1, and is to be repeated on 32.1.
5. **Final gates.** `cargo fmt --check`, `cargo clippy --workspace --all-targets -- -D warnings`,
   `cargo test --workspace` (the lane's two crates stay green; compiling its renderer takes a few
   minutes), the board build, then `git status --short` and `git diff --stat`. Remove
   `tools/wallet_vectors/__pycache__`.

Stop after 300 tool steps or when step 5 is done, whichever comes first, and report what is done.
A part of this, finished cleanly, is a good result.

## Standing rules

- The owner's direction D14 holds: no reinvented wheels. Own code is limited to the seam to
  hardware, the glue that matches the legacy, and mocks. Cryptography, encodings, parsers and
  protocols are calls into crates. Every module of own code opens with one sentence saying why no
  crate provides it.
- English only. No commits, no pushes, no pull requests.
- Disk: before every build read `df --output=avail -B1 / | tail -1`. Below 10737418240 (10 GB):
  stop building and report.
- Never kill a process you did not start. When listing processes, show pid, executable and start
  time only, never command lines.
- A check that cannot decide is reported as "not established". Never guess.
- Mnemonics in vectors are public test vectors, never anything else.
- Do not start, repair or mention restoring any CI runner. Do not use the bench. Install nothing.
- Do not modify anything under `/root/src/worktrees/specter-diy-testbed` or
  `/root/src/specter-diy`.
- Keep tool outputs small: `grep -n` with `head`, never a whole file where ten lines will do.
- A note from the supervisor never means stop. Answer it in one or two sentences and keep working;
  never wait for a reply.
- If a premise of this file is false, stop and report what you found.
- If your context was compacted, read this file and `PROGRESS.md` again before continuing.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output, the vector counts per kind, the Core version
and result, and the size numbers.
