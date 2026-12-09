#!/bin/bash
# The fix of the CRC unit as it is kept (a barrier after the reset), built from the tree of the lane at
# opt-level = 2 and at "s", with the journeys on each; then the image of main written back.
O=/tmp/opencode/mission; W=/root/src/worktrees/specte-rs-mission-hw
until grep -q "^W2_PROBE3_DONE" $O/w2-probe3-run.log 2>/dev/null; do sleep 10; done
until ! labgrid-client who 2>/dev/null | grep -q f469; do sleep 10; done

backup() { grep -o "specte-before-20261209-[0-9]*\.bin ([0-9a-f]*)" "$1" | head -1; }
demcr() { grep -E "^- the debugger read DEMCR" "$1" | awk '{print $6}' | tr '\n' '/' | sed 's:/$::'; }
journeys() { grep -E "^- (identity|recover|generate|words24|passphrase): " "$1" | cut -c1-70 | tr '\n' ';'; }
unit() { grep -m1 "<= image:" "$1" | sed 's/^<= //'; }

T=$(date -u +"%H:%M")
P3=$(grep -m1 "crc-probe3:" $O/w2-crc-probe-3.log | sed 's/^<= //')
cat >> /root/bench/SEATS.md <<EOF
- SEAT: \`f469-specter-film\` released 02:10:42 UTC by \`…~est=12m~crc-probe-3\` (held 2 min; the entry above
  named it with an estimate of 5 minutes: a slip of the pen, the worker's name says 12), taken again at once
  by \`…~est=12m~fix-o2\` and by \`…~est=12m~main-back-3\`, which gave the place back $T UTC.
- RESULT: three writes, each verified, each after a whole read of the flash (\`$(backup $O/w2-crc-probe-3.log)\`,
  \`$(backup $O/w2-fix-o2.log)\`, \`$(backup $O/w2-main-back-3.log)\`), DEMCR \`0x01000000\` before and after each,
  the board up on its own reset after each.
  (1) The experiment said the same twice: \`$P3\`
  (2) The build with the first form of the fix (the reset read back in \`DR\`) at \`opt-level = 2\`: $(unit $O/w2-fix-o2.log)
  and the journeys: $(journeys $O/w2-fix-o2.log)
  (3) The image of \`main\` back: $(unit $O/w2-main-back-3.log) and the journeys: $(journeys $O/w2-main-back-3.log)
  What the third experiment showed is in the log of this window; in short: a word written to \`DR\` in the first
  cycle or two after the reset write is lost by the unit at most phases of the clock, a read of \`DR\` between
  the two does not help, and a barrier after the reset does. The first form of the fix is replaced below.
- BOARD AFTER: the image of \`main\` (\`0x67608587\`), booted on its own reset, as the last journey left it.
- Log: \`/tmp/opencode/mission/w2-probe3-run.log\`, \`w2-crc-probe-3.log\`, \`w2-fix-o2.log\`, \`w2-main-back-3.log\`.

## 2026-12-09 $T UTC — specte-rs mission window, second grant (\`board/main-on-the-board\`): SEAT TAKEN, the fix of the CRC unit as it is kept, at \`opt-level = 2\` and at \`"s"\`, then the image of \`main\` back
- SEAT: \`f469-specter-film\` taken $T UTC by three holds in a row, \`specte-rs#mission-20261209~est=12m~fix-o2-dsb\`,
  \`…~est=12m~fix-s-dsb\`, \`…~est=12m~main-back-4\` (12 minutes at the most each).
- BOARD BEFORE: the image of \`main\` (\`0x67608587\`), as the entry above left it, booted on its own reset.
- DOING: three writes of the flash, each after a whole read of the flash to \`/opt/bench/backups/\`, by OpenOCD,
  DEMCR read after each: (1) the wallet firmware of \`66d823a\` with the fix kept in \`firmware/src/image.rs\` (a
  barrier after the reset of the CRC unit), built with \`opt-level = 2\` (1,962,516 bytes); (2) the same at
  \`opt-level = "s"\` (1,585,932 bytes); on each the journeys of the brief. (3) The image of \`main\` (\`0x67608587\`)
  written back, with the journeys. The board is left on the image of \`main\`.
- Log: \`/tmp/opencode/mission/w2-fix-run.log\` on ai-legion.
EOF
rc=0
run() { # tag, image
  local tag=$1 image=$2
  rm -rf $O/w2-$tag
  echo "== $tag $(date -u +%H:%M:%SZ)"
  PYTHONDONTWRITEBYTECODE=1 python3 $W/rust/board/tools/hw_worker.py --image $image --out $O/w2-$tag --as "specte-rs#mission-20261209~est=12m~$tag" --writer openocd > $O/w2-$tag.log 2>&1; local r=$?
  echo "== $tag rc=$r $(date -u +%H:%M:%SZ)"
  grep -E "^- (booted|the flash|the debugger|OpenOCD|and it|!!|identity|recover|generate|words24|passphrase)" $O/w2-$tag.log | cut -c1-200
  grep -m1 "<= image:" $O/w2-$tag.log | cut -c1-120
  [ $r -eq 0 ] || rc=1
}
run fix-o2-dsb $O/w2-profile/specte-board-dsb-o2.bin
run fix-s-dsb $O/w2-profile/specte-board-dsb-s.bin
run main-back-4 $O/specte-board-wallet-main.bin
echo "W2_FIX_DONE rc=$rc $(date -u +%H:%M:%SZ)"; exit $rc
