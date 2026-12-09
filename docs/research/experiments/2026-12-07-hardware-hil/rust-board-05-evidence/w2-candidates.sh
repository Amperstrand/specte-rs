#!/bin/bash
# The profile candidates on the board, one write each, and the image of main written back at the end.
# Every run is the worker's whole of it: the seat, the whole flash read to the backups, the write
# (OpenOCD: verified, reset), what the write left in DEMCR, the board seen to come up on its own
# reset, the journeys with every check of the host. rc = 0 when every run passes.
O=/tmp/opencode/mission; W=/root/src/worktrees/specte-rs-mission-hw; P=$O/w2-profile
rc=0
run() { tag=$1; img=$2
  echo "== candidate $tag $(date -u +%H:%M:%SZ)"
  PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $img --out $O/w2-cand-$tag --as "specte-rs#mission-20261209~est=12m~profile-$tag" --writer openocd > $O/w2-cand-$tag.log 2>&1; r=$?
  echo "== candidate $tag rc=$r $(date -u +%H:%M:%SZ)"
  grep -E "^- (booted|the board runs|the flash|the debugger|OpenOCD|and it|!!)|PASS|FAIL" $O/w2-cand-$tag.log | cut -c1-200
  [ $r -eq 0 ] || rc=1
}
rm -rf $O/w2-cand-z $O/w2-cand-o2 $O/w2-cand-sc $O/w2-cand-main
run z $P/specte-board-wallet-main-z.bin
run o2 $P/specte-board-wallet-main-o2.bin
run sc $P/specte-board-wallet-main-sc.bin
run main $O/specte-board-wallet-main.bin
echo "W2_CANDIDATES_DONE rc=$rc $(date -u +%H:%M:%SZ)"; exit $rc
