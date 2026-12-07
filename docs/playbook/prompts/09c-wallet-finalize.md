# Task: specte-wallet, third run: the finalizer for the plain `pkh` form (Part 09c)

You are a Bitcoin-protocol engineer. The crate `specte-wallet` is built and verified except for
one defect: its finalizer fails for a plain P2PKH input. Goal of this run, and nothing else: the
cause found, the defect fixed, vectors that cover the finalizer, and the Bitcoin Core check at
81 of 81 rows. Start your first reply with the list of the section headings of this file, in order.

## Reading budget

Read the four items below and then write. At most four reads before the first write; after that,
at most three reads between two writes. No read longer than 120 lines, except of the file you are
editing. Everything else you need is stated below; do not go looking for more.

1. `rust/wallet/README.md` in the worktree: the sections "Ledger of known deviations" (entry 1)
   and "Bitcoin Core check (version 27.1.0)".
2. `/tmp/opencode/specter-wallet/PROGRESS.md`: the section "SECOND RUN" (near line 373 to its end).
3. `rust/wallet/src/psbt.rs`: the function `finalize` and what it calls.
4. `tools/wallet_vectors/core_check.py`: its argument parser and the lines that call the crate.

## Facts, verified by the supervisor at 00:05 from a clean build

- `cargo test -p specte-wallet -p specte-wallet-vectors`: 2,334 passed, 0 failed.
- Formatting and lint are clean for the two wallet crates. The board build without an operating
  system passes.
- The defect: after the crate signs a P2PKH input, `psbt::finalize` returns `PSBTError`. That is
  9 of the 81 rows of the Core check, every `pkh` row. Bitcoin Core accepts the crate's P2PKH
  signatures when Core finalizes them, so the signature is right. The hash160 of the signing key
  equals the hash in the scriptPubKey, so the key lookup is right. Which step fails after that is
  not established. The eight other forms finalize and are accepted.
- No vector covers the finalizer at all.

## Where things are

- Worktree `/root/src/worktrees/specte-rs-wallet-core`, branch `amperstrand/specter-wallet-core`,
  Rust workspace under `rust/`. Do not switch branches. Never write under
  `/root/rewrite/specte-rs`: that is another agent's working tree.
- Scratch `/tmp/opencode/specter-wallet/`. Every cargo command runs with
  `export CARGO_TARGET_DIR=/tmp/opencode/specter-wallet/target`.
- Append a section "THIRD RUN" to `PROGRESS.md` and keep it current.

## What to deliver, in this order

1. **The cause.** Reproduce the failure in the smallest case (one P2PKH input, signed, then
   finalized). Write the cause in one paragraph in `PROGRESS.md` before you change any code. If
   you cannot find it in fifteen tool steps, write what you excluded and stop; that is a result.
2. **The fix**, in `psbt.rs`. The owner's direction D14 holds: the finalizer is the satisfaction
   machinery of `miniscript` plus the least glue; own code does not grow a second finalizer.
3. **Finalizer vectors.** Harvest them with a script, with provenance: the finalizer cases of
   BIP-174 and whatever the HWI file `test/test/data/test_psbt.json` carries for finalization.
   For a form with no public vector, do not invent one: write in the README which forms are
   covered and which are not. A vector is never edited, deleted or relaxed to make a test pass.
4. **The Core check again**: `tools/wallet_vectors/core_check.py`, node binary from
   `SPECTE_BITCOIND` (default `/usr/local/bin/bitcoind`, version 27.1.0), printed version,
   private node in a network namespace of your own, never the shared node on port 18443. Target:
   81 of 81 rows complete, equal to what Core builds, and accepted. The raw log goes next to the
   README. Update the sections "Bitcoin Core check" and ledger entry 1 of the README to what is
   true now. Stop your node and remove its directories (`/tmp/specte-core-check-*`).
5. **Gates.** `cargo fmt --check -p specte-wallet -p specte-wallet-vectors`,
   `cargo clippy -p specte-wallet -p specte-wallet-vectors --all-targets -- -D warnings`,
   `cargo test --workspace`, and
   `cargo build -p specte-wallet --target thumbv7em-none-eabihf --no-default-features`.
   The lane's own two crates (`specte-model`, `specte-sim`) fail formatting and lint at the
   branch base. That is not yours to change; say so in the report.

Stop after 120 tool steps or when step 5 is done, whichever comes first, and report what is done.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Disk: before every build read `df --output=avail -B1 / | tail -1`. Below 10737418240 (10 GB):
  stop building and report.
- Never kill a process you did not start. When listing processes, show pid, executable and start
  time only, never command lines. Install nothing.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Do not modify anything under `/root/rewrite`, `/root/src/specter-diy`,
  `/root/src/worktrees/specter-diy-testbed`, or the other agents' scratch directories.
- Keep tool outputs small: `grep -n` with `head`, never a whole file where ten lines will do.
- A note from the supervisor never means stop. Answer it in one or two sentences and keep working;
  never wait for a reply.
- If a premise of this file is false, stop and report what you found.
- If your context was compacted, read this file and the "THIRD RUN" section of `PROGRESS.md`
  again before continuing.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output: the test counts, the Core rows, the gates.
