#!/bin/bash
# The journeys of the brief on the image of main, once every 40 minutes while the window
# lasts (item 6 of the window: the behavior over hours): no write. Each run takes the seat,
# resets the board over the console, runs the journeys and gives the place back. No run
# begins after 08:00Z. Stops when the board is not brought up; waits while another lane
# holds the seat, for an hour at most.
# Usage: w2-soak2.sh <runs>
O=/tmp/opencode/mission
IMG=$O/specte-board-wallet-main.bin
N=${1:-7}
S=$O/w2-soak2; mkdir -p $S
LATE=$(date -u -d "2026-12-09 08:00:00" +%s)
cd /root/src/worktrees/specte-rs-mission-hw || exit 1
free() { ! labgrid-client who 2>/dev/null | grep -q "f469-specter-film"; }
i=0
while [ $i -lt $N ]; do
  waited=0
  until free; do sleep 20; waited=$((waited+20)); [ $waited -gt 3600 ] && { echo "SOAK_STOP at run $((i+1)): the seat is held by another lane for an hour"; exit 1; }; done
  now=$(date -u +%s)
  [ $now -ge $LATE ] && { echo "SOAK_STOP before run $((i+1)): past 08:00Z"; break; }
  i=$((i+1)); t0=$now
  echo "run $i: begin $(date -u +%FT%TZ)"
  timeout 1500 python3 rust/board/tools/hw_worker.py --image $IMG --out $O/w2-soak2-run-$i --as "specte-rs#mission-20261209~est=15m~soak2-$i-of-$N" --no-flash --no-journey --then "python3 rust/board/tools/journey.py --port {console} --image $IMG --out $S/run-$i" > $S/run-$i.log 2>&1
  rc=$?
  echo "run $i: exit $rc at $(date -u +%FT%TZ)"
  if [ -f $O/w2-soak2-run-$i/board.json ] && grep -q '"error"' $O/w2-soak2-run-$i/board.json; then
    if grep -q "already acquired" $S/run-$i.log; then echo "run $i: the seat was taken in between; again"; i=$((i-1)); continue; fi
    grep '"error"' $O/w2-soak2-run-$i/board.json | cut -c1-200
    echo "SOAK_STOP at run $i: the board was not brought up"; exit 1
  fi
  next=$((t0+2400)); now=$(date -u +%s); [ $next -gt $now ] && sleep $((next-now))
done
echo "SOAK_DONE at $(date -u +%FT%TZ)"
