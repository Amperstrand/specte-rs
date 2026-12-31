# 2026-12-31 — the real wallet behind `boot.wallet = "real"` of touch_seq (SPECTER-DIFF-FUZZ, specte-rs#442; amperstrand-ops#761)

A dated snapshot of the package `qual/specter-diff-fuzz-wallet-20261231`: the touch tier's driver
(`rust/board/device/examples/touch_seq.rs`) boots a case with the real wallet (`RealCrypto`, the
`loopback` example's `--wallet=real`) behind the model's `Crypto` seam, its key made in memory
from the case id, every wallet text redacted to `{"redacted": true, "len", "sha256"}`; its
tests; the host side of the same derivation (`tools/differential/real_wallet.py`) and its
documentation (`tools/differential/real_wallet.md`, with the `touch.py` wiring for the
coordinator). Every job ran in a disposable VM of this lane on the HP through the queue, offline,
0 egress decisions each. Consoles: `wallet-N.console.log`; the job of rounds 3–5 is
`wallet-probe.sh` here (it reads the driver's answers as the driver gives them, `{"id",
"answer"}` per line, and classifies the redaction against the control: the same case, the same
events, with the recorded answers).

## The commits (base `bf67df2`, the lane head)

| commit | what |
|---|---|
| `1e87cbc` | device: the real wallet behind `boot.wallet=real`, redacted (the six errors of wallet-1, the event-line rule of wallet-2 and the `Map` of wallet-3 fixed into it) |
| `6e9a1b4` | research: wallet-1 — the coordinator's first compile (re-created on top at each rebase) |
| `b9d9c1d` | device: the tests of the real wallet (the `json!(n)` assertions and the panic-holding of wallet-4 fixed into it) |
| `f952c83` | differential: `real_wallet.py` + `test_real_wallet.py` (the BIP-32 master of wallet-4 fixed into it) |
| `fdaa03d` | differential: `real_wallet.md` |
| `b233642| research: `wallet-probe.sh` |

## Measured

| job | tree | build `touch_seq` | `cargo test --example touch_seq` | `cargo test -p specte-device` | `test_real_wallet.py` | driver probe |
|---|---|---|---|---|---|---|
| wallet-1 16:48Z | `5580033` | **6 errors** (HMAC API of `bitcoin_hashes` 0.14.101, `Arc` called as a function, two borrows) | — | — | — | — |
| wallet-2 18:07Z | `a9cbcfd` | ok, 61 s, `5ea40fd6…` | 4 passed, **1 failed** (the test expected an event carrying the wallet's answer to keep its `event`; the rule then redacted the line whole — the rule was the weaker one, changed) | 201 + 4 + … ok; **`--test kept` 2 failed** (`mdir` absent from the image) | — | the job read answers at the top level; the driver answers `{"id","answer"}`: `hello: NONE` is the job's reading. 31 BIP-39 hits all protocol words; 3 hex runs = the digests |
| wallet-3 18:33Z | `4efdb60` | **1 error** (`serde_json::Map` has no `Display`: my fix of wallet-2) | — | — | — | — |
| wallet-4 18:40Z | `8e082ed` | ok, 46 s, `5b7ad7d4…` | 4 passed, **1 failed** (the model panics on the `xpub` screen under a host request — with the recorded answers too: see findings) | `--test kept` 2 failed: `FileNotFoundError: 'mdir'`; `mkfs.vfat` present | Ran 8, **2 failed**: the BIP-32 master key was taken from the seed's bytes instead of HMAC-SHA512("Bitcoin seed", seed) — my bug; the driver cross-check failed as a consequence | hello `"wallet": ["vector","real"]`; the table below |
| wallet-5 18:54Z | `b233642| ok, 38 s, `5b7ad7d4…` (the binary of wallet-4: the test changes touch no code) | 4 passed, **1 failed** (the same test; the model's panic now caught, the test fails at an assertion after it — the message not captured by the job's detail) | `--test kept` 2 failed: `mdir` | Ran 8, **2 failed**: the BIP-32 vector now matches (the fix), the parity byte of a public key asserted wrongly (mine); the driver's fingerprint still not the module's | the table below; redaction 0 / 11-of-11 / 30 of 30 |
| wallet-6 18:59Z | `0ad797a` | ok, 25 s, `a715e3c6…` | 4 passed, **1 failed** (as wallet-5) | `--test kept` 2 failed: `mdir` | Ran 8, **1 failed**: the driver's words and the module's differ for the same id (`len` 75 against 74, digests `2f429067…` against `59d1dffc…`) — `wallet_up.words` says the driver's as its digest, never the words | the table below; redaction 0 / 21-of-21 / 30 of 30 |

## Where this stands

- **Measured green on the HP**: the example builds offline; `hello` offers `["vector","real"]`;
  every state of the tier boots with the real wallet exactly as with the recorded answers
  (template, keys, buttons, areas), twelve states and the reset; an unknown wallet name and an
  unknown network are `driver-gap`; the redaction holds against the control — no BIP-39 word
  unique to the real answers, every hex run of 32 or more a value of a `sha256` key, every text
  area redacted with its digest; four of the example's five tests pass (same id same wallet and
  another id another; every spec state against the recorded answers; names and networks refused;
  400-event sequences over four states without a panic).
- **Open 1 — the fifth example test** (`with_the_real_wallet_no_word_…`) fails after a caught
  panic of the model: the assertion it fails at is not in the job's detail (the detail prints the
  hook's lines of the caught panic). Next: `cargo test --example touch_seq -- --nocapture` on the
  HP, or widen the detail to the `stdout` section of the failure.
- **Open 2 — the two writings of the derivation do not meet yet**: the driver's words for
  `touch-2026-12-31-0001` (75 characters) are not `mnemonic`'s `to_mnemonic` of the module's
  entropy (74). Each side is a valid BIP-39 mnemonic of its own entropy (the Python one is
  checked by `mnemonic`, the Rust one loads and derives), so the entropy — HMAC-SHA256 under
  `specter-diff-fuzz` — differs between `bitcoin_hashes` 0.14.101's `HmacEngine` and Python's
  `hmac`, or one of the two word lists is not the other's. Next: print `case_entropy` on both
  sides for one id (the id is public) and compare, then the words.
- Not this package's: the model panic on the xpub screen under a host request (finding 1), and
  `kept.rs` needing `mdir` (finding 2).

## The driver by hand — one case per wallet name over the tier's states (wallet-4/5)

Events of every case: `poll`, `clock 400 ms`, `host fingerprint`, `host xpub m/84h/0h`, `poll`.
Cases 1–24 use the ids 1–24, so every case boots a wallet of its own (the fingerprint of the
master key differs from case to case, as the derivation says); the two last rows use the id
`touch-2026-12-31-0007`.

| state | `vector` | `real` | note |
|---|---|---|---|
| input.passphrase | template `input`, 2 buttons, areas `[(masked=false, len 0)]` | the same, area redacted | |
| numeric.account | `numeric_input`, 12 keys | the same, redacted | |
| pin.enter | `pin`, 12 keys, 1 button, area masked | the same, redacted | |
| pin.setup.choose | `pin` | the same, redacted | |
| wallet.rename | `input` | the same, redacted | |
| mnemonic.new | `mnemonic_new`, 2 buttons, no area | the same | |
| mnemonic.recover | `mnemonic_recover`, 4 buttons | the same | |
| xpub | **PANIC** `no entry found for key` (model `lib.rs:428`) | **PANIC**, the same | a host request on the xpub screen sends the model to a state the spec does not have — the recorded answers too |
| wallet.address | `wallet_address` | the same | |
| wallet.export.qr | `qr_alert` | the same | |
| bip85.mnemonic | `bip85_mnemonic`, 4 buttons | the same | |
| xpubs.account | **PANIC**, the same | **PANIC**, the same | |
| pin.enter, `wallet: "no-such-wallet"` | `driver-gap: wallet "no-such-wallet" is not wired to the loopback here` | — | refused, as before |
| pin.enter, `network: "magic"`, `real` | — | `driver-gap: wallet network "magic": the real wallet knows main, test, signet and regtest` | a gap, never another network in silence |
| pin.enter, `real`, events `poll, reset, poll` | — | boots, 4 steps, the wallet said | the same id boots the same wallet again |

Redaction, classified against the control (wallet-4): **0** BIP-39 words in the real answers that
the vector control of the same case does not say; **11** hex runs of 32 or more in the real
answers, **11** of them values of a `sha256` key (the redaction itself) and none other; **30 of
30** text areas of the real answers carry `redacted: true` with their digest, and keep `masked`,
`len` and `print`.

## Findings for the lane (none of them this package's file)

1. **A model panic under a host request on the xpub screen** (`xpub`, `xpubs.account`): with
   `{"t":"host","line":"fingerprint"}` or `"xpub m/84h/0h"` among the events the model panics in
   `Model::snapshot` (`rust/model/src/lib.rs:428`, `no entry found for key`) — with the recorded
   answers exactly as with the real wallet. The driver answers `{"panic": …}`, which the tier's
   `verdict_of` names `port-panic`; the touch generator does not aim at the xpub screen yet.
2. **`device/tests/kept.rs` needs `mdir`** (mtools) in the image: two tests fail with
   `FileNotFoundError: 'mdir'` (`mkfs.vfat` is present). Not touched here.
3. The coordinator's `wallet.sh` reads the driver's answers at the top level; the driver answers
   `{"id", "answer"}` per line, as it did before this package — `wallet-probe.sh` reads `.answer`.
