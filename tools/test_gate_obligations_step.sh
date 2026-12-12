#!/usr/bin/env bash
# The step "obligations ledger is what the tree gives" of tools/gate.sh, read from that file and run
# on a copy of the tree: does the step pass where the ledger is what the tree gives, and fail for
# every way it can be stale? (#145)
#
#   tools/test_gate_obligations_step.sh
#
# The lines of the step and its two functions are taken from tools/gate.sh itself, so this
# checks the step as it stands and not a copy of it. Each case runs on a copy of the tree of
# HEAD (git archive) with the one change named; the checkout is not touched. The interpreter
# is the one the step names, .venv/bin/python, reached through a link to the checkout's.
set -uo pipefail
cd "$(dirname "$0")/.."

gate=tools/gate.sh
step_src=$(awk '/^  step "obligations ledger is what the tree gives"/{p=1} p && /^  step "/ && !/obligations ledger is what/{exit} p{print}' "$gate")
funcs=$(grep -E '^(step|fail)\(\)' "$gate")
[[ -n $step_src && -n $funcs ]] || { echo "test_gate_obligations_step: the step or its functions are not in $gate"; exit 2; }
[[ -x .venv/bin/python ]] || { echo "test_gate_obligations_step: .venv/bin/python is not there"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/work"
git archive HEAD | tar -x -C "$tmp/work"
ln -s "$PWD/.venv" "$tmp/work/.venv"
py=.venv/bin/python
ledgers="port/obligations.json docs/coordination/OBLIGATIONS.md"
for f in $ledgers; do
  mkdir -p "$tmp/pristine/$(dirname "$f")"
  cp "$tmp/work/$f" "$tmp/pristine/$f"
done

# run_step : the status of the gate after the step alone ran on the copy
run_step() {
  (
    cd "$tmp/work" || exit 2
    export LOG="$tmp/gate.log" rc=0
    : > "$LOG"
    eval "$funcs"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}
restore() { for f in $ledgers; do cp "$tmp/pristine/$f" "$tmp/work/$f"; done; }

cases=0; bad=0
check() {  # check NAME STATUS-WANTED (0 = the gate passes) [THE GATE'S LOG SAYS]...
  local name="$1" wanted="$2" was=$bad said
  cases=$((cases + 1))
  if run_step; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    bad=$((bad + 1)); echo "FAIL $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
  else
    for said in "${@:3}"; do
      if ! grep -qF -- "$said" "$tmp/gate.log"; then
        bad=$((bad + 1)); echo "FAIL $name: the log of the gate does not say: $said"
      fi
    done
    [[ $bad -eq $was ]] && echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

restore
check "the tree of HEAD, as it is" 0 "are what the tree gives"
restore
"$py" - "$tmp/work/port/obligations.json" <<'PY'
import json, sys
path = sys.argv[1]
m = json.load(open(path, encoding="utf-8"))
m["counts"]["not_waived"] += 1   # a number written by hand
open(path, "w", encoding="utf-8").write(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
PY
check "a count of the ledger written by hand" 1 "not what the tree gives: port/obligations.json" "GATE FAILED: obligations --check"
restore; rm "$tmp/work/docs/coordination/OBLIGATIONS.md"
check "the page is not there" 1 "not what the tree gives" "GATE FAILED: obligations --check"
restore
echo "edited by hand" >> "$tmp/work/docs/coordination/OBLIGATIONS.md"
check "the page is edited by hand" 1 "not what the tree gives: docs/coordination/OBLIGATIONS.md"
restore
"$py" - "$tmp/work/port/map.json" <<'PY'
import json, sys
path = sys.argv[1]
m = json.load(open(path, encoding="utf-8"))
for table in ("states", "menus", "commands"):
    done = [k for k, row in m[table].items() if row.get("rust") and row.get("ui") and row.get("tests")]
    if done:
        m[table][done[0]]["tests"] = []   # what a story that no longer proves the row gives
        break
open(path, "w", encoding="utf-8").write(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
PY
check "a row of the port map loses its test, and the ledger does not owe it" 1 "not what the tree gives"
restore
printf '{\n' > "$tmp/work/port/ledger.json"
check "the hand-written half is not JSON" 1 "refused" "is not JSON" "GATE FAILED: obligations --check"
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
