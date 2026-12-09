#!/bin/bash
# The image of main on the board, after the worker's journeys: the host command table and the
# two story suites; a reset before each tool, as each needs a board as it comes up.
# rc = 0 when every tool says so.
C=$1; O=/tmp/opencode/mission/w2-board; mkdir -p $O
IMG=/tmp/opencode/mission/specte-board-wallet-main.bin
W=/root/src/worktrees/specte-rs-mission-hw
cd $W/rust/board || exit 97
reset() { python3 - "$C" <<'PY'
import sys
sys.path.insert(0, "tools")
import console
port = console.SerialPort(sys.argv[1], 115200)
port.send("!reset")
print("reset sent; booted:", console.wait_for_boot(port, 90))
port.close()
PY
}
rc=0
echo "== commands $(date -u +%H:%M:%SZ)"; reset
python3 tools/commands.py --port "$C" --image $IMG --out $O/commands > $O/commands.log 2>&1; r=$?
grep -v "^<=\|^=>" $O/commands.log | tail -3 | cut -c1-220; [ $r -eq 0 ] || rc=1
cd $W || exit 97
for s in recorded edges; do
  echo "== stories $s $(date -u +%H:%M:%SZ)"
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/run_stories.py --target serial --spec 8eab8c3d --wipe --suite $s --image $IMG --console "$C" --out $O/stories-$s > $O/stories-$s.log 2>&1; r=$?
  tail -4 $O/stories-$s.log | cut -c1-220; [ $r -eq 0 ] || rc=1
done
echo "== the board reset $(date -u +%H:%M:%SZ)"; reset
echo "W2_BOARD_DONE rc=$rc $(date -u +%H:%M:%SZ)"
exit $rc
