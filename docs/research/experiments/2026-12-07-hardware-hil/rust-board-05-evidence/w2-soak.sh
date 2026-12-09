#!/bin/bash
# The journeys of the brief on the image of main, over and over: each run takes the seat,
# resets the board over the console (no write), runs the journeys and goes. Stops when the
# board is not brought up (the worker's own error); waits while another lane holds the seat,
# for an hour at most.
# Usage: w2-soak.sh <first> <last>
O=/tmp/opencode/mission
IMG=$O/specte-board-wallet-main.bin
FIRST=${1:-1}; LAST=${2:-4}; N=$LAST
S=$O/w2-soak; mkdir -p $S
cd /root/src/worktrees/specte-rs-mission-hw || exit 1
free() { ! labgrid-client who 2>/dev/null | grep -q "f469-specter-film"; }
for i in $(seq -w $FIRST $LAST); do
  waited=0
  until free; do sleep 20; waited=$((waited+20)); [ $waited -gt 3600 ] && { echo "SOAK_STOP at run $i: the seat is held by another lane for an hour"; exit 1; }; done
  echo "run $i: begin $(date -u +%FT%TZ)"
  timeout 1500 python3 rust/board/tools/hw_worker.py --image $IMG --out $O/w2-soak-run-$i --as "specte-rs#mission-20261209~est=15m~soak-$i-of-$N" --no-flash --no-journey --then "python3 rust/board/tools/journey.py --port {console} --image $IMG --out $S/run-$i" > $S/run-$i.log 2>&1
  rc=$?
  echo "run $i: exit $rc at $(date -u +%FT%TZ)"
  if [ -f $O/w2-soak-run-$i/board.json ] && grep -q '"error"' $O/w2-soak-run-$i/board.json; then
    grep '"error"' $O/w2-soak-run-$i/board.json | cut -c1-200
    if grep -q "already acquired" $S/run-$i.log; then echo "run $i: the seat was taken in between; again"; continue; fi
    echo "SOAK_STOP at run $i: the board was not brought up"; exit 1
  fi
done
echo SOAK_DONE
