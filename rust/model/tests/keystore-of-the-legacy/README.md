# Golden `/flash/keystore` written by the legacy Specter-DIY (slice S0, Refs #338)

This directory holds a golden `/flash/keystore/` folder written by the legacy Specter-DIY
firmware's own `FlashKeyStore` (`src/keystore/flash.py`) running on its Unix MicroPython
simulator (`bin/micropython_unix`), together with `fixture.json` recording the metadata and
verification summary.

## Provenance

- **Legacy commit:** `fa39eb7f9787c59a2a7f47e7970b2f281be606cd` (`fa39eb7`, read-only oracle).
- **Generator script:** `rust/model/tests/keystore-of-the-legacy/generate.py`.
- **Network:** regtest only.
- **Test material:** The words stored in `keystore/reckless.abandon` are the repository's
  synthetic test mnemonic (`abandon abandon abandon abandon abandon abandon abandon abandon
  abandon abandon abandon about`, BIP-39 all-zero entropy vector, fingerprint `73c5da0a`), with
  synthetic PIN `"1234"`. Every random byte in this fixture (`secret`, `enc_secret`, and every
  AEAD IV) comes from the fixed deterministic byte sequence
  `bytes((offset + i) & 0xff for i in range(n))` starting at offset `0`, written in `generate.py`
  and substituted for `rng.get_random_bytes`. No real secret, key, seed, or hardware entropy
  was used.

## Files in `keystore/`

Matches sections 1.2 and 1.3 of `docs/research/2026-12-13-keystore-at-rest.md`:

| File | Length | Content | Sealed with |
|---|---:|---|---|
| `secret` | 32 B | 32-byte device secret in clear (`src/keystore/ram.py:155-163`) | none |
| `pin` | 177 B | JSON `{pin, pin_attempts_left, pin_attempts_max}` (`src/keystore/flash.py:161-172`) | `secret` |
| `enc_secret` | 97 B | 32-byte encryption key (`src/keystore/flash.py:182-186`) | `pin_secret = tagged_hash("pin", secret \|\| pin)` |
| `reckless.abandon` | 145 B | UTF-8 test mnemonic (`src/keystore/flash.py:227-243`) | `enc_secret` |

Each sealed file uses `helpers.aead_encrypt(key, b"", plaintext)` (`src/helpers.py:70-82`,
`src/keystore/ram.py:90`): `<compact-len 0x00> <16-byte IV> <AES-256-CBC ciphertext with 0x80 0x00* padding> <32-byte HMAC-SHA256>`.

## Regenerating and verifying

Run `generate.py` with the legacy checkout's MicroPython simulator (`storage_root` is `sys.argv[1]`,
so always pass a scratch directory as the first argument; never edit `keystore/` or `fixture.json`
by hand):

```sh
<legacy>/bin/micropython_unix -X heapsize=64M \
  rust/model/tests/keystore-of-the-legacy/generate.py \
  /tmp/keystore-scratch \
  generate \
  rust/model/tests/keystore-of-the-legacy \
  <legacy>
```

To verify a `keystore/` directory written by the port against the legacy's own `FlashKeyStore`
(used by test B in slice S3):

```sh
<legacy>/bin/micropython_unix -X heapsize=64M \
  rust/model/tests/keystore-of-the-legacy/generate.py \
  /tmp/keystore-verify \
  verify \
  <keystore_dir> \
  1234 \
  abandon \
  <legacy>
```
