#!/usr/bin/env bash
# robot_findings.sh — the Robot-candidate generator on the lane's REAL shrunk findings, inside
# the guest (SPECTER-DIFF-FUZZ, ops #761, leg 3). Inputs, both put in jobs/ by the coordinator:
#   jobs/findings.tgz          what findings_oracle.sh brought back (findings/<class>.jsonl, the
#                              `touch.py shrink --legacy-touch --keep-path` outputs, one a class)
#   jobs/findings-extra/*.jsonl  shrink outputs of the port alone (invariant findings), if any
# For every shrink output and both profiles (`specter-diy`, `seedsigner`) the generator is asked
# for candidates (`robot_regress.py from-finding --all`: a refusal by name is a result), the
# candidates are validated with the unmodified `tools/validate_spec.py` through `validate`, and
# `tests/robot/` is proven untouched by a digest taken before and after. Nothing here edits a
# protected file; nothing is merged; a candidate is a file under build/, never under tests/.
# One receipt between ROBOT-FINDINGS-RECEIPT-BEGIN/END. Egress: the tool's default list.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target"
mkdir -p build/robot-findings
say() { echo "ROBOT-FINDINGS: $*"; }
t0=$(date +%s)
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) head=$(cat jobs/HEAD 2>/dev/null || echo unnamed)"
python3 -m venv --system-site-packages .venv
PY=.venv/bin/python
# the digest of what must not change
digest_of() { find tests/robot tools/gen_robot.py tools/validate_spec.py tools/compile_spec.py gate.sh supervisor.py -type f 2>/dev/null | sort | xargs sha256sum 2>/dev/null | sha256sum | cut -c1-64; }
BEFORE=$(digest_of)
# ---- the inputs
rm -rf build/robot-findings/in; mkdir -p build/robot-findings/in
if [ -s jobs/findings.tgz ]; then tar -xzf jobs/findings.tgz -C build/robot-findings/in && say "findings.tgz unpacked: $(ls build/robot-findings/in/findings 2>/dev/null | wc -l) class files"; else say "no jobs/findings.tgz"; fi
mkdir -p jobs/findings-extra
# ---- the tool's own tests first
$PY tools/differential/test_robot_regress.py -v > build/robot-findings/tests.log 2>&1; rc_tests=$?
say "test_robot_regress.py rc=$rc_tests $(grep -E '^Ran [0-9]+ tests' build/robot-findings/tests.log); $(tail -1 build/robot-findings/tests.log)"
# ---- every shrink output, both profiles
n=0
for rows in build/robot-findings/in/findings/*.jsonl jobs/findings-extra/*.jsonl; do
  [ -s "$rows" ] || continue
  slug=$(basename "$rows" .jsonl); where=$(basename "$(dirname "$rows")")
  shrunk=$(grep -c '"shrunk": true' "$rows" || true)
  say "class $where/$slug: $(wc -l < "$rows") lines, $shrunk shrunk"
  for profile in specter-diy seedsigner; do
    out=build/robot-findings/candidates/$where-$slug-$profile
    rm -rf "$out"
    $PY tools/differential/robot_regress.py from-finding --rows "$rows" --profile "$profile" --all --out-dir "$out" > "build/robot-findings/$where-$slug-$profile.log" 2>&1; rc=$?
    written=$(find "$out" -type f 2>/dev/null | wc -l)
    stories=$(find "$out" -name '*.robot' 2>/dev/null | wc -l)
    say "from-finding $where/$slug $profile rc=$rc files=$written stories=$stories: $(tr '\n' ' ' < "build/robot-findings/$where-$slug-$profile.log" | cut -c1-700)"
    if [ "$stories" -gt 0 ]; then
      $PY tools/differential/robot_regress.py validate --dir "$out" > "build/robot-findings/$where-$slug-$profile.validate.log" 2>&1; rc_v=$?
      say "validate $where/$slug $profile rc=$rc_v: $(tail -2 "build/robot-findings/$where-$slug-$profile.validate.log" | tr '\n' ' ' | cut -c1-300)"
      [ -f "$out/INDEX.md" ] && sed 's/^/ROBOT-FINDINGS-INDEX: /' "$out/INDEX.md" | cut -c1-220 | head -40
    fi
    n=$((n + 1))
  done
done
AFTER=$(digest_of)
[ "$BEFORE" = "$AFTER" ] && say "protected files untouched (digest $BEFORE)" || say "PROTECTED FILES CHANGED: $BEFORE -> $AFTER"
say "elapsed $(( $(date +%s) - t0 )) s; $n runs"
echo "ROBOT-FINDINGS-RECEIPT-BEGIN"
python3 - "$rc_tests" "$n" "$BEFORE" "$AFTER" "$t0" <<'PY'
import json, os, re, subprocess, sys, time
rc_tests, n, before, after, t0 = sys.argv[1:6]
runs = []
for name in sorted(os.listdir("build/robot-findings")):
    if name.endswith(".log") and ".validate." not in name and name != "tests.log":
        text = open("build/robot-findings/" + name, errors="replace").read()
        refused = {}
        for m in re.finditer(r"not expressible: ([^;\n]+?)(?:;|\n|$)", text):
            key = m.group(1).strip()[:80]
            refused[key] = refused.get(key, 0) + 1
        out = "build/robot-findings/candidates/" + name[:-4]
        runs.append({"run": name[:-4], "refused": refused, "files": sum(len(f) for _, _, f in os.walk(out)) if os.path.isdir(out) else 0,
                     "stories": sum(1 for r, _, fs in os.walk(out) for f in fs if f.endswith(".robot")) if os.path.isdir(out) else 0,
                     "said": text.strip().splitlines()[-1][:300] if text.strip() else ""})
receipt = {"format": "specte-diff-fuzz-receipt/v1", "job": "robot-findings", "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761,
           "guest": {"host": subprocess.getoutput("hostname"), "nproc": os.cpu_count()},
           "head": open("jobs/HEAD").read().strip() if os.path.exists("jobs/HEAD") else None,
           "tests": {"test_robot_regress": rc_tests, "result": [l for l in open("build/robot-findings/tests.log", errors="replace").read().splitlines() if l.startswith("Ran ") or l.startswith("OK") or l.startswith("FAILED")]},
           "inputs": sorted(os.listdir("build/robot-findings/in/findings") if os.path.isdir("build/robot-findings/in/findings") else []) + ["extra/" + f for f in sorted(os.listdir("jobs/findings-extra")) if f.endswith(".jsonl")],
           "runs": runs, "candidates_total": sum(r["stories"] for r in runs),
           "protected_untouched": before == after, "protected_digest": before,
           "elapsed_s": int(time.time()) - int(t0),
           "egress": "denied for the whole run (allow.run.list); the proxy's decisions are in the console"}
print(json.dumps(receipt, indent=1, sort_keys=True))
PY
echo "ROBOT-FINDINGS-RECEIPT-END"
