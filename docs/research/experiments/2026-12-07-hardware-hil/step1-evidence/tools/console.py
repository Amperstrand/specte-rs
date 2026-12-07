#!/usr/bin/env python3.12
"""Console access to the F469 over labgrid's ser2net (rfc2217), spike helper.

The console endpoint is the ser2net process that the exporter spawned for the
acquired place (never the host's standing ser2net on ports 2000-3001).
Opened like labgrid's own SerialDriver: rfc2217 with ign_set_control.
"""
import re
import shlex
import subprocess

import serial

STLINK_BY_ID = "usb-STMicroelectronics_STM32_STLink_066FFF505567494867224125-if02"
SMALL = "192.168.13.221"


def ssh_small(cmd, timeout=30):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "ai-legion-small", cmd],
                       capture_output=True, text=True, timeout=timeout)
    return (r.stdout or "").strip(), (r.stderr or "").strip()


def console_port():
    """TCP port of the ser2net serving the ST-LINK VCP, or None.

    The exporter passes the whole configuration inline on the command line
    (`-Y connection: ... accepter: telnet(rfc2217,mode=server),tcp,<port>`),
    so the process argv is the configuration.
    """
    out, _ = ssh_small("pgrep -a -x ser2net")
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        pid, argv = parts
        if STLINK_BY_ID not in argv and "ttyACM0" not in argv:
            continue
        pm = re.search(r"accepter:\s*telnet\(rfc2217,mode=server\),tcp,(\d+)", argv)
        if pm:
            return int(pm.group(1))
    return None


def open_console(port, timeout=0.5):
    url = f"rfc2217://{SMALL}:{port}?ign_set_control"
    return serial.serial_for_url(url, baudrate=115200, timeout=timeout)
