#!/usr/bin/env python3
"""How many times the wallet was asked for the phrase, by `!status`, along one way of the loopback (#356).

    SPECTE_LOOPBACK=<the loopback example, built for the host> python3 probe.py <label>

The device comes up as a fresh one, with the real wallet. `!status` is read before the PIN (on
the opening screen, then after a `screen` command and four requests of the host, as the journey
`power-cycle` asks them), at the first menu once the test mnemonic of the spec is recovered,
after one tap, on the address of a wallet, on the settings, on the warning of the export, on
the PIN pad of the way to the export, and on the export itself. What is printed is, at each of
these places, the screen and the count of calls of every method of the wallet the console names
(`crypto.<method>.calls`). The words of the key are neither read nor printed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LOOPBACK = Path(os.environ["SPECTE_LOOPBACK"])
SPEC = json.loads((ROOT / "rust" / "model" / "spec.json").read_text())
WORDS = SPEC["test_mnemonic"]["phrase"]
PIN = "1234"
DONE = "\uf00c Done"
BACK = "\uf053 Back"


def along_the_way(label: str) -> dict:
    device = subprocess.Popen(
        [str(LOOPBACK), "regtest"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert device.stdin and device.stdout

    def read_until(predicate):
        events = []
        while True:
            line = device.stdout.readline()
            if not line:
                raise RuntimeError(f"the loopback ended; it said {events}")
            line = line.strip()
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            events.append(event)
            if predicate(event):
                return events

    def send(line: str, event: str = "ack"):
        device.stdin.write(line + "\n")
        device.stdin.flush()
        events = read_until(lambda ev: ev.get("event") == event)
        if event == "ack" and not events[-1].get("ok"):
            raise RuntimeError(f"{line!r} was refused: {events[-1]}")
        return events

    def click(text: str) -> None:
        send(json.dumps({"cmd": "click", "text": text}))

    def status() -> dict:
        return send("!status", "status")[-1]

    def host(request: str) -> None:
        send(json.dumps({"cmd": "host", "request": request}))

    try:
        read_until(lambda ev: ev.get("event") == "screen")
        places = {"before the PIN, on the opening screen": status()}
        send(json.dumps({"cmd": "screen"}))
        for request in ("fingerprint", "xpub m/84h/1h/0h", "listwallets", "getlabel"):
            host(request)
        places["before the PIN, after a screen command and four requests of the host"] = status()

        send(json.dumps({"cmd": "pin", "value": PIN}))
        send(json.dumps({"cmd": "pin", "value": PIN}))
        click("Enter recovery phrase")
        send(json.dumps({"cmd": "mnemonic", "value": WORDS}))
        click(DONE)
        places["at the first menu, before any tap"] = status()

        click("Wallets")
        places["after one tap"] = status()
        click("Default")
        places["on the address of the wallet"] = status()
        click("Close")
        click(BACK)
        click("Settings")
        places["on the settings"] = status()
        click("Show recovery phrase")
        places["on the warning of the export"] = status()
        click("Confirm")
        places["on the PIN pad of the way to the export"] = status()
        send(json.dumps({"cmd": "pin", "value": PIN}))
        places["on the export of the key"] = status()
        send("quit", "ack")
        device.wait(timeout=10)
    finally:
        if device.poll() is None:
            device.kill()
            device.wait(timeout=5)

    def said(status_line: dict) -> dict:
        crypto = status_line.get("crypto") or {}
        return {
            "screen": status_line.get("screen"),
            "template": status_line.get("template"),
            "calls": {name: asked.get("calls") for name, asked in sorted(crypto.items())},
        }

    report = {
        "label": label,
        "loopback": os.environ.get("SPECTE_LOOPBACK_LABEL", ""),
        "places": {place: said(status_line) for place, status_line in places.items()},
    }
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    along_the_way(sys.argv[1] if len(sys.argv) > 1 else "probe")
