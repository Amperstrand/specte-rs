#!/bin/bash
SN=066FFF505567494867224125
echo "$(date +%T) start"
lab=()
sudo -n st-flash --connect-under-reset --serial $SN write /tmp/hil-spike/specter-fix3.bin 0x08000000 2>&1 | tail -2
echo "$(date +%T) flashed"
timeout 40 openocd -c "adapter serial $SN" -f interface/stlink.cfg -f target/stm32f4x.cfg -c init -c "reset run" -c shutdown 2>&1 | tail -3
echo "$(date +%T) reset run issued, rc=${PIPESTATUS[0]}"
sleep 8
python3 /tmp/hil-spike/board.py story /tmp/hil-spike/story-clean.json 0
echo "$(date +%T) done"
