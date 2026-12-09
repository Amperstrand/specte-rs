#!/bin/bash
# The guard of heavy, tried on a copy with a lock and a journal tag of its own: nothing here
# touches the queue of the host.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
T=$HERE/t
rm -rf "$T"; mkdir -p "$T"
sed -e "s#^LOCK=/tmp/heavy-build.lock#LOCK=$T/the-lock#" -e 's#logger -t heavy #logger -t heavy-guard-test #' "$HERE/heavy" > "$T/heavy"
chmod +x "$T/heavy"
H=$T/heavy
pass=0; fail=0
ok() { echo "ok   $1"; pass=$((pass + 1)); }
no() { echo "FAIL $1"; fail=$((fail + 1)); }
lines() { journalctl -t heavy-guard-test --since "-3min" --no-pager -o cat 2>/dev/null | grep -c -F "$1"; }
timed() {  # timed <seconds> <name> <command...>: the command must end within the seconds, rc 0
    local limit=$1 name=$2; shift 2
    local t0=$(date +%s.%N) rc=0
    timeout "$limit" "$@" > "$T/out" 2>&1 || rc=$?
    local took=$(awk -v a="$t0" -v b="$(date +%s.%N)" 'BEGIN {printf "%.2f", b - a}')
    if [ $rc -eq 124 ]; then no "$name: still waiting after ${limit}s (rc 124)"; elif [ $rc -ne 0 ]; then no "$name: rc $rc: $(head -c 300 "$T/out")"; else echo "     $name: ${taken:-$took}s"; fi
    [ $rc -eq 0 ] || return 1
    LAST_TOOK=$took
}

# 1. plain: queue, start, done are written
before=$(lines "start:")
timed 10 "plain: heavy echo" "$H" echo hello && grep -qx hello "$T/out" && ok "plain: heavy echo" || no "plain: heavy echo"
[ "$(lines 'start:')" -ge $((before + 1)) ] && ok "plain: start is in the journal" || no "plain: start is in the journal"

# 2. nested, directly: heavy heavy echo
timed 10 "nested: heavy heavy echo" "$H" "$H" echo inner && grep -qx inner "$T/out" && ok "nested: heavy heavy echo runs at once" || no "nested: heavy heavy echo"
[ "$(lines 'nested in')" -ge 1 ] && ok "nested: the journal says nested" || no "nested: the journal says nested"

# 3. nested through python's subprocess, which closes the descriptors and hands the environment on
timed 20 "nested through python" "$H" python3 -c "import subprocess, sys; sys.exit(subprocess.run(['$H', 'echo', 'via-python']).returncode)" \
    && grep -qx via-python "$T/out" && ok "nested through python (close_fds): runs at once" || no "nested through python"

# 4. environment cleared, the descriptor handed on: known by the descriptor
timed 10 "nested with the environment cleared" "$H" env -i PATH="$PATH" "$H" echo via-descriptor \
    && grep -qx via-descriptor "$T/out" && ok "nested with env -i: runs at once" || no "nested with env -i"

# 5. both dropped (ssh, sudo, a daemon): no way to know: it queues, as before, behind its ancestor.
#    Said, and measured: it must NOT return within the limit.
before=$(lines "nested in")
t0=$(date +%s.%N); rc=0
timeout 4 "$H" env -i PATH="$PATH" bash -c "exec 9>&-; $H echo late" > "$T/out" 2>/dev/null || rc=$?
took=$(awk -v a="$t0" -v b="$(date +%s.%N)" 'BEGIN {printf "%.2f", b - a}')
if [ $rc -ne 124 ] || grep -qx late "$T/out"; then
    no "a nested call that drops both returned (rc $rc, ${took}s) without the lock's protection"
else
    echo "     a nested call that drops both: waited the ${took}s of the limit"
    [ "$(lines 'nested in')" -eq "$before" ] && ok "a nested call that drops both waits, as before (the limit of the guard)" || no "unknown nesting was taken for nested"
fi

# 6. the queue holds: the second job begins when the first is done
"$H" sleep 3 > /dev/null 2>&1 &
first=$!
sleep 0.5
t0=$(date +%s.%N)
timed 12 "second of two" "$H" sh -c 'date +%s.%N' || true
t1=$(cat "$T/out" 2>/dev/null)
wait $first
awk -v a="$t0" -v b="$t1" 'BEGIN {d = b - a; printf "     the second waited %.2fs\n", d; exit !(d >= 2.5)}' && ok "the queue still holds (second waited for the first)" || no "the queue still holds"

# 7. a stale HEAVY_JOB (a number that is no ancestor of the caller): not nested, queue taken
before=$(lines "queue:")
HEAVY_JOB=99999999 timed 10 "stale HEAVY_JOB" "$H" echo stale && grep -qx stale "$T/out" && [ "$(lines 'queue:')" -ge $((before + 1)) ] \
    && ok "a stale HEAVY_JOB queues like any call" || no "a stale HEAVY_JOB queues like any call"

# 8. HEAVY_JOB of the caller's own ancestor, set by hand: taken as nested (the contract of the variable)
before=$(lines "queue:")
HEAVY_JOB=$$ timed 10 "HEAVY_JOB of an ancestor" "$H" echo by-contract && [ "$(lines 'queue:')" -eq "$before" ] \
    && ok "HEAVY_JOB naming a live ancestor is believed (it is heavy's own word)" || no "HEAVY_JOB naming a live ancestor"

# 9. the exit code and the cargo environment are kept
"$H" sh -c 'exit 7'; [ $? -eq 7 ] && ok "the exit code is the command's" || no "the exit code is the command's"
mkdir -p "$T/bin"
printf '#!/bin/bash\necho "RUSTC_WRAPPER=${RUSTC_WRAPPER:-none} SCCACHE_DIR=${SCCACHE_DIR:-none} HEAVY_JOB=${HEAVY_JOB:-none}"\n' > "$T/bin/cargo"
chmod +x "$T/bin/cargo"
out=$(PATH="$T/bin:$PATH" "$H" cargo build --release)
case "$out" in "RUSTC_WRAPPER=sccache SCCACHE_DIR=/var/cache/sccache HEAVY_JOB="[0-9]*) ok "cargo: sccache, and HEAVY_JOB for the children ($out)";; *) no "cargo: sccache, and HEAVY_JOB for the children ($out)";; esac
out=$(PATH="$T/bin:$PATH" "$H" "$H" cargo build --release 2>/dev/null)
case "$out" in "RUSTC_WRAPPER=sccache SCCACHE_DIR=/var/cache/sccache HEAVY_JOB="[0-9]*) ok "cargo, nested: the same environment";; *) no "cargo, nested: the same environment ($out)";; esac
out=$("$H" sh -c 'echo "${RUSTC_WRAPPER:-none} ${SCCACHE_DIR:-none}"'); [ "$out" = "none none" ] && ok "no cargo: no sccache environment" || no "no cargo: no sccache environment ($out)"

echo "passed $pass, failed $fail"
journalctl -t heavy-guard-test --since "-5min" --no-pager -o cat 2>/dev/null | sed -E "s#$T/heavy#HEAVY#g" | cut -c1-170 | tail -n 40
[ $fail -eq 0 ]
