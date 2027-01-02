# 2026-12-31 — the first credential-free run of the differential tool on the HP, with the pinned oracle built in (SPECTER-DIFF-FUZZ)

A dated snapshot: it says what was true at its commit. The lane is SPECTER-DIFF-FUZZ
(amperstrand-ops#761; the charter, #442 c8249448863). Everything below ran in one
disposable VM on hp-tg01 (`ci-jobvm.sh shell`, kali-live-headless at 59aea74), from the
stage of this branch at `3717c66`, in the image `specte-diff-fuzz` (sha256
`494e2374…`, built 11:25:32Z on the core `86dbd82e…`). The guest held no credential,
built `--offline --locked` from vendored crates, installed nothing, and — by the
proxy's decision log — used no egress: 0 decisions. The receipt is `smoke-1.receipt.json`
(sha256 `9c55838e…`), the console `smoke-1.console.log` (11,491 bytes as committed, sha256
`33259036…`), the job ended 13:40:38Z. The receipt names the console as 11,489 bytes with
sha256 `5850c608…`: the two disagree, the receipt is the lane's evidence and stays as
committed, and a verifier that reads it against the committed file fails.

## The oracle

`cryptoadvance/specter-diy` at `fa39eb7f9787c59a2a7f47e7970b2f281be606cd`, the pin of
`spec/legacy/inventory.json`, built in the image by the repository's own `make unix`:
`bin/micropython_unix` sha256 `1b6b06e00628a76f433854adba481eafc4d4809b10bdaa352f8e5ac12409721e`,
gcc 14.2.0, "micropython 1 12 3.4.0"; the binary in the guest matched the identity file.
Two things about the pin, measured today: **it is on no branch head** — a clone cannot
check it out, it is fetched by SHA (a pull request keeps it) — and the unix port needs
`libsdl2-dev` (the f469 usermods carry an SDL HAL). This establishes executable delivery
of the oracle to the HP for this lane's runs; it is not the full gate (ops#649).

## What ran, and what it said

| step | result |
|---|---|
| `cargo build -p specte-fuzz-driver` (offline) | 37 s, sha256 `93acdc10…` |
| `test_corpus.py` (the corpus, new) | 25 tests OK |
| `test_orchestrator.py` | 40 tests OK |
| `test_orchestrator_run.py` — real cases through the real oracle | 5 tests OK |
| `orchestrator.py run --seed 2026-12-17 --cases-per-kind 50` | 1,350 cases in 11 s, rc=0: **1,180 parity, 125 known (ledger), 45 unreachable-input, 0 unexplained** |
| `corpus.py add` | 71 entries from 125 finding rows (54 of them kept with generated mnemonics redacted; nothing refused; guard bip39) |
| `cargo build --example touch_seq` (host target, offline) | 20 s, sha256 `c1adc643…` |
| `touch.py probe` × 9 modes | every mode boots; geometry learned from the device (pin.enter: a shuffled pad of 160×120 cells, one masked area, `Next`; the four text screens: **no keys**, `Back`/`Done`; numeric 12 keys; derivation 16; mnemonic.recover: `fix` at x=-380, `Back`, `Next word`, `Done`) |
| `touch.py generate --cases 120` + `check` | 120 sequences through `Session::touch`; the port broke none of its invariants; every case `oracle-gap` (the legacy touch oracle is not wired: NOT_RUN, never parity) |
| `touch.py machine --mode pin.enter` (Hypothesis 6.130.5) | 40 examples, 10 steps, **427 invariant checks**, nothing broken |
| `touch.py shrink` | not exercised: nothing to shrink in this run |

Known and unreachable are not parity. The 71 corpus entries are the known divergences
seen in this run (host_addwallet 13, host_import_mnemonic 13, …), kept with their
provenance; none is a new finding.

### smoke-5 — the lane merged with main (leg 2, 2026-12-31 16:35Z)

The lane branch was merged with `main` at `f8d71c2` (the SeedSigner stack, PRs #642–#649:
the either-frontend `Session`), conflict-free, as `13da050`. The same reference job ran on it
on the HP job host (image `494e2374…`, 6 vCPU / 6 GiB, 113 s, 0 egress decisions): oracle
identity `MATCH` (`1b6b06e0…`), driver built in 36 s, `test_corpus` 25 OK,
`test_orchestrator` 40 OK, `test_orchestrator_run` 5 OK, the fixed-seed differential run rc=0,
touch tier 170 cases with no invariant broken. The vendored crates were unchanged by the merge
(`rust/board/Cargo.lock` gained only the workspace's own `specte-seedsigner` crate), so the
same two tarballs served. What it shows: the lane's tools and the port's touch tier behave the
same on the tree the SeedSigner frontend landed on — the tier itself still runs one profile
(`specter-diy`); a tier that boots the SeedSigner frontend is not written. The receipt is
`smoke-5.receipt.json`, the console `smoke-5.console.log`.

## What this does not prove

- Nothing of the legacy's touch behaviour: the trace simulator's LVGL path is the next
  increment (`tools/legacy_sim/trace_sim.py` clicks by `LV_EVENT_RELEASED` on a widget).
- Nothing of the real wallet on the loopback for touch (`boot.wallet` is `vector`).
- The planted controls (`plants-1`) are a separate receipt, `../2026-12-31-diff-fuzz-controls/`.
- No gate, no merge, nothing activated: shadow mode, as the charter says.
