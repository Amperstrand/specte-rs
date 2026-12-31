#!/usr/bin/env bash
# wallet-probe.sh — the touch_seq driver with the real wallet behind `boot.wallet = "real"`,
# read the way the driver answers ({"id", "answer"} per line). Inside the guest (cwd: the
# checkout ci-jobvm.sh unpacked): the example built offline, the example's own tests, the host
# side's tests (tools/differential/test_real_wallet.py, with the driver held to the module),
# then one case per wallet name over the tier's states with a table of what each boot said
# (vector against real) and the redaction classified against the control — the same case with
# the recorded answers. Egress denied for the whole run. One receipt between WALLET-BEGIN/END.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target"
HOST=x86_64-unknown-linux-gnu
t0=$(date +%s)
mkdir -p build
say() { echo "WALLET: $*"; }
for t in vendor.tar rust/board/vendor.tar; do
  d=$(dirname "$t")/$(basename "$t" .tar)
  [ -d "$d" ] || { tar -xf "$t" -C "$(dirname "$t")" && say "unpacked $t ($(ls "$d" | wc -l) crates)"; }
done
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) user=$(id -un)"
python3 -m venv --system-site-packages .venv || say "venv failed"
PY=.venv/bin/python
DRV=build/cargo-target/$HOST/debug/examples/touch_seq

tc0=$(date +%s)
if (cd rust/board && cargo build --locked --offline -q --target $HOST -p specte-device --example touch_seq 2> "$OLDPWD/build/wallet-build.log"); then
  say "touch_seq built in $(( $(date +%s) - tc0 )) s sha256=$(sha256sum $DRV | cut -c1-64)"
  BUILD_OK=1
else
  say "touch_seq build FAILED (offline) after $(( $(date +%s) - tc0 )) s"; BUILD_OK=0
  grep -E "^error|-->" build/wallet-build.log | head -40 | sed 's/^/WALLET-DETAIL: /'
fi

if [ "$BUILD_OK" = 1 ]; then
  (cd rust/board && cargo test --locked --offline -q --target $HOST -p specte-device --example touch_seq > "$OLDPWD/build/wallet-test-example.log" 2>&1); rc_te=$?
  say "cargo test --example touch_seq rc=$rc_te $(grep -E 'test result:' build/wallet-test-example.log | tr '\n' ';' | cut -c1-200)"
  [ "$rc_te" = 0 ] || grep -E -A3 "^error|^  --> |panicked at|left:|right:|FAILED" build/wallet-test-example.log | head -60 | sed 's/^/WALLET-DETAIL: /'
  (cd rust/board && cargo test --locked --offline -q --target $HOST -p specte-device --test kept > "$OLDPWD/build/wallet-test-kept.log" 2>&1); rc_k=$?
  say "cargo test -p specte-device --test kept (not this package's file; the FAT tools of the image) rc=$rc_k $(grep -E 'test result:' build/wallet-test-kept.log | tr '\n' ';' | cut -c1-160)"
  [ "$rc_k" = 0 ] || grep -E "panicked at|No such file|not found|Command" build/wallet-test-kept.log | head -8 | sed 's/^/WALLET-DETAIL: /'
  which mkfs.vfat mdir mcopy 2>&1 | sed 's/^/WALLET-DETAIL: fat tool: /'
  say "touch_seq hello: $(printf '%s\n' '{"id": 0, "cmd": "hello"}' | $DRV | cut -c1-300)"
fi

# the host side's tests, with the driver held to the module
if [ "$BUILD_OK" = 1 ]; then
  (TOUCH_SEQ_BIN=$DRV $PY tools/differential/test_real_wallet.py -v > build/wallet-py-test.log 2>&1); rc_py=$?
  say "test_real_wallet.py rc=$rc_py $(grep -E '^(Ran|OK|FAILED)' build/wallet-py-test.log | tr '\n' ';')"
  grep -E "skipped|FAIL:|ERROR:|Error|AssertionError" build/wallet-py-test.log | head -12 | sed 's/^/WALLET-DETAIL: /'
fi

# the driver by hand: hello, then a case per wallet name over the tier's states; the table and the redaction
if [ -e "$DRV" ]; then
  $PY - "$DRV" <<'PY' | sed 's/^/WALLET: /'
import json, re, subprocess, sys
drv = sys.argv[1]
STATES = [("input.passphrase", {}), ("numeric.account", {}), ("pin.enter", {}), ("pin.setup.choose", {}), ("wallet.rename", {}),
          ("mnemonic.new", {}), ("mnemonic.recover", {}), ("xpub", {"network": "regtest"}), ("wallet.address", {"network": "regtest"}),
          ("wallet.export.qr", {"network": "regtest"}), ("bip85.mnemonic", {"network": "regtest"}), ("xpubs.account", {"network": "regtest", "pin_set": True})]
EVENTS = [{"t": "poll"}, {"t": "clock", "ns": 400000000}, {"t": "host", "line": "fingerprint"}, {"t": "host", "line": "xpub m/84h/0h"}, {"t": "poll"}]
cases, where, n = [{"id": 0, "cmd": "hello"}], {}, 1
for state, vars_ in STATES:
    for wallet in ("vector", "real"):
        cases.append({"id": n, "cmd": "touch_seq", "v": 1, "boot": {"state": state, "vars": vars_, "wallet": wallet, "clock_ns": 0}, "events": EVENTS})
        where[n] = (state, wallet); n += 1
cases.append({"id": n, "cmd": "touch_seq", "v": 1, "boot": {"state": "pin.enter", "vars": {}, "wallet": "no-such-wallet", "clock_ns": 0}, "events": []}); where[n] = ("pin.enter", "no-such-wallet"); n += 1
cases.append({"id": "touch-2026-12-31-0007", "cmd": "touch_seq", "v": 1, "boot": {"state": "pin.enter", "vars": {"network": "magic"}, "wallet": "real", "clock_ns": 0}, "events": []}); where[n] = ("pin.enter", "real-magic-net"); n += 1
cases.append({"id": "touch-2026-12-31-0007", "cmd": "touch_seq", "v": 1, "boot": {"state": "pin.enter", "vars": {}, "wallet": "real", "clock_ns": 0}, "events": [{"t": "poll"}, {"t": "reset"}, {"t": "poll"}]}); where[n] = ("pin.enter", "real-reset"); n += 1
p = subprocess.run([drv], input="".join(json.dumps(c) + "\n" for c in cases), capture_output=True, text=True, timeout=900)
out = []
for line in p.stdout.splitlines():
    try: out.append(json.loads(line))
    except ValueError: out.append({"non-json": line[:200]})
json.dump({"rc": p.returncode, "stderr_tail": p.stderr[-1500:], "answers": out}, open("build/wallet-probe.json", "w"), indent=1)
hello = next((a for a in out if isinstance(a, dict) and a.get("id") == 0), None)
print("hello:", json.dumps(hello)[:300] if hello else "NONE", "rc", p.returncode)
for a in out:
    if not isinstance(a, dict) or a.get("id") == 0: continue
    state, wallet = where.get(a.get("id"), ("?", "?"))
    ans = a.get("answer") if isinstance(a, dict) else None
    if not isinstance(ans, dict):
        print("case", a.get("id"), state, wallet, "NOT AN ANSWER", str(a)[:120]); continue
    if "panic" in ans: print("case", a.get("id"), state, wallet, "PANIC", str(ans["panic"])[:220]); continue
    if ans.get("unreachable"): print("case", a.get("id"), state, wallet, "unreachable", str(ans["unreachable"])[:160]); continue
    w = ans["trace"][0]["widgets"]; areas = w["areas"]
    up = ans["trace"][0]["event"].get("wallet_up")
    fp = (up or {}).get("fingerprint")
    said = [s for step in ans["trace"] for s in step["said"]]
    red = sum(1 for s in said if isinstance(s, dict) and s.get("redacted"))
    results = [s.get("result") for s in said if isinstance(s, dict) and s.get("event") == "host"]
    print("case", a.get("id"), state, wallet, "template", w["template"], "keys", len(w["keys"]), "buttons", len(w["buttons"]),
          "areas", [(x.get("masked"), x.get("len"), "R" if x.get("redacted") else "p") for x in areas][:6], "steps", len(ans["trace"]),
          "said", len(said), "redacted", red, "host-results", [json.dumps(r)[:60] for r in results][:2], "up", json.dumps(up)[:160] if up else "-")
try:
    from mnemonic import Mnemonic
    words = set(Mnemonic("english").wordlist)
except Exception as e:
    words = set(); print("wordlist unavailable:", e)
def strings(v, out):
    if isinstance(v, dict):
        for k, x in v.items():
            if k not in ("sha256", "event"):   # the digests are the redaction; `event` echoes the case, the host's own input
                strings(x, out)
    elif isinstance(v, list):
        for x in v: strings(x, out)
    elif isinstance(v, str): out.append(v)
    return out
control = set()
for a in out:
    if isinstance(a, dict) and where.get(a.get("id"), ("", ""))[1] == "vector":
        control.update(re.findall(r"[a-z]{4,}", " ".join(strings(a, [])).lower()))
hits, digests, stray = {}, {}, {}
for a in out:
    if not isinstance(a, dict) or not where.get(a.get("id"), ("", ""))[1].startswith("real"): continue
    ans = a.get("answer") or {}
    for t in strings(ans, []):
        for w in re.findall(r"[a-z]{4,}", t.lower()):
            if w in words and w not in control: hits.setdefault(w, set()).add(where[a["id"]][0])
    raw = json.dumps(ans)
    for h in set(re.findall(r"\b[0-9a-fA-F]{32,}\b", raw)):
        if ('"sha256": "%s"' % h) in raw: digests[h] = where[a["id"]][0]
        else: stray.setdefault(h[:16], set()).add(where[a["id"]][0])
print("redaction: bip39 words in the real answers that the vector control of the same case does not say:", len(hits), {k: sorted(v) for k, v in sorted(hits.items())})
print("redaction: hex runs >=32 in the real answers:", len(digests) + len(stray), "of which sha256 values (the redaction):", len(digests), "others:", {k: sorted(v) for k, v in sorted(stray.items())})
print("redaction: areas redacted in real answers:", sum(1 for a in out if isinstance(a, dict) and where.get(a.get("id"), ("", ""))[1].startswith("real") for st in (a.get("answer") or {}).get("trace", []) for x in st["widgets"]["areas"] if x.get("redacted")), "of", sum(1 for a in out if isinstance(a, dict) and where.get(a.get("id"), ("", ""))[1].startswith("real") for st in (a.get("answer") or {}).get("trace", []) for x in st["widgets"]["areas"]))
PY
  rc=$?
  say "probe rc=$rc stderr: $(python3 -c 'import json,sys; d=json.load(open("build/wallet-probe.json")); print(d["rc"], repr(d["stderr_tail"][-300:]))' 2>/dev/null)"
fi

echo "WALLET-RECEIPT-BEGIN"
$PY - "$BUILD_OK" "$(( $(date +%s) - t0 ))" <<'PY'
import json, sys
build_ok, elapsed = sys.argv[1], int(sys.argv[2])
def slurp(name):
    try: return open(name).read()
    except OSError: return ""
def results(name):
    return [l.strip() for l in slurp(name).splitlines() if l.startswith("test result:")]
receipt = {"format": "specte-diff-fuzz-receipt/v1", "job": "wallet-probe", "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761,
           "touch_seq_built": build_ok == "1",
           "tests": {"example": results("build/wallet-test-example.log"), "kept": results("build/wallet-test-kept.log"),
                     "python": [l.strip() for l in slurp("build/wallet-py-test.log").splitlines() if l.startswith(("Ran ", "OK", "FAILED"))]},
           "elapsed_s": elapsed}
print(json.dumps(receipt, indent=1, sort_keys=True))
PY
echo "WALLET-RECEIPT-END"
