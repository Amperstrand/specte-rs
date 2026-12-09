#!/bin/bash
# After the candidates: an experiment on the CRC unit (an image built at opt-level = 2 that prints what
# the unit computed for the manual's example, four ways), then the image of main written back.
O=/tmp/opencode/mission; W=/root/src/worktrees/specte-rs-mission-hw
until grep -q "^W2_CANDIDATES_DONE" $O/w2-candidates.log 2>/dev/null; do sleep 10; done
rc=0
if grep -q "^== candidate main rc=0" $O/w2-candidates.log; then
  until ! labgrid-client who 2>/dev/null | grep -q f469; do sleep 10; done
  T=$(date -u +"%H:%M")
  cat >> /root/bench/SEATS.md <<EOF

## 2026-12-09 $T UTC — specte-rs mission window, second grant (\`board/main-on-the-board\`): SEAT TAKEN, an experiment on the CRC unit, then the image of \`main\` back
- SEAT: \`f469-specter-film\` taken $T UTC by \`specte-rs#mission-20261209~est=5m~crc-probe\`, then by
  \`specte-rs#mission-20261209~est=12m~main-back\`.
- BOARD BEFORE: the image of \`main\` (\`0x67608587\`), as the candidates above left it, booted on its own reset.
- DOING: one write of an image built for an experiment from \`66d823a\` with \`opt-level = 2\` (1,966,484 bytes):
  at \`opt-level = 2\` the boot's check of the CRC unit against the software model fails (\`image_unit: FAIL\`,
  the candidate \`o2\` above), and this image prints at boot what the unit computed, four ways. No journey on it.
  Then the image of \`main\` is written back, and the journeys run on it. Each write after a whole read of the
  flash to \`/opt/bench/backups/\`, by OpenOCD. The board is left on the image of \`main\`.
- Log: \`/tmp/opencode/mission/w2-probe.log\` on ai-legion.
EOF
  echo "== probe $(date -u +%H:%M:%SZ)"
  PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $O/w2-profile/specte-board-probe-o2.bin --out $O/w2-crc-probe --as "specte-rs#mission-20261209~est=5m~crc-probe" --writer openocd --no-journey --no-core > $O/w2-crc-probe.log 2>&1; r=$?
  echo "== probe rc=$r $(date -u +%H:%M:%SZ)"
  grep -E "^- (booted|the board runs|the flash|the debugger|OpenOCD|and it|!!)" $O/w2-crc-probe.log | cut -c1-200
  grep -E "crc-probe|<= image:" $O/w2-crc-probe/console.log | cut -c1-900
  [ $r -eq 0 ] || rc=1
else
  echo "== the image of main did not come back well: the experiment is not run; the board is left alone"
  exit 1
fi
rm -rf $O/w2-cand-main2
echo "== main back $(date -u +%H:%M:%SZ)"
PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $O/specte-board-wallet-main.bin --out $O/w2-cand-main2 --as "specte-rs#mission-20261209~est=12m~main-back" --writer openocd > $O/w2-cand-main2.log 2>&1; r=$?
echo "== main back rc=$r $(date -u +%H:%M:%SZ)"
grep -E "^- (booted|the board runs|the flash|the debugger|OpenOCD|and it|!!)|PASS|FAIL" $O/w2-cand-main2.log | cut -c1-200
[ $r -eq 0 ] || rc=1
echo "W2_PROBE_DONE rc=$rc $(date -u +%H:%M:%SZ)"; exit $rc
