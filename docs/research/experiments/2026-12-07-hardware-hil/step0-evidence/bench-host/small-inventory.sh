#!/bin/bash
# Read-only inventory of ai-legion-small for the specte-rs hardware spike (step 0).
# No lsusb (it hangs on this host: sysfs manufacturer_show blocks on a device lock).
# Every read that could touch a USB descriptor is bounded by `timeout`.
echo "--- host"
hostname; date -u +%Y-%m-%dT%H:%M:%SZ; uptime
echo "--- usb devices via sysfs (idVendor/idProduct are cached; product read is bounded)"
for d in /sys/bus/usb/devices/[0-9]*-*; do
  [ -e "$d/idVendor" ] || continue
  v=$(timeout 2 cat "$d/idVendor" 2>/dev/null)
  p=$(timeout 2 cat "$d/idProduct" 2>/dev/null)
  prod=""; rc=0
  if [ -e "$d/product" ]; then
    prod=$(timeout 2 cat "$d/product" 2>/dev/null); rc=$?
  fi
  ser=""
  [ -e "$d/serial" ] && ser=$(timeout 2 cat "$d/serial" 2>/dev/null)
  if [ "$rc" = "124" ]; then mark="LOCK-HELD(product read timed out)"; else mark="ok"; fi
  echo "$(basename "$d") ${v}:${p} | product=[${prod}] serial=[${ser}] | ${mark}"
done
echo "--- serial nodes"
timeout 5 ls -la /dev/ttyACM* /dev/ttyUSB* 2>&1
timeout 5 ls -la /dev/serial/by-id/ 2>&1
echo "--- labgrid units"
timeout 5 systemctl list-units "labgrid*" --all --no-pager 2>&1 | head -14
echo "--- labgrid exporter config on small"
for f in /etc/labgrid/exporter-nfc-small.yaml /etc/labgrid/exporter-nfc.yaml; do
  if [ -r "$f" ]; then echo "== $f"; timeout 5 cat "$f" 2>&1; fi
done
timeout 5 ls -la /etc/labgrid/ 2>&1
echo "--- processes that may hold the console or the board"
timeout 5 pgrep -a -f "ser2net|microcom|picocom|minicom|screen|f469|specter|openocd|st-flash|st-info|st-util" 2>/dev/null | grep -v -E "pgrep|bash -s" | cut -c1-160
echo "--- fuser on serial nodes"
timeout 5 sudo -n fuser -v /dev/ttyACM* /dev/ttyUSB* 2>&1 | head -20
echo "--- /opt/bench"
timeout 5 ls -la /opt/bench/ 2>&1 | head -40
timeout 5 ls -la /opt/bench/backups/ 2>&1 | head -30
echo "--- tools"
for t in st-flash st-info st-util openocd dfu-util adb scrcpy python3.12 ser2net; do printf "%s: " "$t"; timeout 5 command -v "$t" || echo "(absent)"; done
echo "--- done"
