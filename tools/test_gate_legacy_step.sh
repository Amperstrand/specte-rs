#!/usr/bin/env bash
# The step "Robot: target=legacy_sim" of tools/gate.sh, read from that file and run on Robots
# that are not there: does the step pass where the whole suite ran and passed, and fail for
# every run that must fail? (#186; the manner of tools/test_gate_cargo_step.sh)
#
#   tools/test_gate_legacy_step.sh
#
# The fake Robot writes an output with the tests it was asked for, as Robot would, and does
# what FAKE_ROBOT says: `fail:<test>`, `die:<test>` (nothing written), `drop:<test>` (left out
# of the output), `runall` (everything the sources hold, whatever it was asked). The lines of
# the step and of its three functions are taken from tools/gate.sh itself, so this checks the
# step as it stands and not a copy of it. Each case runs on a copy of the tree of HEAD
# (git archive) with a fake tools/netns-exec; the checkout is not touched. The interpreter is
# the one the step names, .venv/bin/python, reached through a link to the checkout's.
set -uo pipefail
cd "$(dirname "$0")/.."

gate=tools/gate.sh
step_src=$(awk '/^  step "Robot: target=legacy_sim/{p=1} p && /^fi/{exit} p{print}' "$gate")
funcs=$(grep -E '^(step|fail)\(\)' "$gate")
run_robot_src=$(awk '/^run_robot\(\) \{/{p=1} p{print} p && /^\}/{exit}' "$gate")
# the same step with the variable of its target dropped: every Robot then answers from the spec model
step_without=$(printf '%s' "$step_src" | sed 's/ --variable SPECTER_TARGET:legacy_sim//')
[[ -n $step_src && -n $funcs && -n $run_robot_src && "$step_without" != "$step_src" ]] || { echo "test_gate_legacy_step: the step or its functions are not in $gate"; exit 2; }
[[ -x .venv/bin/python ]] || { echo "test_gate_legacy_step: .venv/bin/python is not there"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work"
git archive HEAD | tar -x -C "$tmp/work"
ln -s "$PWD/.venv" "$tmp/work/.venv"

cat > "$tmp/bin/fake-robot" <<'EOF'
#!/usr/bin/env python3
"""The fake of Robot: an output with the tests it was asked for, and what FAKE_ROBOT says."""
import os
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

output, names, sources, mode = None, [], [], os.environ.get("FAKE_ROBOT", "")
args = sys.argv[1:]
outdir, target = None, "spec"   # the suites hold `spec` as the default of SPECTER_TARGET
while args:
    arg = args.pop(0)
    if arg == "--output":
        output = args.pop(0)
    elif arg == "--outputdir":
        outdir = args.pop(0)
    elif arg == "--variable":
        target = args.pop(0).partition(":")[2] or target
    elif arg in ("--pythonpath", "--log", "--report"):
        args.pop(0)
    elif arg == "--test":
        names.append(args.pop(0))
    elif arg.startswith("--"):
        sys.exit(f"fake-robot: it knows no option {arg}")
    else:
        sources.append(arg)
if outdir and not os.path.isabs(output):   # as Robot: an output named by a relative path goes under --outputdir
    output = os.path.join(outdir, output)


def every_test():
    found = []
    for source in sources:
        for path in sorted(Path(source).glob("*.robot")):
            body = path.read_text().split("*** Test Cases ***", 1)[-1]
            found += [line.strip() for line in body.splitlines()
                      if line.strip() and not line.startswith((" ", "\t", "#"))]
    return found


for part in mode.split(","):
    if ":" in part:
        what, test = part.split(":", 1)
        if what == "die" and test in names:
            sys.exit(137)          # killed before it wrote anything
        if what == "drop" and test in names:
            names.remove(test)     # not in the output
if "runall" in mode:
    names = every_test()
verdicts = {name: "FAIL" if f"fail:{name}" in mode else "PASS" for name in names}
began = time.strftime("%Y-%m-%dT%H:%M:%S.%f")
tests = "".join(f'<test id="t{at}" name="{escape(name)}"><kw name="Start Device"><msg level="INFO">'
                f'Starting device target={escape(target)} network=regtest</msg></kw>'
                f'<status status="{verdict}" start="{began}" elapsed="1.0"></status></test>'
                for at, (name, verdict) in enumerate(verdicts.items()))
failed = list(verdicts.values()).count("FAIL")
Path(output).write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n<robot generator="Robot 7.5.1 (Python 3.12.3 on linux)" rpa="false" '
    f'schemaversion="5"><suite id="s1" name="Generated"><status status="{"FAIL" if failed else "PASS"}" '
    f'start="{began}" elapsed="1.0"></status>{tests}</suite></robot>\n')
print(f"{len(verdicts)} tests, {len(verdicts) - failed} passed, {failed} failed")
sys.exit(1 if failed else 0)
EOF
chmod +x "$tmp/bin/fake-robot"

cat > "$tmp/work/tools/netns-exec" <<EOF
#!/usr/bin/env bash
# the fake of tools/netns-exec: no namespace, and the Robot of the command is the fake
shift
cmd=("\$@"); cmd[0]="$tmp/bin/fake-robot"
exec "\${cmd[@]}"
EOF
chmod +x "$tmp/work/tools/netns-exec"

# run_step MODE [VAR=value...] : the status of the gate after the step alone ran with the fake
# Robot in MODE
run_step() {
  local mode="$1"
  shift
  (
    cd "$tmp/work" || exit 2
    # a case that names no knob must find none (the gate that runs this file may carry
    # GATE_ROBOTS=1 or GATE_LOOPBACKS=2 of its own): they go before the case's own
    unset GATE_ROBOTS GATE_LOOPBACKS
    export LOG="$tmp/gate.log" rc=0 expect_tests="$whole" legacy_oracle_ok=1 FAKE_ROBOT="$mode" "$@"
    : > "$LOG"
    eval "$funcs"
    eval "$run_robot_src"
    eval "${STEP_SRC:-$step_src}"
    exit "$rc"
  )
}

cases=0; bad=0
# what the suites of the copy hold, counted from their files (a test case is a line of the test
# cases that starts at the first column), and what the first Robot is dealt in the order of the suites
whole=0
for file in "$tmp"/work/tests/robot/generated/*.robot; do
  whole=$((whole + $(sed -n '/^\*\*\* Test Cases \*\*\*/,$p' "$file" | grep -cE '^[^[:space:]#*]')))
done
first=$((whole / 4 + (whole % 4 > 0 ? 1 : 0)))
check() {  # check NAME MODE STATUS-WANTED(0 = the gate passes) THE-GATE'S-LOG-SAYS [VAR=value...]
  local name="$1" mode="$2" wanted="$3" said="$4"
  shift 4
  cases=$((cases + 1))
  rm -rf "$tmp/work/build"
  if run_step "$mode" "$@" > "$tmp/step.out" 2>&1; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    bad=$((bad + 1))
    echo "FAIL $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
    tail -3 "$tmp/step.out" | sed 's/^/       /'
  elif ! grep -qF -- "$said" "$tmp/gate.log"; then
    bad=$((bad + 1))
    echo "FAIL $name: the log of the gate does not say: $said"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

check "the whole suite passed on four Robots" "pass" 0 "$whole tests, $whole passed, 0 failed"
if [[ -f "$tmp/work/build/robot-legacy/output.xml" ]] && [[ $(grep -o '<test ' "$tmp/work/build/robot-legacy/output.xml" | wc -l) == "$whole" ]] \
    && grep -qF "shard 0 of 4: $first tests, $first passed, 0 failed; exit 0" "$tmp/gate.log"; then
  echo "ok   one output stands for the run: $whole tests in build/robot-legacy/output.xml, and the log says what each Robot came to"
else
  bad=$((bad + 1)); echo "FAIL one output stands for the run"
fi
cases=$((cases + 1))
check "one story failed" "fail:crawl.003" 1 "$((whole - 1)) passed, 1 failed"
check "a Robot was killed before it wrote its output" "die:crawl.003" 1 "wrote nothing there"
check "a Robot left a story of its deal out" "drop:crawl.003" 1 "lost: crawl.003"
check "a Robot ran what it was not dealt" "runall" 1 "run twice"
check "GATE_ROBOTS=1: the leg on one Robot" "pass" 0 "$whole tests, $whole passed, 0 failed" GATE_ROBOTS=1
grep -qF "shard 0 of 1:" "$tmp/gate.log" || { bad=$((bad + 1)); echo "FAIL GATE_ROBOTS=1: the leg ran on more than one Robot"; }
check "the leg lost its variable: every Robot answers from the spec model, and all passes" "pass" 1 "asks for devices of legacy_sim, and the Robots started: spec" STEP_SRC="$step_without"
check "dry run expected more tests than the union ran" "pass" 1 "expected $((whole + 5)) tests from dry run" expect_tests=$((whole + 5))
check "dry run expected fewer tests than the union ran" "pass" 1 "expected $((whole - 5)) tests from dry run" expect_tests=$((whole - 5))
check "dry run gave no count: the leg fails without writing output.xml" "pass" 1 "no expected test count from dry run" expect_tests=
cases=$((cases + 1))
if [[ ! -e "$tmp/work/build/robot-legacy/output.xml" ]]; then
  echo "ok   dry run gave no count: build/robot-legacy/output.xml was not written"
else
  bad=$((bad + 1)); echo "FAIL dry run gave no count: build/robot-legacy/output.xml was written"
fi
check "the oracle was not identified: the leg fails without writing output.xml" "pass" 1 "the oracle was not identified" legacy_oracle_ok=
cases=$((cases + 1))
if [[ ! -e "$tmp/work/build/robot-legacy/output.xml" ]]; then
  echo "ok   the oracle was not identified: build/robot-legacy/output.xml was not written"
else
  bad=$((bad + 1)); echo "FAIL the oracle was not identified: build/robot-legacy/output.xml was written"
fi

echo "$((cases - bad)) of $cases pass"
exit $((bad > 0))
