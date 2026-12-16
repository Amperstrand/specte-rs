#!/bin/bash
# Flash an image of the lane in the quiet turn A of the campaign's cycle: waits for T+45
# after the last "armed" of the campaign (its injection is at T+25..40), writes under the
# bench lock and the lease, puts DBGMCU_CR back, and reads the boot report.
set -u
IMG=${1:?image on small, under /tmp/opencode}
at_least=${2:-45}
last_armed() {
  ssh -o ConnectTimeout=10 ai-legion-small 'journalctl --user -u f469-campaign.service --since "15 min ago" --no-pager 2>/dev/null | grep "campaign v2 armed" | tail -1' \
    | sed -E 's/^[A-Za-z]+ +[0-9]+ +([0-9:]{8}) .*armed [0-9]{8}-([0-9]{6}).*/\1 \2/' | awk '{print substr($2,1,2)":"substr($2,3,2)":"substr($2,5,2)}'
}
while :; do
  armed=$(last_armed); now=$(date +%T)
  since=$(( $(date -d "$now" +%s) - $(date -d "$armed" +%s) ))
  echo "$(date +%T) armed $armed, T+${since}"
  if [ "$since" -ge "$at_least" ] && [ "$since" -le 150 ]; then break; fi
  if [ "$since" -gt 150 ]; then echo "past the quiet turn: waiting for the next cycle"; sleep $(( (384 - since + 50) > 20 ? (384 - since + 50) : 20 )); continue; fi
  sleep $(( at_least - since + 1 ))
done
python3 /tmp/opencode/satochip-board-hold.py ssh -o ConnectTimeout=10 ai-legion-small /tmp/opencode/satochip-board/write.sh "$IMG"; echo "write rc=$?"
python3 /tmp/opencode/satochip-board-hold.py ssh -o ConnectTimeout=10 ai-legion-small "timeout 40 openocd -c 'adapter serial 066FFF505567494867224125' -f interface/stlink.cfg -f target/stm32f4x.cfg -c init -c 'mww 0xE0042004 0' -c 'mdw 0xE0042004' -c shutdown 2>&1 | grep -E '0xE0042004|rror' | tail -2"; echo "dbgmcu rc=$?"
date +%T
