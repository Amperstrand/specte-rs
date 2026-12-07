"""What reaches the board when a line is sent during its boot window.

Logs every line the console prints with its arrival time, and sends one marked
spike line per second; an unknown spike command is answered with the text that
arrived, so the reply shows what the board made of each probe.
"""
import json
import sys
import threading
import time

import serial

URL = "rfc2217://192.168.13.221:49877?ign_set_control"
OUT = sys.argv[1]
SECONDS = float(sys.argv[2])
INTERVAL = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
T0 = time.monotonic()
lock = threading.Lock()
log = open(OUT, "w")


def say(what):
    with lock:
        log.write(f"{time.monotonic() - T0:7.2f} {what}\n")
        log.flush()


def reader(ser):
    buf = b""
    while time.monotonic() - T0 < SECONDS + 2:
        chunk = ser.read(256)
        if chunk:
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                t = line.decode("utf-8", "replace").strip()
                try:
                    ev = json.loads(t)
                    keys = ("event", "cmd", "ok", "seq", "screen", "error", "wiping")
                    t = json.dumps({k: ev[k] for k in keys if k in ev})
                except ValueError:
                    t = "RAW " + t[:120]
                say("recv " + t)


def main():
    ser = serial.serial_for_url(URL, baudrate=115200, timeout=0.2)
    threading.Thread(target=reader, args=(ser,), daemon=True).start()
    t_next = T0
    n = 0
    while time.monotonic() - T0 < SECONDS:
        t_next += INTERVAL
        time.sleep(max(0.0, t_next - time.monotonic()))
        probe = f"!p{n:03d}"
        ser.write(probe.encode() + b"\n")
        say(f"sent {probe}") if probe in ("!probe30", "!probe31", "!probe32", "!probe33") else None
        n += 1
        time.sleep(INTERVAL)
    time.sleep(2)
    ser.close()


main()
