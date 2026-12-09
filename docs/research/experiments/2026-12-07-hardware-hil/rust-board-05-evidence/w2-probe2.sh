#!/bin/bash
# The second experiment on the CRC unit: an image built at opt-level = 2 that repeats, in assembly, the
# register moves of the failing image around its writes to DR, with a gap of k no-ops after the reset write
# (k = 0..32); then the image of main written back, with the journeys on it.
O=/tmp/opencode/mission; W=/root/src/worktrees/specte-rs-mission-hw
until grep -q "^W2_PROBE_DONE" $O/w2-probe-run.log 2>/dev/null; do sleep 10; done
until ! labgrid-client who 2>/dev/null | grep -q f469; do sleep 10; done
T=$(date -u +"%H:%M")
B2=$(grep -o "specte-before-20261209-[0-9]*\.bin ([0-9a-f]*)" $O/w2-cand-main2.log | head -1)
D2=$(grep -E "^- the debugger read DEMCR" $O/w2-cand-main2.log | awk '{print $6}' | tr '\n' '/' | sed 's:/$::')
R2=$(grep -E "^- (recover|generate|words24): " $O/w2-cand-main2.log | cut -c1-60 | tr '\n' ';')
grep -E "^W2_PROBE_DONE|^== main back" $O/w2-probe-run.log
cat >> /root/bench/SEATS.md <<EOF
- SEAT: \`f469-specter-film\` released 01:47:55 UTC by \`…~est=5m~crc-probe\` (held 2 min), taken again 01:47:55 UTC
  as \`…~est=12m~main-back\` and released $T UTC by that name (held about 9 min).
- RESULT: the experiment's image was written (the whole flash read first to
  \`/opt/bench/backups/specte-before-20261209-014613.bin\`), verified, booted on the debugger's and on its own
  reset, DEMCR \`0x01000000\` before and after. In that build the boot's check of the unit against its model
  passed (the fault did not follow the code added to it), and the line of the experiment was left out by the
  console's short-line function (160 bytes at the most): nothing was learned of the unit. The image of \`main\`
  was then written back (the whole flash read first to \`$B2\`), DEMCR \`$D2\` before and after, booted on
  its own reset; the journeys ran on it again: $R2
- BOARD AFTER: the image of \`main\` (\`0x67608587\`), booted on its own reset, as the last journey left it.
- Log: \`/tmp/opencode/mission/w2-probe-run.log\`, \`w2-crc-probe.log\`, \`w2-cand-main2.log\` on ai-legion.

## 2026-12-09 $T UTC — specte-rs mission window, second grant (\`board/main-on-the-board\`): SEAT TAKEN, a second experiment on the CRC unit, then the image of \`main\` back
- SEAT: \`f469-specter-film\` taken $T UTC by \`specte-rs#mission-20261209~est=5m~crc-probe-2\`, then by
  \`specte-rs#mission-20261209~est=12m~main-back-2\`.
- BOARD BEFORE: the image of \`main\` (\`0x67608587\`), as the entry above left it, booted on its own reset.
- DOING: one write of an image built for an experiment from \`66d823a\` with \`opt-level = 2\` (1,973,012 bytes): it
  prints at boot what the CRC unit says of the manual's example when the first word follows the reset by 0 to
  32 instructions, and when the clock reset comes first. No journey on it. Then the image of \`main\` is written
  back, and the journeys run on it. Each write after a whole read of the flash to \`/opt/bench/backups/\`, by
  OpenOCD. The board is left on the image of \`main\`.
- Log: \`/tmp/opencode/mission/w2-probe2-run.log\` on ai-legion.
EOF
rc=0
echo "== probe2 $(date -u +%H:%M:%SZ)"
rm -rf $O/w2-crc-probe2
PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $O/w2-profile/specte-board-probe2-o2.bin --out $O/w2-crc-probe2 --as "specte-rs#mission-20261209~est=5m~crc-probe-2" --writer openocd --no-journey --no-core --then "true" > $O/w2-crc-probe2.log 2>&1; r=$?
echo "== probe2 rc=$r $(date -u +%H:%M:%SZ)"
grep -E "^- (booted|the board runs|the flash|the debugger|OpenOCD|and it|!!)" $O/w2-crc-probe2.log | cut -c1-200
grep -E "crc-probe|<= image:" $O/w2-crc-probe2/console.log | cut -c1-1200
[ $r -eq 0 ] || rc=1
rm -rf $O/w2-cand-main3
echo "== main back $(date -u +%H:%M:%SZ)"
PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $O/specte-board-wallet-main.bin --out $O/w2-cand-main3 --as "specte-rs#mission-20261209~est=12m~main-back-2" --writer openocd > $O/w2-cand-main3.log 2>&1; r=$?
echo "== main back rc=$r $(date -u +%H:%M:%SZ)"
grep -E "^- (booted|the board runs|the flash|the debugger|OpenOCD|and it|!!)|PASS|FAIL" $O/w2-cand-main3.log | cut -c1-200
[ $r -eq 0 ] || rc=1
echo "W2_PROBE2_DONE rc=$rc $(date -u +%H:%M:%SZ)"; exit $rc
