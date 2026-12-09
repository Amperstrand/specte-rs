#!/bin/bash
# The third experiment on the CRC unit (an image at opt-level = 2 that sweeps the phase and the gap for four
# ways of the reset), then the image built at opt-level = 2 with the fix in the tree (the reset read back),
# with the journeys, then the image of main written back, with the journeys.
O=/tmp/opencode/mission; W=/root/src/worktrees/specte-rs-mission-hw
until grep -q "^W2_PROBE2_DONE" $O/w2-probe2-run.log 2>/dev/null; do sleep 10; done
until ! labgrid-client who 2>/dev/null | grep -q f469; do sleep 10; done

backup() { grep -o "specte-before-20261209-[0-9]*\.bin ([0-9a-f]*)" "$1" | head -1; }
demcr() { grep -E "^- the debugger read DEMCR" "$1" | awk '{print $6}' | tr '\n' '/' | sed 's:/$::'; }
journeys() { grep -E "^- (identity|recover|generate|words24|passphrase): " "$1" | cut -c1-70 | tr '\n' ';'; }

T=$(date -u +"%H:%M")
P2=$(grep -m1 "crc-probe:" $O/w2-crc-probe2.log | sed 's/^<= //')
cat >> /root/bench/SEATS.md <<EOF
- SEAT: \`f469-specter-film\` released 01:58:12 UTC by \`…~est=5m~crc-probe-2\` (held 2 min), taken again 01:58:12 UTC
  as \`…~est=12m~main-back-2\` and released $T UTC by that name (held about 9 min).
- RESULT: the experiment's image was written (the whole flash read first to \`$(backup $O/w2-crc-probe2.log)\`),
  verified, booted on the debugger's and on its own reset, DEMCR \`$(demcr $O/w2-crc-probe2.log)\` before and
  after, and said the same twice: \`$P2\`. The image of \`main\` was then written back (the whole flash read
  first to \`$(backup $O/w2-cand-main3.log)\`), DEMCR \`$(demcr $O/w2-cand-main3.log)\` before and after, booted
  on its own reset; the journeys ran on it again: $(journeys $O/w2-cand-main3.log)
- BOARD AFTER: the image of \`main\` (\`0x67608587\`), booted on its own reset, as the last journey left it.
- Log: \`/tmp/opencode/mission/w2-probe2-run.log\`, \`w2-crc-probe2.log\`, \`w2-cand-main3.log\` on ai-legion.

## 2026-12-09 $T UTC — specte-rs mission window, second grant (\`board/main-on-the-board\`): SEAT TAKEN, a third experiment on the CRC unit, a build with the fix, then the image of \`main\` back
- SEAT: \`f469-specter-film\` taken $T UTC by three holds in a row, \`specte-rs#mission-20261209~est=5m~crc-probe-3\`,
  \`-fix-o2\` (12 minutes at the most), \`-main-back-3\` (12 minutes at the most).
- BOARD BEFORE: the image of \`main\` (\`0x67608587\`), as the entry above left it, booted on its own reset.
- DOING: three writes of the flash, each after a whole read of the flash to \`/opt/bench/backups/\`, by OpenOCD:
  (1) an image built for an experiment from \`66d823a\` with \`opt-level = 2\` (1,981,140 bytes) that prints at
  boot what the CRC unit says of the manual's example at every phase and gap around its reset, four ways of
  the reset; no journey on it. (2) the wallet firmware of \`66d823a\` with the fix this lane made in
  \`firmware/src/image.rs\` (the reset of the unit read back before the first word), built with
  \`opt-level = 2\` (1,962,516 bytes), with the journeys on it. (3) the image of \`main\` (\`0x67608587\`) written
  back, with the journeys on it. DEMCR is read after each write. The board is left on the image of \`main\`.
- Log: \`/tmp/opencode/mission/w2-probe3-run.log\` on ai-legion.
EOF
rc=0
run() { # tag, image, extra arguments
  local tag=$1 image=$2; shift 2
  rm -rf $O/w2-$tag
  echo "== $tag $(date -u +%H:%M:%SZ)"
  PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $image --out $O/w2-$tag --as "specte-rs#mission-20261209~est=12m~$tag" --writer openocd "$@" > $O/w2-$tag.log 2>&1; local r=$?
  echo "== $tag rc=$r $(date -u +%H:%M:%SZ)"
  grep -E "^- (booted|the flash|the debugger|OpenOCD|and it|!!|identity|recover|generate|words24|passphrase)" $O/w2-$tag.log | cut -c1-200
  grep -m1 "crc-probe" $O/w2-$tag.log | cut -c1-700
  [ $r -eq 0 ] || rc=1
}
run crc-probe-3 $O/w2-profile/specte-board-probe3-o2.bin --no-journey --no-core --then "true"
run fix-o2 $O/w2-profile/specte-board-fix-o2.bin
run main-back-3 $O/specte-board-wallet-main.bin
echo "W2_PROBE3_DONE rc=$rc $(date -u +%H:%M:%SZ)"; exit $rc
