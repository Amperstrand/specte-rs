# Task: specte-wallet, the wallet core, first slice (Part 09)

You are a Bitcoin-protocol engineer. Goal: the first slice of the wallet core for specte-rs, a
crate `specte-wallet` that runs without an operating system, checked against public test vectors
and against answers recorded from the legacy device. Another agent designed the method; you
implement a slice of it. Start your first reply with one line naming this task file.

## Read first (all read-only)

- `/root/rewrite/specte-rs/docs/research/wallet-test-vectors.md`: sections 3 and 4 and "Steal
  these five". Its vector schema (4.1), its harvest passes (4.2), its replay rules (4.3) and its
  order of oracles (4.4) are binding for this task.
- `/root/rewrite/specte-rs/docs/playbook/prior-art.md`, sections 1 to 3: crate choices and the
  legacy feature inventory.
- The legacy wallet code at `/root/src/worktrees/specter-diy-testbed`: `src/apps/wallets/`,
  `src/apps/xpubs/`, `src/keystore/`, and the vendored `f469-disco/libs/common/embit/`. Read it
  for meaning and to record answers. The Rust code is written from the standards and from the
  recorded answers, not translated line by line.

## Where things are

- A worktree already exists: `/root/src/worktrees/specte-rs-wallet-core`, branch
  `amperstrand/specter-wallet-core`, created from the lane's `main`. Do not switch branches.
- Never write under `/root/rewrite/specte-rs`: that is another agent's working tree.
- The crate lives at `rust/wallet`, package name `specte-wallet`, manifest in the style of
  `rust/sim/Cargo.toml`. Add it to the member list in `rust/Cargo.toml`.
- Vector files at the worktree root: `vectors/external/` (public vectors),
  `vectors/legacy/` (recorded from the legacy), `vectors/manifest.json`.
- Scratch directory: `/tmp/opencode/specter-wallet/`. Build output only in
  `/tmp/opencode/specter-wallet/target` (`export CARGO_TARGET_DIR=...`). A Python environment, if
  you need one, goes there too.

## Scope of the first slice (Bitcoin only)

In: BIP-39 (12 and 24 words) to seed; BIP-32 derivation with user-chosen paths; master
fingerprint; xpub export for the paths the device offers (`src/apps/xpubs/xpubs.py`); descriptor
wallets, single-key (`pkh`, `wpkh`, `sh(wpkh)`) and multisig (`sh(multi(...))`, `wsh(multi(...))`,
`sh(wsh(multi(...)))`), sorted and unsorted as the legacy accepts them; address derivation over an
index range; PSBT parse, sign (legacy and SegWit v0 sighashes; sighash types ALL, NONE, SINGLE,
each with and without ANYONECANPAY), finalize, extract; networks main, test, signet, regtest.

Out, listed in the crate README under "left out": taproot, Liquid, BIP-85, message signing, UR and
QR codecs, the legacy storage file formats, the PIN scheme.

## Crates

- `bitcoin` 0.32 (the stable line), `bip39`, `miniscript`. Use the `secp256k1` that `bitcoin`
  re-exports, so two versions of the C library never coexist.
- Take the newest `miniscript` that builds without `std`. The prior-art survey could not establish
  which that is: establish it, and write the answer in the README.
- `serde_json` and a per-vector test crate (`rstest` or `test-case`) for the test harness only.
- Pin exact versions, as the lane pins its renderer.
- If a crate does not build for the board target, keep it out of the core behind a small trait and
  say so in the report.

## What to deliver, in this order

Each step is green before the next starts. After each step, write what is done to
`/tmp/opencode/specter-wallet/PROGRESS.md`.

1. Crate skeleton; mnemonic to seed; derivation; fingerprint; xpub. The vector harness: it loads
   every JSON file under `vectors/` and runs one test per vector, named by the vector id, with
   the `compare` rules implemented once. Public vectors for BIP-32, BIP-49 and BIP-84 (harvest
   pass H1), each file with provenance: repository, commit, path.
2. Descriptors and addresses. Recorded legacy vectors (harvest pass H3): run the legacy's native
   tests under CPython with a tracing shim of yours, import the legacy read-only, and record one
   vector per call of the pure wallet functions behind `fingerprint`, `xpub`, `addwallet` and
   `showaddr`.
3. PSBT sign, finalize and extract. Public vectors from the HWI file `test/test/data/test_psbt.json`
   (every valid PSBT round-trips, every invalid one is rejected) and from BIP-174; recorded legacy
   `sign` vectors. Nonces are deterministic (RFC 6979). A legacy-recorded signature is compared
   with the `verify-signature` rule unless you establish that the legacy nonce is deterministic.
   One Bitcoin Core check, the fourth oracle: every PSBT the crate signs must be accepted by
   `finalizepsbt` with `complete: true` on a private regtest node. Reuse the disposable-node code
   read-only: import `util/controller.py` from
   `/root/src/worktrees/specter-diy-testbed/test/integration` with `PYTHONDONTWRITEBYTECODE=1`,
   inside a network namespace of your own. Never use the shared node on port 18443.
4. Board build: `cargo build -p specte-wallet --target thumbv7em-none-eabihf --no-default-features`,
   then one release build, and a size table (text and data) in the crate README. It need not fit
   yet. If the machine kills the release build, report the debug numbers.
5. Crate README: what is verified, what is not, what is left out, how to regenerate the vectors,
   and the ledger of every disagreement between the legacy and the standards.

Stop after about 150 tool steps or when step 5 is done, whichever comes first, and report what is
done. A part of the slice, finished cleanly, is a good result.

## Definition of done (for the steps you reach)

- `cargo test --workspace` is green: the lane's two crates stay green and the new tests are
  visible in the output. `cargo fmt --check` is clean.
  `cargo clippy --workspace --all-targets -- -D warnings` is clean.
- At least 40 public vectors and at least 20 recorded legacy vectors by the end of step 3. Every
  vector file states its provenance. The manifest lists counts per kind and per source.
- No vector is typed by hand. Every vector is produced by a script that is part of the change, so
  it can be regenerated.
- The board build without `std` succeeds and its size numbers are written down.

## Standing rules

- English only. No commits, no pushes, no pull requests; end with `git status --short` and
  `git diff --stat`.
- Disk: before every build read `df --output=avail -B1 / | tail -1`. Below 10737418240 (10 GB):
  stop building and report. The work done stays as it is.
- Never kill a process you did not start. When listing processes, show pid, executable and start
  time only, never command lines. A private node you start is stopped and its directory removed
  before you finish.
- A check that cannot decide is reported as "not established". Never guess.
- A failing vector is never deleted, edited or relaxed to make the suite green. It stays in the
  files and goes into the ledger with a note.
- Mnemonics in vectors are public test vectors from the standard files or the legacy tests,
  never anything else.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Do not modify anything under `/root/src/worktrees/specter-diy-testbed` or
  `/root/src/specter-diy`.
- If a premise of this file is false, stop and report what you found.
- If your context was compacted, read this file and `PROGRESS.md` again before continuing.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output, the vector counts per kind, and the size
numbers.
