#!/bin/bash
L=/tmp/opencode/f469-console.log
start=$(date +%s)
pos=$(stat -c %s $L)
while true; do
  sz=$(stat -c %s $L)
  if [ "$sz" -gt "$pos" ] && tail -c +$((pos+1)) $L 2>/dev/null | grep -q "console up"; then break; fi
  if [ $(( $(date +%s) - start )) -gt 480 ]; then echo "$(date +%T) timeout waiting for banner"; exit 1; fi
  sleep 1
done
echo "$(date +%T) banner seen"
python3 /tmp/hil-spike/board.py story /tmp/hil-spike/story-clean2.json 0
echo "$(date +%T) end"
