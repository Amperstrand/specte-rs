#!/usr/bin/env bash
# findings_oracle.sh — the divergences of the touch tier classified by (mode, path) and each
# class minimized with the legacy oracle asked at every trial, inside the guest (cwd: the
# checkout ci-jobvm.sh unpacked). Egress denied for the whole run. No gh, no agent.
#
# The cases are touch_oracle.sh's (seed 2026-12-31, 40 + the directed ones over four modes, the
# PIN modes when the pad verifies), so the counts compare with toracle-5's. Then:
#   1. `touch.py check --legacy-touch` over them (the same comparison as toracle-5);
#   2. every divergence grouped by (mode, trace path): the table in the console, the first
#      case of every class shrunk with `touch.py shrink --legacy-touch --keep-path` (a fresh
#      boot of both sides per trial; a trial keeps the sequence when the comparison finds the
#      same place again), its events and the two values at the place said in the console;
#   3. the shrink outputs (robot_regress.py's `touch.py shrink output` shape, one file a
#      class), the rows and the cases brought back through the console as one base64 tarball
#      between TOUCH-ORACLE-FINDINGS-BEGIN/END (nothing else leaves the VM).
# One receipt between TOUCH-ORACLE-RECEIPT-BEGIN/END.
#
#   FINDINGS_TRIALS=12     the most shrink trials a class (each a fresh boot of both sides)
#   FINDINGS_CLASSES=16    the most classes shrunk (the most rows first)
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target"
TRIALS=${FINDINGS_TRIALS:-12}; CLASSES=${FINDINGS_CLASSES:-16}
MODES=input.passphrase,numeric.account,derivation.input,mnemonic.recover
t0=$(date +%s)
mkdir -p build findings
say() { echo "TOUCH-ORACLE: $*"; }
for t in vendor.tar rust/board/vendor.tar; do
  d=$(dirname "$t")/$(basename "$t" .tar)
  [ -d "$d" ] || { tar -xf "$t" -C "$(dirname "$t")" && say "unpacked $t ($(ls "$d" | wc -l) crates)"; }
done
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) mem_kib=$(awk '/MemTotal/{print $2}' /proc/meminfo) user=$(id -un)"
ORACLE=$(cat /opt/legacy/CURRENT 2>/dev/null || echo /no/oracle)
ID=/opt/legacy/ORACLE-IDENTITY.json
ORACLE_MATCH=none
if [ -f "$ID" ] && [ -x "$ORACLE/bin/micropython_unix" ]; then
  now=$(sha256sum "$ORACLE/bin/micropython_unix" | cut -c1-64)
  said=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["commit"], d["micropython_unix_sha256"], d.get("binary_says"), d.get("reached_by",""))' "$ID")
  ORACLE_MATCH=$([ "$now" = "$(echo "$said" | cut -d' ' -f2)" ] && echo MATCH || echo MISMATCH)
  say "oracle identity: $said"
  say "oracle binary now: $now $ORACLE_MATCH"
  export SPECTER_LEGACY_ROOT="$ORACLE"
else
  say "oracle MISSING: $ORACLE — nothing below runs"; ORACLE_MATCH=missing
fi
python3 -m venv --system-site-packages .venv || say "venv failed"
PY=.venv/bin/python
say "python $($PY --version)"
DRIVER=failed
tb0=$(date +%s)
if (cd rust/board && cargo build --locked --offline -q --target x86_64-unknown-linux-gnu -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-touch.log"); then
  DRIVER=built; say "touch_seq built in $(( $(date +%s) - tb0 )) s sha256=$(sha256sum build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq | cut -c1-64)"
else
  say "touch_seq build FAILED (offline)"; grep -E "^error|^Caused by|No such|failed to" build/cargo-touch.log | head -8 | sed 's/^/TOUCH-ORACLE-DETAIL: /'
fi
TOUCH=build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq
rc_gen=NOT_RUN; rc_check=NOT_RUN; rc_shrink=NOT_RUN
if [ "$DRIVER" = built ] && [ "$ORACLE_MATCH" != missing ]; then
  $PY tools/differential/touch.py generate --seed 2026-12-31 --cases 40 --modes "$MODES" --out build/findings-cases.jsonl > build/findings-generate.log 2>&1; rc_gen=$?
  say "generate: rc=$rc_gen $(tr -d '\n' < build/findings-generate.log | cut -c1-160)"
  PIN=$($PY - <<'PY' 2>&1 | tail -1
import json, sys
sys.path.insert(0, "tools/differential")
import touch_oracle as to
side = to.LegacyTouch()
side.start()
try:
    probe = to.probe(side, "pin.enter")
    ok = isinstance(probe, dict) and "unreachable" not in probe
    print(json.dumps({"verified": ok, "why": None if ok else probe.get("unreachable")}))
finally:
    side.stop()
PY
)
  say "pin pad: $PIN"
  if echo "$PIN" | grep -q '"verified": true'; then
    $PY tools/differential/touch.py generate --seed 2026-12-31 --cases 10 --modes pin.enter,pin.setup.choose --out build/findings-cases-pin.jsonl >> build/findings-generate.log 2>&1 && cat build/findings-cases-pin.jsonl >> build/findings-cases.jsonl
  fi
  say "cases: $(wc -l < build/findings-cases.jsonl) over $($PY -c 'import json,sys; print(" ".join(sorted({json.loads(l)["mode"] for l in open(sys.argv[1]) if l.strip()})))' build/findings-cases.jsonl)"
  if [ "$rc_gen" = 0 ]; then
    tc0=$(date +%s)
    $PY tools/differential/touch.py check --driver "$TOUCH" --cases-file build/findings-cases.jsonl --legacy-touch \
        --sim-log build/findings-sim.log --out build/findings-rows.jsonl > build/findings-check.log 2>&1; rc_check=$?
    say "check --legacy-touch rc=$rc_check in $(( $(date +%s) - tc0 )) s: $(tr -d '\n' < build/findings-check.log | cut -c1-400)"
    if [ "$rc_check" != 0 ]; then grep -vE "^\s*$" build/findings-check.log | tail -14 | cut -c1-300 | sed 's/^/TOUCH-ORACLE-DETAIL: check: /'; fi
    # 2. the classes and their first cases
    $PY - <<'PY' 2>&1 | cut -c1-900
import json, re
rows = [json.loads(l) for l in open("build/findings-rows.jsonl") if l.strip()]
classes, by_mode = {}, {}
for row in rows:
    by_mode.setdefault(row["mode"], {}).setdefault("known" if row.get("known") else row["verdict"], []).append(row["id"])
    if row.get("divergence"):
        classes.setdefault((row["mode"], row["divergence"]["path"]), []).append(row)
for mode in sorted(by_mode):
    print("TOUCH-ORACLE-DETAIL: mode: %s: %s" % (mode, json.dumps({v: len(i) for v, i in sorted(by_mode[mode].items())}, sort_keys=True)))
print("TOUCH-ORACLE-DETAIL: mode: parity: %s" % json.dumps(sorted(i for m in by_mode for i in by_mode[m].get("parity", []))))
gaps = {}
for row in rows:
    legacy = row.get("legacy") or {}
    if (row.get("verdict") == "oracle-gap") and row.get("world"):
        key = "; ".join(sorted({str(w.get("what"))[:70] for w in row["world"] if isinstance(w, dict) and (w.get("layout") or "released" in str(w.get("what")) or "modal" in str(w.get("what")) or "not asked" in str(w.get("what")) or "longer" in str(w.get("what")))}))[:200]
        gaps.setdefault(key, []).append(row["id"])
for key, ids in sorted(gaps.items(), key=lambda kv: -len(kv[1])):
    print("TOUCH-ORACLE-DETAIL: gap: %d x %s" % (len(ids), key))
order = sorted(classes.items(), key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1]))
plan = []
for (mode, path), mine in order:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", mode + "_" + path).strip("_")[:80]
    first = mine[0]
    d = first["divergence"]
    print("TOUCH-ORACLE-DETAIL: class: %d x %s %s (first %s, %d events, compared %s): port=%s legacy=%s" % (
        len(mine), mode, path, first["id"], len(first["case"]["events"]), first.get("compared_steps"), json.dumps(d.get("port"))[:140], json.dumps(d.get("legacy"))[:140]))
    json.dump({"id": first["id"], "mode": mode, "boot": first["case"].get("boot"), "events": first["case"]["events"]}, open("build/first-%s.json" % slug, "w"))
    plan.append({"slug": slug, "mode": mode, "path": path, "rows": len(mine), "ids": [r["id"] for r in mine], "first": first["id"], "events": len(first["case"]["events"])})
json.dump(plan, open("build/findings-classes.json", "w"))
PY
    # every class shrunk: the most rows first, FINDINGS_CLASSES of them at the most
    rc_shrink=0; n=0
    for slug in $($PY -c 'import json,sys; print("\n".join(c["slug"] for c in json.load(open("build/findings-classes.json"))[:int(sys.argv[1])]))' "$CLASSES"); do
      path=$($PY -c 'import json,sys; print(next(c["path"] for c in json.load(open("build/findings-classes.json")) if c["slug"] == sys.argv[1]))' "$slug")
      ts0=$(date +%s)
      $PY tools/differential/touch.py shrink --driver "$TOUCH" --case "$(cat "build/first-$slug.json")" --legacy-touch --sim-log "build/shrink-$slug-sim.log" \
          --keep-path "$path" --trials "$TRIALS" --out "findings/$slug.jsonl" > "build/shrink-$slug.log" 2>&1 || rc_shrink=1
      say "shrink $slug: $(tr -d '\n' < "build/shrink-$slug.log" | cut -c1-520) in $(( $(date +%s) - ts0 )) s"
      n=$((n + 1))
    done
    say "shrunk $n classes (rc=$rc_shrink, trials at most $TRIALS each)"
    [ -s build/findings-sim.log ] && grep -nE "Traceback|Error|error|\[touch\]|Exception|Segmentation" build/findings-sim.log | grep -v "HostError" | head -12 | cut -c1-240 | sed 's/^/TOUCH-ORACLE-DETAIL: sim: /'
  fi
else
  say "check NOT_RUN (no driver or no oracle)"
fi
say "elapsed $(( $(date +%s) - t0 )) s"
# 3. what leaves the VM: the shrink outputs (a file a class), the rows and the cases
gzip -9 -c build/findings-rows.jsonl > build/findings-rows.jsonl.gz 2>/dev/null
cp build/findings-cases.jsonl findings/ 2>/dev/null
tar -czf build/findings.tgz findings build/findings-rows.jsonl.gz 2>/dev/null
if [ -s build/findings.tgz ]; then
  echo "TOUCH-ORACLE-FINDINGS-BEGIN sha256=$(sha256sum build/findings.tgz | cut -c1-64) bytes=$(stat -c %s build/findings.tgz)"
  base64 -w 0 build/findings.tgz
  echo
  echo "TOUCH-ORACLE-FINDINGS-END"
else
  echo "TOUCH-ORACLE-FINDINGS-BEGIN none"
  echo "TOUCH-ORACLE-FINDINGS-END"
fi
echo "TOUCH-ORACLE-RECEIPT-BEGIN"
python3 - "$rc_gen" "$rc_check" "$rc_shrink" "$ORACLE_MATCH" "$PIN" "$t0" <<'PY'
import hashlib, json, os, re, subprocess, sys, time
rc_gen, rc_check, rc_shrink, oracle_match, pin, t0 = sys.argv[1:7]
def sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None
def load(p):
    try:
        return json.load(open(p))
    except Exception:
        return None
rows = []
try:
    rows = [json.loads(l) for l in open("build/findings-rows.jsonl") if l.strip()]
except Exception:
    rows = []
classes = load("build/findings-classes.json") or []
shrunk = {}
for name in sorted(os.listdir("findings")) if os.path.isdir("findings") else []:
    if not name.endswith(".jsonl"):
        continue
    try:
        out = json.loads(open("findings/" + name).read().strip().splitlines()[-1])
    except Exception as e:
        shrunk[name] = {"error": repr(e)}
        continue
    row = out.get("row") or {}
    shrunk[name] = {"shrunk": out.get("shrunk"), "why": out.get("why"), "tried": out.get("tried"), "events": out.get("events"),
                    "divergence": row.get("divergence"), "verdict": row.get("verdict"), "known": row.get("known"), "compared_steps": row.get("compared_steps")}
final = {}
for r in rows:
    v = "known" if r.get("known") else r.get("verdict")
    final[v] = final.get(v, 0) + 1
print(json.dumps({
    "format": "specte-diff-fuzz-receipt/v1", "job": os.getenv("TOUCH_JOB", "toracle (the console's name)"), "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761, "specte_rs_issue": 442,
    "guest": {"host": subprocess.getoutput("hostname"), "user": subprocess.getoutput("id -un"), "nproc": os.cpu_count()},
    "oracle": {"identity": load("/opt/legacy/ORACLE-IDENTITY.json"), "binary_vs_identity": oracle_match},
    "port": {"head": subprocess.getoutput("git rev-parse HEAD 2>/dev/null"),
             "driver_sha256": sha("build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq")},
    "tool": {name: sha("tools/differential/" + name) for name in ("touch_boot.py", "touch_oracle.py", "test_touch_oracle.py", "touch.py", "known_divergences.json")},
    "touch": {"generate_rc": rc_gen, "check_rc": rc_check, "shrink_rc": rc_shrink, "cases": len(rows), "by_verdict": final,
              "pin_pad": pin, "classes": [{k: c[k] for k in ("slug", "mode", "path", "rows", "first", "events")} for c in classes],
              "shrunk": shrunk,
              "divergences": [{"id": r["id"], "mode": r.get("mode"), **r["divergence"]} for r in rows if r.get("divergence")][:60]},
    "findings_tgz_sha256": sha("build/findings.tgz"),
    "elapsed_s": int(time.time()) - int(t0),
    "egress": "denied for the whole run (allow.run.list)",
}, indent=1, sort_keys=True, default=str))
PY
echo "TOUCH-ORACLE-RECEIPT-END"
