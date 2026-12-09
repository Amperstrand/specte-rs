#!/bin/bash
# The two story suites of the harness on the board, on the image it runs (the worker brought it
# up before this); every story from a wipe and a reboot. rc = 0 when both suites say so.
C=$1; O=/tmp/opencode/mission/w2-board; mkdir -p $O
IMG=/tmp/opencode/mission/specte-board-wallet-main.bin   # not given to the tool: --image is for a bundle; the CRC below is checked against the tool's own board.log
W=/root/src/worktrees/specte-rs-mission-hw
reset() { python3 - "$C" <<'PY'
import sys
sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import console
port = console.SerialPort(sys.argv[1], 115200)
port.send("!reset")
print("reset sent; booted:", console.wait_for_boot(port, 90))
port.close()
PY
}
rc=0; cd $W || exit 97
for s in recorded edges; do
  echo "== stories $s $(date -u +%H:%M:%SZ)"
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/run_stories.py --target serial --spec 8eab8c3d --wipe --suite $s --console "$C" --out $O/stories-$s > $O/stories-$s.log 2>&1; r=$?
  grep -v "^<=\|^=>" $O/stories-$s.log | tail -3 | cut -c1-230; [ $r -eq 0 ] || rc=1
done
python3 - "$IMG" <<'PY2'
import json, sys
from pathlib import Path
sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import firmware
want = firmware.image_identity(Path(sys.argv[1]))["crc32"]
said = None
for line in open("/tmp/opencode/mission/w2-board/stories-recorded/serial/artifacts/board.log"):
    if '"event":"identity"' in line:
        said = json.loads(line)["image"]["crc32"]
print("image per the tool's own identity read of the board:", said, "| the file:", want, "| same:", said == want)
PY2
echo "== the board reset $(date -u +%H:%M:%SZ)"; reset
echo "W2_STORIES_DONE rc=$rc $(date -u +%H:%M:%SZ)"
exit $rc
