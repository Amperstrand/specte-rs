#!/usr/bin/env python3
"""The virtual Java Card seat, under its labgrid lease.

    python3 rust/board/tools/javacard_seat.py             # take the seat, ask the card, let go
    python3 rust/board/tools/javacard_seat.py --identity mylane

The card is a labgrid place on the bench host, `vcard-javacard`: jCardSim (a Java Card
runtime on the JVM) behind the Amperstrand VpcdBridge, reached through the lane pcscd
instance `pcscd-lane@vjavacard`, never the system pcscd. One line of JSON says what the
card answered; the exit code is 0 when it is the card this tool expects, 1 when it answered
something else, 2 when this Python has no PC/SC, 3 when the seat is not to be had.

Needs pyscard on the host, which `requirements.txt` does not name (the gate's Python must
not need a card). `labgrid-client` reaches the coordinator as `hw_worker.py` does, with
`LG_COORDINATOR`; the lease is held under `--identity`.

Runbook: tools/labgrid/vcard/README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

PLACE = "vcard-javacard"
COORDINATOR = os.environ.get("LG_COORDINATOR", "127.0.0.1:20408")
# the socket of the lane pcscd instance; the PC/SC library reads the name when it is loaded
LANE_SOCKET = "/run/pcscd-lane-vjavacard.comm"
READER = "vJavaCard sim 00 00"
ATR = "3B858131FE458073C8211084"
ECHO_AID = bytes.fromhex("A00000015145434F01")
MARK = bytes.fromhex("564A41564143415244")  # VJAVACARD: in what the echo applet answers to SELECT
PING = b"ping"
# the card connects to the lane instance again every half second after that instance starts
SECONDS_TO_WAIT = 30


def labgrid(*args: str, identity: str) -> str:
    out = subprocess.run(
        ["labgrid-client", "-x", COORDINATOR, "-p", PLACE, *args],
        capture_output=True,
        text=True,
        env={**os.environ, "LG_USERNAME": identity},
    )
    if out.returncode:
        raise RuntimeError(f"labgrid-client {' '.join(args)} failed: {out.stderr.strip() or out.stdout.strip()}")
    return out.stdout


def select(aid: bytes) -> bytes:
    """A SELECT by AID, as the card takes it."""
    return bytes([0x00, 0xA4, 0x04, 0x00, len(aid)]) + aid


def echo(data: bytes) -> bytes:
    """What the echo applet answers to: any other instruction that carries data."""
    return bytes([0x00, 0xB0, 0x00, 0x00, len(data)]) + data


def judge(got: dict) -> bool:
    """The card is the one this tool expects: the ATR, the mark in the answer to SELECT, the bytes back."""
    return (
        got.get("atr") == ATR
        and got["select"]["sw"] == "9000"
        and MARK.hex().upper() in got["select"]["response"]
        and got["echo"]["sw"] == "9000"
        and got["echo"]["response"] == PING.hex().upper() + "9000"
    )


def ask(connection, exchanges: list | None = None) -> dict:
    """Connect, read the ATR, select the echo applet, send four bytes: one dict says what came back.

    `exchanges`, when given, takes every exchange as it was on the wire: the request, the
    data and the status word, which is the shape a recorded transcript of a card has.
    """
    connection.connect()
    got = {"atr": bytes(connection.getATR()).hex().upper()}
    for name, capdu in (("select", select(ECHO_AID)), ("echo", echo(PING))):
        response, sw1, sw2 = connection.transmit(list(capdu))
        got[name] = {
            "request": capdu.hex().upper(),
            "response": bytes(response).hex().upper(),
            "sw": f"{sw1:02X}{sw2:02X}",
        }
        if exchanges is not None:
            exchanges.append(got[name])
    connection.disconnect()
    got["ok"] = judge(got)
    return got


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the virtual Java Card seat, under its labgrid lease")
    parser.add_argument("--identity", default=f"javacard-seat-{os.getpid()}", help="the name the lease is held under")
    args = parser.parse_args(argv)
    try:
        labgrid("acquire", identity=args.identity)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(f"the seat {PLACE} is not to be had: {error}", file=sys.stderr)
        return 3
    try:
        os.environ["PCSCLITE_CSOCK_NAME"] = LANE_SOCKET  # before the PC/SC library is loaded
        try:
            from smartcard.Exceptions import CardConnectionException
            from smartcard.System import readers
        except ImportError:
            print("this Python has no pyscard: the card seat needs the bench host's", file=sys.stderr)
            return 2
        found = [reader for reader in readers() if str(reader) == READER]
        if not found:
            print(f"no reader {READER!r} on the lane instance: {[str(r) for r in readers()]}", file=sys.stderr)
            return 1
        deadline = time.time() + SECONDS_TO_WAIT
        while True:
            try:
                got = ask(found[0].createConnection())
                break
            except CardConnectionException:
                if time.time() > deadline:
                    print(f"the card did not answer in {SECONDS_TO_WAIT} s", file=sys.stderr)
                    return 1
                time.sleep(1)
    finally:
        labgrid("release", identity=args.identity)
    print(json.dumps({"place": PLACE, "identity": args.identity, **got}))
    return 0 if got["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
