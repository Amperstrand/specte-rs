#!/usr/bin/env bash
# The tests of the steps of the gate take a directory of a moment, or stop (#233).
#
#   tools/test_gate_tmp_dir.sh
#
# 1. Each of the twelve scripts that test a step of the gate takes its directory from
#    tools/gate_test_tmp.sh and makes none itself.
# 2. With a TMPDIR that is not there, each stops with the words of that file, before it
#    writes anything.
#
# For 2 the twelve are run in a mount namespace where /bin and /usr/bin are read-only. A
# script that lost the check would then write its fake tool into the directory of the
# host: there the write is refused, and this test fails on the words it looks for. Before
# a script is run, the test asks that a write there is refused; if it is not, nothing is
# run. On 2026-12-10 an unchecked `tmp=$(mktemp -d)` put a fake cargo over /usr/bin/cargo.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

helper=tools/gate_test_tmp.sh
tests=(tools/test_gate_board_steps.sh tools/test_gate_cargo_step.sh tools/test_gate_check_steps.sh
  tools/test_gate_end_to_end.sh tools/test_gate_legacy_map_step.sh tools/test_gate_legacy_step.sh
  tools/test_gate_loopback_step.sh tools/test_gate_obligations_step.sh tools/test_gate_oracle_step.sh
  tools/test_gate_robot_step.sh tools/test_gate_sim_build_step.sh tools/test_gate_validate_spec_step.sh)
source_line='. tools/gate_test_tmp.sh || exit 1'
words="no directory for the test"
cases=0
fails=0

ok() { cases=$((cases + 1)); echo "ok $cases: $1"; }
no() { cases=$((cases + 1)); fails=$((fails + 1)); echo "FAIL $cases: $1"; }

# 1. the twelve take the directory from the file, and make none themselves
[[ -f $helper ]] || { echo "test_gate_tmp_dir: $helper is not there"; exit 2; }
for t in "${tests[@]}"; do
  [[ -f $t ]] || { no "$t is not there"; continue; }
  if grep -n 'mktemp' "$t" | grep -v -E '^[0-9]+:[[:space:]]*#' | grep -q .; then
    no "$t makes a directory itself: $(grep -n 'mktemp' "$t" | head -1)"
  else
    ok "$t makes no directory itself"
  fi
  if grep -q -F -x -- "$source_line" "$t"; then
    ok "$t takes its directory from $helper, or stops"
  else
    no "$t does not say '$source_line'"
  fi
done
# a script that tests a step and is not among the twelve makes no directory of its own
for t in tools/test_gate_*.sh; do
  [[ $t == tools/test_gate_tmp_dir.sh || " ${tests[*]} " == *" $t "* ]] && continue
  if grep -q -E '^[[:space:]]*tmp=' "$t"; then
    no "$t makes a tmp directory and is not among the twelve this test holds"
  else
    ok "$t makes no tmp directory; it is not among the twelve"
  fi
done

# 2. with a TMPDIR that is not there, each stops with the words of the file
if ! unshare -m --propagation private true 2>/dev/null; then
  echo "SKIP: this host gives no mount namespace (unshare -m). The twelve are not run with a TMPDIR that"
  echo "      is not there: without the read-only /bin and /usr/bin, that run is the harm of #233 itself."
else
  missing="$PWD/build/a-directory-that-is-not-there-$$"
  marker=$(mktemp) || exit 2
  for t in "${tests[@]}"; do
    [[ -f $t ]] || continue
    [[ -e $missing ]] && { no "$missing is there; the case cannot be made"; continue; }
    # the twelve are run through a file: /bin and /usr/bin read-only in a mount namespace,
    # nothing run unless a write there is refused, then the script
    body=$(mktemp) || body=
    if [ -z "$body" ] || [ ! -f "$body" ]; then
      no "test_gate_tmp_dir: no file for the body of the case (mktemp gave nothing)"; break
    fi
    cat > "$body" <<'BODY'
done_=" "
for d in /bin /usr/bin; do
  [ -d "$d" ] || continue
  real=$(readlink -f "$d")
  [[ $done_ == *" $real "* ]] && continue
  mount --bind "$real" "$real" && mount -o remount,ro,bind "$real" || exit 3
  done_="$done_$real "
done
for d in /bin /usr/bin; do
  [ -d "$d" ] || continue
  probe="$d/.gate-test-tmp-dir-$$"
  if touch "$probe" 2>/dev/null; then
    rm -f "$probe"
    echo "test_gate_tmp_dir: $d took a write; nothing is run" >&2
    exit 3
  fi
done
exec "$1"
BODY
    out=$(TMPDIR="$missing" timeout 60 unshare -m --propagation private bash "$body" "$t" 2>&1 < /dev/null)
    rc=$?
    rm -f "$body"
    name=$(basename "$t")
    if [[ $rc == 1 && "$out" == *"$name: $words"* ]]; then
      ok "$name, with a TMPDIR that is not there: stops with the words of $helper"
    else
      no "$name, with a TMPDIR that is not there: exit $rc, and not the words. Said: ${out:0:300}"
    fi
  done
  changed=$(find /bin/ /usr/bin/ -maxdepth 1 -newer "$marker" 2>/dev/null | sort -u | head -5)
  rm -f "$marker"
  if [[ -n $changed ]]; then
    no "a file of /bin or /usr/bin is newer than the start of this test (another process, or a write that went through): $changed"
  else
    ok "no file of /bin or /usr/bin changed while the twelve ran"
  fi
fi

echo "$((cases - fails)) of $cases cases"
[[ $fails == 0 ]] || echo "$fails FAILED"
exit $((fails > 0))
