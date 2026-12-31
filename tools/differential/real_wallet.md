# The real wallet behind `boot.wallet = "real"` (SPECTER-DIFF-FUZZ, specte-rs#442; amperstrand-ops#761)

The touch tier's driver (`rust/board/device/examples/touch_seq.rs`) boots a case on a device
built for the case alone. Until now the wallet behind the model's `Crypto` seam was the
recorded answers of the spec (`VectorCrypto`, `boot.wallet = "vector"`, the default and
unchanged). With `boot.wallet = "real"` it is the wallet the `loopback` example runs with
`--wallet=real` — `RealCrypto` (`rust/crypto`), on `specte-wallet` — with a key made in memory
from the case id, so the screens that derive (an account's address, a master public key, the
export of a wallet, BIP-85) are driven by the real BIP-39/32/SLIP-77 code and not by a table.

## What "real" means here, and what it does not

- **Real**: `RealCrypto::with_entropy(network, …)` on the network the device is on (the case's
  `vars.network`, else the spec's default `main`, as the model takes it; a name the wallet does
  not know is `driver-gap: wallet network …`), the key made where the device makes one
  (`Crypto::generate(12)`, from the case's entropy in place of the chip's registers) and loaded
  with `Crypto::load_mnemonic`, as the `mnemonic` command of the host loads one. Unlocked from
  there, with the default wallet (`wpkh` at `m/84h/<coin>/0h`), as a device that was given its
  words is.
- **Not**: a keystore at rest, a PIN that is kept, a smartcard, an SD card, a host. Nothing is
  read and nothing is written: the wallet lives as long as the case (a `reset` boots the same
  one again, from the same id).
- **Said in the trace**: the boot entry carries `wallet_up` — how the key was made, twelve
  words, the network, and the fingerprint of the master key as its length and SHA-256 only.
- **A screen the real wallet refuses while it opens is a gap** — `driver-gap: wallet <state>:
  the real wallet refused as the screen opened: <its line>` — never a half-booted screen. A
  `Seam` over the wallet writes down every refusal; the boot reads them after the first screen
  was entered. A refusal *during* the events (a wallet the device does not have, a path it will
  not derive) is the device's own answer to the case, shown as the device shows it, as with the
  recorded answers.
- `hello` says `"wallet": ["vector", "real"]` beside `"commands": ["touch_seq"]`: readers that
  test `"touch_seq" in commands` keep working. Any other name of a wallet is still
  `driver-gap: wallet … is not wired to the loopback here`.

## The derivation (written once here, once in Rust, once in Python)

```
entropy  = HMAC-SHA256(key = b"specter-diff-fuzz", msg = <case id as UTF-8>)[0:16]
words    = BIP-39 English, 12 words, from the 16 bytes (checksum = first 4 bits of SHA-256(entropy))
seed     = PBKDF2-HMAC-SHA512(words, "mnemonic" + "", 2048 rounds)          — the wallet's own
master   = BIP-32 from the seed: HMAC-SHA512(key = b"Bitcoin seed", seed) → key = [0:32], chain = [32:64]
```

The id is the case's `id`: a string as it is, anything else as JSON writes it (`0` is `0`).
The key `specte-diff-fuzz` is a label, not a secret: a case id is public, so the wallet made
here is worth nothing off the case — which is the point. The same id boots the same wallet on
every host and on every rerun. Rust: `case_entropy` in `touch_seq.rs` (the hash functions of
`bitcoin::hashes`, as `rust/wallet/src/bip85.rs` and `rust/crypto/src/message.rs` use them; no
new crate). Python: `tools/differential/real_wallet.py` (standard library alone for the seed,
the keys and the digests; the words need the repository's `mnemonic` package, as `corpus.py`
does for its guard).

## What is redacted (the owner's standing rule of this lane)

With the real wallet nothing the wallet derives reaches the trace:

| where | vector (as before) | real |
|---|---|---|
| `widgets.areas[*]` | `masked`, `len`, `print` (FNV-1a) | the same three **and** `redacted: true`, `sha256` of the text |
| `said[*]` that is an event of the device (`event` field) | as the device said it | kept; its `result` (an answer of the host) is `{redacted, len, sha256}` |
| `said[*]` that is anything else (an answer of the host) | as the device said it | `{redacted: true, len, sha256}` |
| boot entry | `t`, `state`, `wallet` | the same **and** `wallet_up` (the fingerprint of the master key as `len` + `sha256`) |

`print` stays in real mode because `masked_leaks` of `touch.py` reads it; it is the FNV-1a of
the text, not the text, as in vector mode. The shape of an event is never judged, so the
`screen` event the invariants of the host read (`screen.screen`, `seq`) is never mangled: an
event is dropped for its digest only when a text the wallet gave (eight characters or more, and
long, or several words, or hexadecimal) is found inside it. The tests (`touch_seq.rs`,
`mod tests`) hold the whole answer of a long run to: no word of the key (unless the recorded
answers say that word on the same screen too — a label), no run of 32 hexadecimal characters
or more, no run of 26 base-58 characters or more, and every area redacted with its digest.

## The wiring into `tools/differential/touch.py` — for the coordinator (not applied here)

`tools/differential/` belongs to another agent now; this is the change as text. Five lines, the
generator and the check boot the wallet the option names, and nothing else moves:

```diff
@@ the module, under HOSTS
+    WALLET = "vector"   # --wallet: the recorded answers, or the real one with a key made from the case id
@@ generate(), the two cases (lines ~210 and ~232)
-                        "boot": {**MODES[mode], "wallet": "vector", "clock_ns": 0}, "events": events})
+                        "boot": {**MODES[mode], "wallet": WALLET, "clock_ns": 0}, "events": events})
@@ check(), the boot of a case without one (line ~361)
-        boot = case.get("boot") or {**MODES.get(mode, {}), "wallet": "vector", "clock_ns": 0}
+        boot = case.get("boot") or {**MODES.get(mode, {}), "wallet": WALLET, "clock_ns": 0}
@@ main(), the parser and after it
+    parser.add_argument("--wallet", choices=["vector", "real"], default="vector")
+    globals()["WALLET"] = args.wallet
```

`machine()` hardcodes `"wallet": "vector"` too (line ~426) and reads no option: leave it, or
give it `WALLET` the same way. `driver-gap` rows are unchanged: a case the driver cannot boot
is `driver-gap` through `verdict_of`, as today. The redaction makes no reader of `touch.py`
change: `violations` reads `len`, `masked`, `screen.screen`, `seq`, `event`, `pointer`,
`said[].event/cmd/ok`; `masked_leaks` reads `print`.

## On the HP

```
cd rust/board && cargo build --locked --offline --target x86_64-unknown-linux-gnu -p specte-device --example touch_seq
cd rust/board && cargo test  --locked --offline --target x86_64-unknown-linux-gnu -p specte-device --example touch_seq
cd rust/board && cargo test  --locked --offline --target x86_64-unknown-linux-gnu -p specte-device
python3 tools/differential/test_real_wallet.py -v          # TOUCH_SEQ_BIN=<the example> to hold the driver to the module
```

`cargo host-test` is `test --target x86_64-unknown-linux-gnu` (`rust/board/.cargo/config.toml`);
`CARGO_TARGET_DIR` as the stage sets it. The Python test holds the pure-Python RIPEMD-160 to
its published vectors and to OpenSSL's, BIP-32 vector 1 and the BIP-39 vector of Trezor to
their published values, and — where the driver is built and `mnemonic` is installed — the
driver's `wallet_up.fingerprint` to the fingerprint of the master key the module derives:
the cross-check of the two writings of the derivation, by execution.

## Not covered

- A PSBT signed with the real key on the touch tier (the `sign` flow by taps) is not driven
  here; the seam records it when a case reaches it.
- A wallet added by the host, a passphrase set in the settings (another key), the export of
  the words as a QR: reached only through actions the generator does not aim at yet.
- SLIP-132 (the `zpub`/`vpub` form) is not made in Python; the module carries the canonical
  xpub only, and regtest shares testnet's version bytes as rust-bitcoin does.
