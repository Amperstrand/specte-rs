#!/bin/bash
# usage (on ai-legion-small): run_gdb.sh <cmds-file-name-in-/tmp/hil-spike> <out-file-name> [timeout-sec]
# Owns exactly one st-util (PID file stutil.pid) and tears it down again.
set -u
cd /tmp/hil-spike || exit 9
CMDS=$1; OUT=$2; TMO=${3:-240}
if [ -f stutil.pid ] && sudo -n kill -0 "$(cat stutil.pid)" 2>/dev/null; then
  sudo -n kill "$(cat stutil.pid)"; sleep 1
fi
setsid nohup sudo -n st-util -n -p 4242 --serial 066FFF505567494867224125 > stutil.log 2>&1 &
echo $! > stutil.pid
for i in $(seq 1 40); do grep -q "Listening" stutil.log 2>/dev/null && break; sleep 0.5; done
timeout "$TMO" gdb-multiarch -batch -x "/tmp/hil-spike/$CMDS" > "/tmp/hil-spike/$OUT" 2>&1
echo "gdb rc=$?"
sudo -n kill "$(cat stutil.pid)" 2>/dev/null; sleep 0.5
echo "--- st-util still running: $(pgrep -x st-util | wc -l)"
echo "=== $OUT"
cat "/tmp/hil-spike/$OUT"
echo "=== stutil.log"
cat stutil.log
