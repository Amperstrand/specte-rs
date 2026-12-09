# Task: specte-wallet, fourth run: the Bitcoin Core check on Core 32.1 (Part 09d)

You are a Bitcoin-protocol engineer. The wallet core crate is verified against Bitcoin Core
27.1.0. Goal of this run, and nothing else: the same check on the current stable release, 32.1,
with a download that is verified before anything is run, and the result written into the README.
Start your first reply with the list of the section headings of this file, in order.

## Reading budget

Read the four items below and then write. At most four reads before the first write; after that,
at most three reads between two writes. No read longer than 120 lines, except of the file you are
editing.

1. `rust/wallet/README.md` in the worktree: the sections "Bitcoin Core check (version 27.1.0)"
   and "Node of the repository (v32.1) not run".
2. `tools/wallet_vectors/core_check.py`: its argument parser, the lines that locate the node
   binary and the helper binary, and the RPC calls it makes (grep for `bitcoin-cli`, `-rpcport`,
   `finalizepsbt`, `testmempoolaccept`, `sendrawtransaction`, `psbt_jobs`).
3. `/tmp/opencode/specter-wallet/PROGRESS.md`: the section "THIRD RUN" (near line 394 to its end).

## Facts, verified by the supervisor at 08:10

- Host: x86_64, `gpg` 2.4.4 available, `bitcoind` 27.1.0 at `/usr/local/bin/bitcoind`.
- Core check on 27.1.0 after the third run: 81 of 81 rows complete, equal and accepted; 9
  transactions broadcast; 243 legacy placements: 225 accepted, 18 rejected (the known embit
  defect under SIGHASH_SINGLE).
- Workspace tests: 2,336 passed. Formatting and lint of the two wallet crates are clean.
- The supervisor deleted the scratch target directory after the third run. The helper binary
  `psbt_jobs` must be built again before the first check
  (`cd rust && CARGO_TARGET_DIR=/tmp/opencode/specter-wallet/target cargo build -p
  specte-wallet-vectors --bin psbt_jobs`, in the profile the script expects).

## Where things are

- Worktree `/root/src/worktrees/specte-rs-wallet-core`, branch `amperstrand/specter-wallet-core`,
  Rust workspace under `rust/`. Do not switch branches. Never write under
  `/root/rewrite/specte-rs`: that is another agent's working tree.
- Scratch `/tmp/opencode/specter-wallet/`. The download goes to
  `/tmp/opencode/specter-wallet/core-32.1/` and nowhere else.
- Append a section "FOURTH RUN" to `PROGRESS.md` and keep it current.

## What to deliver, in this order

1. **Download and verify, before anything is run.**
   - Files, all from the official release directory
     `https://bitcoincore.org/bin/bitcoin-core-32.1/`:
     `bitcoin-32.1-x86_64-linux-gnu.tar.gz`, `SHA256SUMS`, `SHA256SUMS.asc`. If that host does
     not answer, the same three files from the GitHub release of `bitcoin/bitcoin`, tag `v32.1`.
     No other source.
   - Checksum: the SHA-256 of the tarball must equal the line for that file in `SHA256SUMS`.
   - Signature: verify `SHA256SUMS.asc` with `gpg --verify`, using the release builder keys of
     the repository `bitcoin-core/guix.sigs` (directory `builder-keys/`). Import them into a
     temporary keyring only: set `GNUPGHOME=/tmp/opencode/specter-wallet/core-32.1/gnupg` for
     every gpg command, so nothing is added to the user's keyring.
   - Write down exactly what was verified. If the keys cannot be fetched or a signature does not
     verify, say "checksum verified, signature not verified" and stop: do not run the binary.
   - Extract only `bitcoind` and `bitcoin-cli`; delete the rest of the archive's content.
   - Every invocation of the new binary carries a private `-datadir` under the scratch directory
     (even `-version` writes a settings file into its data directory).
2. **Run the check on 32.1.** Rebuild the helper binary first. Run
   `tools/wallet_vectors/core_check.py` with `SPECTE_BITCOIND` pointing at the new binary, in a
   network namespace of its own (the script does that), never against the shared node on port
   18443. If an RPC behaves differently on 32.1 (a removed or renamed argument, a changed
   default), change the script in the smallest way that keeps it working on 27.1.0 as well, and
   record each difference.
3. **Run the check on 27.1.0 again** with the changed script, to prove both still work.
4. **Write it down.** In the README: replace the section "Node of the repository (v32.1) not
   run" by the result; a small table 27.1.0 against 32.1 (rows complete, equal, accepted,
   broadcast, legacy placements accepted and rejected); the SHA-256 of the archive and the
   signature status; the raw log as `rust/wallet/core-check-32.1.log` next to the existing
   `core-check-27.1.0.log`. Add a ledger entry only if 32.1 judged something differently.
   Also close the two README inaccuracies left open by the third run (PROGRESS.md, section
   "THIRD RUN", the line that starts with "Open"): the module sentences and the per-file BIP
   counts; what is wrong with them is written in the section "STATE" above it.
5. **Gates.** `cargo fmt --check -p specte-wallet -p specte-wallet-vectors`,
   `cargo clippy -p specte-wallet -p specte-wallet-vectors --all-targets -- -D warnings`,
   `cargo test -p specte-wallet -p specte-wallet-vectors`. The lane's own two crates
   (`specte-model`, `specte-sim`) fail formatting and lint at the branch base. That is not
   yours to change; say so in the report.

Stop after 80 tool steps or when step 5 is done, whichever comes first, and report what is done.
Stop at once, and report, if the download cannot be verified, or if the free space on `/` falls
below 10737418240 bytes.

## Standing rules

- English only. No commits, no pushes, no pull requests. Install nothing: the download stays in
  the scratch directory and is not put on any path.
- Disk: before every build read `df --output=avail -B1 / | tail -1`.
- Never kill a process you did not start. When listing processes, show pid, executable and start
  time only, never command lines.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Do not modify anything under `/root/rewrite`, `/root/src/specter-diy`,
  `/root/src/worktrees/specter-diy-testbed`, or other agents' scratch directories.
- Keep tool outputs small: `grep -n` with `head`, never a whole file where ten lines will do.
- A note from the supervisor never means stop. Answer it in one or two sentences and keep working;
  never wait for a reply.
- If a premise of this file is false, record it and continue when the deliverables are unchanged;
  stop and report when they are not.
- If your context was compacted, read this file and the "FOURTH RUN" section of `PROGRESS.md`
  again before continuing.
- When done: no `bitcoind` of yours is running, and no node directory is left
  (`/tmp/specte-core-check-*`).

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output: the checksum and signature lines, the JSON
summary line of both Core runs, the gate results.
