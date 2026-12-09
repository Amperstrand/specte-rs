#!/usr/bin/env python3.12
"""Capture everything the F469 console sends for N seconds into a raw file.

usage: console_capture.py <seconds> <out-prefix>
Writes <prefix>.raw.bin (exact bytes) and <prefix>.txt (timestamped chunks).
"""
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import console

secs = float(sys.argv[1])
prefix = Path(sys.argv[2])
port = console.console_port()
if not port:
    print("no ser2net for the ST-LINK VCP found on small", flush=True)
    sys.exit(2)
ser = console.open_console(port)
raw = open(str(prefix) + ".raw.bin", "wb")
txt = open(str(prefix) + ".txt", "w", encoding="utf-8")


def say(msg):
    line = f"{datetime.now(timezone.utc).strftime('%H:%M:%S.%f')[:-3]} {msg}"
    txt.write(line + "\n")
    txt.flush()


say(f"opened rfc2217://{console.SMALL}:{port}")
t0 = time.monotonic()
total = 0
try:
    while time.monotonic() - t0 < secs:
        chunk = ser.read(8192)
        if chunk:
            raw.write(chunk)
            raw.flush()
            total += len(chunk)
            say(f"rx {len(chunk)}: {chunk.decode('utf-8', 'replace')!r}")
finally:
    ser.close()
    say(f"done: {total} bytes in {time.monotonic() - t0:.1f}s")
    print(f"capture done: {total} bytes", flush=True)
