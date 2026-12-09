#!/usr/bin/env python3
"""Direct console path to the F469: labgrid's ser2net (rfc2217), spike helper.

usage:
  direct.py screen                 print the next screen snapshot as JSON
  direct.py boot <secs>            print everything the console sends for <secs>
  direct.py send <line> <secs>     write one line, then print what comes back
"""
import json
import sys
import time

import console


def open_console():
    port = console.console_port()
    if not port:
        sys.exit("no ser2net for the ST-LINK VCP on small")
    return console.open_console(port)


def parse(line):
    try:
        return json.loads(line)
    except ValueError:
        return {"raw": line.decode("utf-8", "replace")}


RAW = None
_PARTIAL = {}


def collect(ser, secs, until=None):
    buf = _PARTIAL.get(ser, b"")
    events = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < secs:
        chunk = ser.read(4096)
        if not chunk:
            continue
        if RAW is not None:
            RAW.write(chunk)
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.strip()
            if line:
                ev = parse(line)
                ev["_t"] = round(time.monotonic() - t0, 2)
                events.append(ev)
                if until and until(ev):
                    _PARTIAL[ser] = buf
                    return events
        _PARTIAL[ser] = buf
    return events


def show(events, keep=None):
    for ev in events:
        t = ev.pop("_t")
        if keep:
            ev = {k: v for k, v in ev.items() if k in keep}
        print(f"{t:6.2f} {json.dumps(ev, ensure_ascii=False)[:2000]}")


if __name__ == "__main__":
    mode = sys.argv[1]
    ser = open_console()
    try:
        if mode == "screen":
            ser.write(b'{"cmd":"screen"}\n')
            evs = collect(ser, 6, until=lambda e: e.get("event") == "screen")
            show(evs[-1:])
        elif mode == "boot":
            show(collect(ser, float(sys.argv[2])))
        elif mode == "send":
            line = sys.argv[2]
            secs = float(sys.argv[3]) if len(sys.argv) > 3 else 5
            ser.reset_input_buffer()
            ser.write(line.encode() + b"\n")
            show(collect(ser, secs))
        else:
            sys.exit(__doc__)
    finally:
        ser.close()
