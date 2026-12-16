#!/bin/bash
# Run a journey of the lane on the board in the quiet turn A of the campaign's cycle: waits for
# T+48 after the last "armed" of the campaign that is younger than 150 s, then runs the command.
set -u
shift_count=0
for a in "$@"; do shift_count=$((shift_count+1)); done
at_least=${WAIT:-48}
while :; do
  armed=$(ssh -o ConnectTimeout=10 ai-legion-small 'journalctl --user -u f469-campaign.service --since "12 min ago" --no-pager 2>/dev/null | grep "campaign v2 armed" | tail -1' \
    | sed -E 's/^[A-Za-z]+ +[0-9]+ +([0-9:]{8}) .*armed [0-9]{8}-([0-9]{6}).*/\1 \2/' | awk '{print substr($2,1,2)":"substr($2,3,2)":"substr($2,5,2)}')
  now=$(date +%T)
  since=$(( $(date -d "$now" +%s) - $(date -d "$armed" +%s) ))
  echo "$(date +%T) armed $armed, T+${since}"
  if [ "$since" -ge "$at_least" ] && [ "$since" -le 150 ]; then break; fi
  if [ "$since" -gt 150 ]; then sleep $(( (384 - since + $at_least + 3) > 20 ? (384 - since + $at_least + 3) : 20 )); continue; fi
  sleep $(( at_least - since + 1 ))
done
"$@"
echo "run rc=$? $(date +%T)"
