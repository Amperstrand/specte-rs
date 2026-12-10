#!/bin/sh
# usage: batch.sh <target> <suite> <N> [<target> <suite> <N> ...]  -- strictly sequential
O=/tmp/opencode/specte-research/out/cd
echo $$ > $O/batch.pid
while [ $# -ge 3 ]; do
  echo "$(date +%T) start $1 $2 $3" >> $O/progress.log
  $O/run.py "$1" "$2" "$3" >> $O/progress.log 2>&1
  shift 3
done
echo "$(date +%T) batch done pid=$$" >> $O/progress.log
rm -f $O/batch.pid
