#!/usr/bin/env bash
# wallet_tier.sh — the touch tier with the real wallet, inside the guest (SPECTER-DIFF-FUZZ,
# ops #761, leg 3). What it measures, in this order:
#   1. the example's tests (the key of a case's wallet is the documented one, RFC 4231 and the
#      id's entropy held on both sides; the fifth test landed) and test_real_wallet.py against
#      the built driver (the host's derivation held to the driver's);
#   2. the tier over the nine modes that need no key, `--wallet real` and `--wallet vector`
#      (the control), the same seed and cases — nothing may be broken by the port alone, and
#      the two may differ only where the real wallet derives;
#   3. the redaction of the real answers classified against the control of the same case:
#      no BIP-39 word the control does not say, every hex run of 32 or more a `sha256` value,
#      every area redacted with what the invariants read kept;
#   4. the finding the wallet found, minimized by trying: seven cases of a host request on
#      the xpub screens under both wallets — the shortest that the driver answers with a
#      panic is the finding; the panic's own text is the evidence.
# One receipt between WALLET-TIER-RECEIPT-BEGIN/END. Egress: the tool's default list; the
# build is --offline --locked.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target" HOST_TARGET=x86_64-unknown-linux-gnu
mkdir -p build/wallet-tier
TOUCH=$CARGO_TARGET_DIR/$HOST_TARGET/debug/examples/touch_seq
for t in vendor.tar rust/board/vendor.tar; do d=$(dirname "$t")/$(basename "$t" .tar); [ -d "$d" ] || tar -xf "$t" -C "$(dirname "$t")"; done
python3 -m venv --system-site-packages .venv
PY=.venv/bin/python
say() { echo "WALLET-TIER: $*"; }
t0=$(date +%s)
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) head=$(cat jobs/HEAD 2>/dev/null || echo unnamed)"
if (cd rust/board && cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq 2> "$OLDPWD/build/wallet-tier/cargo.log"); then
  say "touch_seq built in $(( $(date +%s) - t0 )) s sha256=$(sha256sum $TOUCH | cut -c1-64)"
else
  say "touch_seq build FAILED"; grep -E "^error|^Caused by" -A6 build/wallet-tier/cargo.log | head -20 | sed 's/^/WALLET-TIER-DETAIL: /'
  echo "WALLET-TIER-RECEIPT-BEGIN"; echo '{"build": false}'; echo "WALLET-TIER-RECEIPT-END"; exit 0
fi
MODES=pin.enter,input.passphrase,wallet.rename,storage.name,wallet.name_input,numeric.account,derivation.input,mnemonic.recover,mnemonic.new
# ---- 1. the tests
(cd rust/board && cargo test --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq -- --test-threads=1 > "$OLDPWD/build/wallet-tier/example-tests.log" 2>&1); rc_ex=$?
say "the example's tests rc=$rc_ex $(grep -E '^test result:' build/wallet-tier/example-tests.log | tail -1)"
grep -E "^test .* \.\.\. (ok|FAILED|ignored)" build/wallet-tier/example-tests.log | cut -c1-140 | sed 's/^/WALLET-TIER-TEST: /'
grep -E -A3 "panicked at" build/wallet-tier/example-tests.log | grep -v "^--$" | cut -c1-260 | sed 's/^/WALLET-TIER-PANIC: /'
grep -E "^touch_seq: the model panics" build/wallet-tier/example-tests.log | cut -c1-300 | sed 's/^/WALLET-TIER-SAID: /'
TOUCH_SEQ_BIN=$TOUCH $PY tools/differential/test_real_wallet.py -v > build/wallet-tier/test-real-wallet.log 2>&1; rc_py=$?
say "test_real_wallet.py rc=$rc_py $(grep -E '^Ran [0-9]+ tests' build/wallet-tier/test-real-wallet.log); $(tail -1 build/wallet-tier/test-real-wallet.log)"
grep -E "^(FAIL|ERROR): " -A9 build/wallet-tier/test-real-wallet.log | grep -E "^(FAIL|ERROR): |Error|assert" | cut -c1-260 | sed 's/^/WALLET-TIER-DETAIL: /'
# ---- 2. the tier under both wallets, the same cases
$PY tools/differential/touch.py generate --driver $TOUCH --seed 2026-12-31 --cases "${TIER_CASES:-120}" --modes "$MODES" --out build/wallet-tier/cases.jsonl --wallet real > build/wallet-tier/generate.log 2>&1; rc_gen=$?
say "generate rc=$rc_gen: $(tr -d '\n' < build/wallet-tier/generate.log | cut -c1-160)"
for w in real vector; do
  $PY tools/differential/touch.py check --driver $TOUCH --cases-file build/wallet-tier/cases.jsonl --wallet $w --out build/wallet-tier/rows-$w.jsonl > build/wallet-tier/check-$w.log 2>&1; rc_c=$?
  say "check --wallet $w rc=$rc_c: $(tr -d '\n' < build/wallet-tier/check-$w.log | cut -c1-330)"
done
# ---- 4. the panic, minimized by trying (before the receipt; the cases are public)
cat > build/wallet-tier/panic-cases.jsonl <<'JSONL'
{"id": "panic-1", "cmd": "touch_seq", "v": 1, "mode": "xpub", "boot": {"state": "xpub", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": [{"t": "poll"}, {"t": "clock", "ns": 400000000}, {"t": "host", "line": "xpub m/84h/0h"}, {"t": "poll"}]}
{"id": "panic-2", "cmd": "touch_seq", "v": 1, "mode": "xpub", "boot": {"state": "xpub", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": [{"t": "host", "line": "xpub m/84h/0h"}]}
{"id": "panic-3", "cmd": "touch_seq", "v": 1, "mode": "xpub", "boot": {"state": "xpub", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": [{"t": "host", "line": "fingerprint"}]}
{"id": "panic-4", "cmd": "touch_seq", "v": 1, "mode": "xpub", "boot": {"state": "xpub", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": []}
{"id": "panic-5", "cmd": "touch_seq", "v": 1, "mode": "xpubs.account", "boot": {"state": "xpubs.account", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": [{"t": "host", "line": "xpub m/84h/0h"}]}
{"id": "panic-6", "cmd": "touch_seq", "v": 1, "mode": "xpubs.account", "boot": {"state": "xpubs.account", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": []}
{"id": "panic-7", "cmd": "touch_seq", "v": 1, "mode": "menu.main", "boot": {"state": "menu.main", "vars": {"network": "regtest"}, "wallet": "vector", "clock_ns": 0}, "events": [{"t": "host", "line": "xpub m/84h/0h"}]}
JSONL
for w in vector real; do
  $PY tools/differential/touch.py check --driver $TOUCH --cases-file build/wallet-tier/panic-cases.jsonl --wallet $w --out build/wallet-tier/panic-rows-$w.jsonl > build/wallet-tier/panic-$w.log 2>&1
done
say "elapsed $(( $(date +%s) - t0 )) s"
echo "WALLET-TIER-RECEIPT-BEGIN"
$PY - "$rc_ex" "$rc_py" "$rc_gen" "$t0" <<'PY'
import json, os, re, subprocess, sys, time
rc_ex, rc_py, rc_gen, t0 = sys.argv[1:5]
def rows(name):
    try:
        return [json.loads(l) for l in open("build/wallet-tier/" + name) if l.strip()]
    except Exception as e:
        return [{"error": repr(e)}]
def tally(name):
    try:
        return json.load(open("build/wallet-tier/" + name))
    except Exception as e:
        return {"error": repr(e)}
def strings(v, key=None, out=None):
    out = [] if out is None else out
    if isinstance(v, dict):
        for k, item in v.items():
            strings(item, k, out)
    elif isinstance(v, list):
        for item in v:
            strings(item, key, out)
    elif isinstance(v, str):
        out.append((key, v))
    return out
# ---- 3. the redaction of the real answers against the control of the same case
try:
    from mnemonic import Mnemonic
    words = set(Mnemonic("english").wordlist)
except Exception as e:
    words = set()
real, vector = rows("rows-real.jsonl"), rows("rows-vector.jsonl")
control = {r["id"]: r.get("port") for r in vector}
hits, hex_other, areas, areas_kept, json_shape = {}, {}, 0, 0, 0
for r in real:
    c = control.get(r["id"])
    ctrl_words = set(re.findall(r"[a-z]{3,}", " ".join(s for _, s in strings(c)).lower())) if c else set()
    for key, text in strings(r.get("port")):
        for w in re.findall(r"[a-z]{3,}", text.lower()):
            if w in words and w not in ctrl_words:
                hits.setdefault(w, set()).add(r["mode"])
        for h in re.findall(r"\b[0-9a-fA-F]{32,}\b", text):
            if key != "sha256":
                hex_other.setdefault(h[:16], set()).add(key or "?")
    for step in (r.get("port") or {}).get("trace") or []:
        for area in (step.get("widgets") or {}).get("areas") or []:
            if area.get("redacted") is True:
                areas += 1
                if all(k in area for k in ("masked", "len", "print", "sha256")) and re.fullmatch(r"[0-9a-f]{64}", area.get("sha256", "")):
                    areas_kept += 1
# ---- 4. the panic
panics = {}
for w in ("vector", "real"):
    panics[w] = [{"id": r["id"], "events": len(r["case"]["events"]), "verdict": r["verdict"],
                  "panic": ((r.get("port") or {}).get("panic") or "")[:260]} for r in rows("panic-rows-%s.jsonl" % w)]
shortest = min((p for p in panics["vector"] if p["verdict"] == "port-panic"), key=lambda p: p["events"], default=None)
tests = open("build/wallet-tier/example-tests.log", errors="replace").read()
print(json.dumps({"format": "specte-diff-fuzz-receipt/v1", "job": "wallet-tier", "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761,
  "guest": {"host": subprocess.getoutput("hostname"), "nproc": os.cpu_count()},
  "head": open("jobs/HEAD").read().strip() if os.path.exists("jobs/HEAD") else None,
  "driver_sha256": subprocess.getoutput("sha256sum build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq | cut -c1-64"),
  "tests": {"example": {"rc": rc_ex, "result": [l for l in tests.splitlines() if l.startswith("test result:")], "tests": [l for l in tests.splitlines() if l.startswith("test ") and "..." in l],
                        "said": [l[:300] for l in tests.splitlines() if l.startswith("touch_seq: the model panics")],
                        "panics": [l[:300] for l in tests.splitlines() if "panicked at" in l]},
            "test_real_wallet": {"rc": rc_py, "result": [l for l in open("build/wallet-tier/test-real-wallet.log", errors="replace").read().splitlines() if l.startswith("Ran ") or l.startswith("OK") or l.startswith("FAILED")]}},
  "tier": {"cases": len(real), "generate_rc": rc_gen, "real": tally("check-real.log"), "vector": tally("check-vector.log")},
  "redaction": {"bip39_words_unique_to_real": len(hits), "words": {k: sorted(v) for k, v in sorted(hits.items())}, "hex_runs_not_under_sha256": {k: sorted(v) for k, v in sorted(hex_other.items())},
                "areas_redacted": areas, "areas_with_masked_len_print_sha256": areas_kept, "wordlist_size": len(words)},
  "panic": {"cases": panics, "shortest_port_panic_vector": shortest},
  "elapsed_s": int(time.time()) - int(t0),
  "egress": "denied for the whole run (allow.run.list); the proxy's decisions are in the console"}, indent=1, sort_keys=True))
PY
echo "WALLET-TIER-RECEIPT-END"
