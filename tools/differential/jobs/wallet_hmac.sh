#!/usr/bin/env bash
# wallet_hmac.sh — the driver's HMAC-SHA256 held to RFC 4231 and to OpenSSL, inside the guest
# (SPECTER-DIFF-FUZZ, ops #761, leg 3). recon-b-parity2 measured that `case_entropy` in
# touch_seq.rs and `case_entropy` in real_wallet.py do not agree for an id, while each side's
# HMAC-SHA256 matched RFC 2202's test case 2 (a three-byte key) and both word lists and
# conversions agreed on two public vectors; OpenSSL on the HP host agreed with Python. So the
# example's `hmac_sha256` is asked for more than one key length: RFC 4231's cases 1, 2, 3 and 6
# (keys of 20, 4, 20 and 131 bytes), the id (a 17-byte key) against the value OpenSSL gives,
# and a hand-built HMAC from plain SHA-256 — to say whether the engine or the hash differs.
# The example's tests are run too, with the line after each `panicked at` printed.
# A #[cfg(test)] module is appended to touch_seq.rs IN THIS GUEST ONLY; no product code.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target" HOST_TARGET=x86_64-unknown-linux-gnu
mkdir -p build
for t in vendor.tar rust/board/vendor.tar; do d=$(dirname "$t")/$(basename "$t" .tar); [ -d "$d" ] || tar -xf "$t" -C "$(dirname "$t")"; done
say() { echo "WALLET-HMAC: $*"; }
t0=$(date +%s)
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) head=$(cat jobs/HEAD 2>/dev/null || echo unnamed)"
cat >> rust/board/device/examples/touch_seq.rs <<'RSEOF'

#[cfg(test)]
mod hmac_diag {
    use super::*;
    fn hex(bytes: &[u8]) -> String { bytes.iter().map(|b| format!("{b:02x}")).collect() }
    fn manual(key: &[u8], data: &[u8]) -> [u8; 32] {
        // RFC 2104 from plain SHA-256 alone: no HmacEngine; a key longer than a block is hashed first
        let hashed = if key.len() > 64 { sha256::Hash::hash(key).to_byte_array().to_vec() } else { key.to_vec() };
        let mut block = [0u8; 64];
        block[..hashed.len()].copy_from_slice(&hashed);
        let inner: Vec<u8> = block.iter().map(|b| b ^ 0x36).chain(data.iter().copied()).collect();
        let outer: Vec<u8> = block.iter().map(|b| b ^ 0x5c).chain(sha256::Hash::hash(&inner)[..].iter().copied()).collect();
        sha256::Hash::hash(&outer).to_byte_array()
    }
    #[test]
    fn the_hmac_of_the_driver_against_rfc4231_and_openssl() {
        let cases: [(&str, &[u8], &[u8], &str); 6] = [
            ("rfc4231-1 key=0x0b*20", &[0x0b; 20], b"Hi There", "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
            ("rfc4231-2 key=Jefe", b"Jefe", b"what do ya want for nothing?", "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
            ("rfc4231-3 key=0xaa*20 data=0xdd*50", &[0xaa; 20], &[0xdd; 50], "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"),
            ("rfc4231-6 key=0xaa*131", &[0xaa; 131], b"Test Using Larger Than Block-Size Key - Hash Key First", "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
            ("rfc2202-2 key=key", b"key", b"The quick brown fox jumps over the lazy dog", "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8"),
            ("openssl key=specter-diff-fuzz id=touch-2026-12-31-0001", b"specter-diff-fuzz", b"touch-2026-12-31-0001", "3428d69ff1e27cebbe18c11539194cebb0addec1abc16636366dfdcd2abf82ed"),
        ];
        for (name, key, data, want) in cases {
            let got = hex(&hmac_sha256(key, data));
            let hand = hex(&manual(key, data));
            eprintln!("WALLET-HMAC: rust {:<52} engine={} manual={} want={}", name, got, hand, want);
            assert_eq!(got, want, "{name}: the engine's HMAC");
            assert_eq!(hand, want, "{name}: the hand-built HMAC");
        }
        let id = "touch-2026-12-31-0001";
        eprintln!("WALLET-HMAC: rust case_entropy({id})={}", hex(&case_entropy(id)));
        assert_eq!(hex(&case_entropy(id)), "3428d69ff1e27cebbe18c11539194ceb");
    }
}
RSEOF
say "diag module appended ($(wc -l < rust/board/device/examples/touch_seq.rs) lines)"
(cd rust/board && cargo test --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq hmac_diag -- --nocapture --test-threads=1 > "$OLDPWD/build/hmac-diag.log" 2>&1); rc_diag=$?
say "hmac_diag rc=$rc_diag $(grep -E '^test result:' build/hmac-diag.log | tail -1)"
grep -E "^WALLET-HMAC: rust" build/hmac-diag.log | cut -c1-330
grep -E -A4 "panicked at" build/hmac-diag.log | cut -c1-300 | sed 's/^/WALLET-HMAC-PANIC: /'
# ---- the example's own tests: each panic with the lines after it (the message, the state)
(cd rust/board && cargo test --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq -- --nocapture --test-threads=1 > "$OLDPWD/build/touch-tests.log" 2>&1); rc_tests=$?
say "the example's tests rc=$rc_tests $(grep -E '^test result:' build/touch-tests.log | tail -1)"
grep -E "^test .* \.\.\. (ok|FAILED|ignored)" build/touch-tests.log | cut -c1-150 | sed 's/^/WALLET-HMAC-TEST: /'
grep -E -A4 "panicked at" build/touch-tests.log | grep -v -E "^--$" | cut -c1-300 | sed 's/^/WALLET-HMAC-PANIC: /'
say "elapsed $(( $(date +%s) - t0 )) s"
echo "WALLET-HMAC-RECEIPT-BEGIN"
python3 - "$rc_diag" "$rc_tests" "$t0" <<'PY'
import json, os, subprocess, sys, time
rc_diag, rc_tests, t0 = sys.argv[1:4]
text = open("build/hmac-diag.log", errors="replace").read()
tests = open("build/touch-tests.log", errors="replace").read()
print(json.dumps({"format": "specte-diff-fuzz-receipt/v1", "job": "wallet-hmac", "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761,
  "guest": {"host": subprocess.getoutput("hostname"), "nproc": os.cpu_count()},
  "head": open("jobs/HEAD").read().strip() if os.path.exists("jobs/HEAD") else None,
  "diag": {"rc": rc_diag, "lines": [l[:330] for l in text.splitlines() if l.startswith("WALLET-HMAC: rust") or "panicked at" in l],
           "result": [l for l in text.splitlines() if l.startswith("test result:")]},
  "tests": {"rc": rc_tests, "result": [l for l in tests.splitlines() if l.startswith("test result:")],
            "tests": [l for l in tests.splitlines() if l.startswith("test ") and "..." in l],
            "panics": [l[:300] for l in tests.splitlines() if "panicked at" in l or "no entry found" in l or "index out of bounds" in l]},
  "tree_modified_in_guest": "a #[cfg(test)] module appended to rust/board/device/examples/touch_seq.rs for this job only",
  "elapsed_s": int(time.time()) - int(t0),
  "egress": "denied for the whole run (allow.run.list); the proxy's decisions are in the console"}, indent=1, sort_keys=True))
PY
echo "WALLET-HMAC-RECEIPT-END"
