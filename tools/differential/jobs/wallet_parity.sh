#!/usr/bin/env bash
# wallet_parity.sh — the two writings of a case's key, printed side by side inside the guest
# (SPECTER-DIFF-FUZZ, ops #761, leg 3). wallet-6 measured that the driver's twelve words for an
# id are not tools/differential/real_wallet.py's (75 characters against 74); both sides are
# standard HMAC-SHA256 and BIP-39 by construction, so this job prints what each side computes,
# each held to a vector of its own first, and says where the two stop agreeing:
#
#   python  HMAC-SHA256("key", "The quick brown fox…") (RFC 2202 §3, test case 2), the entropy
#          hex of three ids, BIP-39's words for 128 zero bits, the words' length and digest
#   rust    the same, from a #[cfg(test)] module appended to touch_seq.rs IN THIS GUEST ONLY
#   then    the example's five tests with --nocapture (the fifth's failing line, by file:line)
#          and test_real_wallet.py against the unmodified binary
#
# No word of any id's key is printed: lengths and digests only (the zero-entropy vector is
# BIP-39's own, public). Egress: the tool's default list; builds are --offline --locked.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target" HOST_TARGET=x86_64-unknown-linux-gnu
mkdir -p build
TOUCH=$CARGO_TARGET_DIR/$HOST_TARGET/debug/examples/touch_seq
for t in vendor.tar rust/board/vendor.tar; do d=$(dirname "$t")/$(basename "$t" .tar); [ -d "$d" ] || tar -xf "$t" -C "$(dirname "$t")"; done
python3 -m venv --system-site-packages .venv
PY=.venv/bin/python
say() { echo "WALLET-PARITY: $*"; }
t0=$(date +%s)
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) head=$(cat jobs/HEAD 2>/dev/null || echo unnamed)"
# ---- the unmodified driver, for the host's test against the binary
if (cd rust/board && cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-touch.log"); then
  say "touch_seq built in $(( $(date +%s) - t0 )) s sha256=$(sha256sum $TOUCH | cut -c1-64)"
else
  say "touch_seq build FAILED (offline)"; grep -E "^error|^Caused by" build/cargo-touch.log | head -6 | sed 's/^/WALLET-PARITY-DETAIL: /'
  echo "WALLET-PARITY-RECEIPT-BEGIN"; echo '{"build": false}'; echo "WALLET-PARITY-RECEIPT-END"; exit 0
fi
# ---- the Python side, held to its vectors first
$PY - <<'PYEOF' 2>&1 | tee build/parity-python.log
import hashlib, hmac, importlib.metadata as m, json, subprocess, sys
sys.path.insert(0, "tools/differential")
import real_wallet as rw
said = hmac.new(b"key", b"The quick brown fox jumps over the lazy dog", hashlib.sha256).hexdigest()
print("WALLET-PARITY: python hmac vector rfc2202-2 = %s %s" % (said, "MATCH" if said == "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8" else "MISMATCH"))
try:
    version = m.version("mnemonic")
except Exception as e:
    version = "none (%s)" % e
eng = rw._mnemonic()
if eng is None:
    print("WALLET-PARITY: python mnemonic package MISSING")
else:
    print("WALLET-PARITY: python mnemonic %s words=%d first=%s" % (version, len(eng.wordlist), eng.wordlist[:3]))
    print("WALLET-PARITY: python zero-entropy words = %s" % eng.to_mnemonic(bytes(16)))
    print("WALLET-PARITY: python bytes(range(16)) words = %s" % eng.to_mnemonic(bytes(range(16))))
for cid in ["touch-2026-12-31-0001", "touch-2026-12-31-0002", 0]:
    ent = rw.case_entropy(cid)
    words = rw.words_of(cid)
    print("WALLET-PARITY: python id=%r entropy=%s words_len=%d words_sha256=%s" % (cid, ent.hex(), len(words), hashlib.sha256(words.encode()).hexdigest()))
PYEOF
# ---- the Rust side: a test module appended to the example in this disposable guest only
cp rust/board/device/examples/touch_seq.rs build/touch_seq.rs.before
cat >> rust/board/device/examples/touch_seq.rs <<'RSEOF'

#[cfg(test)]
mod parity_diag {
    use super::*;
    fn hex(bytes: &[u8]) -> String {
        bytes.iter().map(|b| format!("{b:02x}")).collect()
    }
    /// The derivation as the host writes it (tools/differential/real_wallet.py): HMAC-SHA256
    /// held to RFC 2202 test case 2, the entropy of ids, BIP-39's words for 128 zero bits.
    #[test]
    fn the_derivation_as_the_host_writes_it() {
        let vector = hex(&hmac_sha256(b"key", b"The quick brown fox jumps over the lazy dog"));
        eprintln!("WALLET-PARITY: rust hmac vector rfc2202-2 = {vector} {}", if vector == "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8" { "MATCH" } else { "MISMATCH" });
        assert_eq!(vector, "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8");
        let zero = RealCrypto::with_entropy(Network::Regtest, Box::new(CaseEntropy([0u8; 16]))).generate(12).expect("twelve words of zero entropy");
        eprintln!("WALLET-PARITY: rust zero-entropy words = {zero}");
        assert_eq!(zero, "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about");
        let mut sixteen = [0u8; 16];
        for (i, b) in sixteen.iter_mut().enumerate() { *b = i as u8; }
        let range = RealCrypto::with_entropy(Network::Regtest, Box::new(CaseEntropy(sixteen))).generate(12).expect("twelve words");
        eprintln!("WALLET-PARITY: rust bytes(range(16)) words = {range}");
        for id in ["touch-2026-12-31-0001", "touch-2026-12-31-0002", "0"] {
            let entropy = case_entropy(id);
            let words = RealCrypto::with_entropy(Network::Regtest, Box::new(CaseEntropy(entropy))).generate(12).expect("twelve words");
            eprintln!("WALLET-PARITY: rust id={id:?} entropy={} words_len={} words_sha256={}", hex(&entropy), words.chars().count(), sha256_hex(&words));
        }
    }
}
RSEOF
say "diag module appended to touch_seq.rs in this guest ($(wc -l < rust/board/device/examples/touch_seq.rs) lines, was $(wc -l < build/touch_seq.rs.before))"
(cd rust/board && cargo test --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq -- --nocapture --test-threads=1 > "$OLDPWD/build/touch-tests.log" 2>&1); rc_tests=$?
say "cargo test --example touch_seq rc=$rc_tests $(grep -E '^test result:' build/touch-tests.log | tail -1)"
grep -E "^test .* \.\.\. (ok|FAILED|ignored)" build/touch-tests.log | sed 's/^/WALLET-PARITY-TEST: /'
grep -E "^WALLET-PARITY: rust" build/touch-tests.log
# the failures block whole: the panic's message and location say which call of the test escaped
awk '/^failures:$/{f=1} /^test result:/{f=0} f' build/touch-tests.log | cut -c1-400 | sed 's/^/WALLET-PARITY-FAIL: /'
grep -E "panicked at" build/touch-tests.log | cut -c1-300 | sed 's/^/WALLET-PARITY-PANIC: /'
# the driver's binary is the one built before the append; say so
cmp -s rust/board/device/examples/touch_seq.rs build/touch_seq.rs.before && say "UNEXPECTED: the example is unmodified" || say "the binary under test was built before the append (a #[cfg(test)] module only; no product code)"
# ---- the host's test against the unmodified binary
TOUCH_SEQ_BIN=$TOUCH $PY tools/differential/test_real_wallet.py -v > build/test-real-wallet.log 2>&1; rc_py=$?
say "test_real_wallet.py rc=$rc_py $(grep -E '^Ran [0-9]+ tests' build/test-real-wallet.log); $(tail -1 build/test-real-wallet.log)"
grep -E "^(FAIL|ERROR): " -A9 build/test-real-wallet.log | grep -E "^(FAIL|ERROR): |Error|assert|File \"tools" | cut -c1-300 | sed 's/^/WALLET-PARITY-DETAIL: /'
say "elapsed $(( $(date +%s) - t0 )) s"
echo "WALLET-PARITY-RECEIPT-BEGIN"
python3 - "$rc_tests" "$rc_py" "$t0" <<'PYEOF'
import hashlib, json, os, subprocess, sys, time
rc_tests, rc_py, t0 = sys.argv[1:4]
def sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None
tests = open("build/touch-tests.log").read()
lines = tests.splitlines()
failure_block = []
if "failures:" in lines:
    for l in lines[lines.index("failures:"):]:
        if l.startswith("test result:"):
            break
        failure_block.append(l[:400])
receipt = {
    "format": "specte-diff-fuzz-receipt/v1", "job": "wallet-parity", "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761,
    "guest": {"host": subprocess.getoutput("hostname"), "nproc": os.cpu_count()},
    "head": open("jobs/HEAD").read().strip() if os.path.exists("jobs/HEAD") else None,
    "driver_sha256": sha("build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq"),
    "rust": {"rc": rc_tests, "result": [l for l in tests.splitlines() if l.startswith("test result:")],
             "tests": [l for l in tests.splitlines() if l.startswith("test ") and "..." in l],
             "panics": [l[:300] for l in tests.splitlines() if "panicked at" in l],
             "failure_block": failure_block,
             "parity": [l for l in tests.splitlines() if l.startswith("WALLET-PARITY: rust")]},
    "python": {"rc": rc_py, "parity": [l for l in open("build/parity-python.log").read().splitlines() if l.startswith("WALLET-PARITY:")]},
    "tree_modified_in_guest": "a #[cfg(test)] module appended to rust/board/device/examples/touch_seq.rs for this job only; the binary under test was built before it",
    "elapsed_s": int(time.time()) - int(t0),
    "egress": "denied for the whole run (allow.run.list); the proxy's decisions are in the console",
}
print(json.dumps(receipt, indent=1, sort_keys=True))
PYEOF
echo "WALLET-PARITY-RECEIPT-END"
