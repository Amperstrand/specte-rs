#!/bin/bash
# Read-only, part 2: exporter definition, serial relay config, tool locations.
echo "--- PATH of this shell: $PATH}"
echo "--- passwordless sudo?"; timeout 5 sudo -n true 2>&1; echo "rc=$?"
echo "--- exporter units (definition)"
for u in labgrid-exporter-nfc-small.service labgrid-exporter-ccid-small.service; do
  echo "== $u"; timeout 5 systemctl cat "$u" 2>&1 | grep -v -E '^\s*#' | head -30
done
echo "--- exporter configs referenced"
for f in /etc/labgrid/exporter-nfc-small.yaml /etc/labgrid/exporter-ccid-small.yaml /etc/labgrid/exporter-android.yaml; do
  if [ -r "$f" ]; then echo "== $f"; timeout 5 cat "$f" 2>&1; else echo "== $f (not readable or absent)"; timeout 5 ls -la "$f" 2>&1; fi
done
echo "--- /etc/ser2net.yaml"
if [ -r /etc/ser2net.yaml ]; then timeout 5 cat /etc/ser2net.yaml 2>&1; else timeout 5 ls -la /etc/ser2net.yaml 2>&1; fi
echo "--- who listens (ser2net ports), no sudo"
timeout 5 ss -ltn 2>&1 | head -30
echo "--- tools (builtin lookup, no timeout wrapper)"
for t in st-flash st-info st-util stlink-openocd openocd dfu-util adb fastboot scrcpy python3.12 ser2net; do
  p=$(command -v "$t" 2>/dev/null); [ -z "$p" ] && p="(absent in PATH)"
  echo "$t: $p"
done
echo "--- tool binaries outside PATH"
timeout 5 ls -la /usr/local/sbin/ /usr/local/bin/ 2>&1 | grep -E "st-|openocd|dfu|adb|scrcpy|ser2net|python" | head -20
echo "--- adb server running on small?"
timeout 5 pgrep -a -x adb 2>&1 || echo "(no adb server process)"
echo "--- usb permissions of the two nodes"
timeout 5 udevadm info -q property -n /dev/ttyACM0 2>&1 | grep -E "^(ID_VENDOR_ID|ID_MODEL_ID|ID_SERIAL|ID_USB_DRIVER|ID_MODEL|TAGS|MODE|GROUP)=" | head
echo "--- done"
