#!/usr/bin/env python3
"""Record what a card answers, exchange by exchange: the transcript a mock can replay.

    python3 rust/board/tools/card_record.py --out build/card-vjavacard.json
    python3 rust/board/tools/card_record.py --place ref-cardman --reader OMNIKEY --out build/card-real.json

A transcript says which card answered (its ATR), through which reader, under which lease,
and every command with its answer: the bytes on the wire and the status word. The port
replays such a file from its recorded card; the same commands on the same kind of card give
the same bytes again, which is what makes a transcript evidence and not a story.

The commands are the first two of the legacy's smartcard client, read in its source:
`src/keystore/javacard/applets/applet.py` (a SELECT with the AID) and
`src/keystore/javacard/applets/securechannel.py` (`GET_PUBKEY`, sent in the clear). What
comes after them is inside the secure channel of the legacy and is recorded by the legacy
itself, not here.

Needs pyscard on the host (the bench host), as `javacard_seat.py` does.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import javacard_seat

LEGACY_AID = bytes.fromhex("B00B5111CB01")  # src/keystore/javacard/applets/memorycard.py
SCRIPT = (
    ("select the applet of the legacy keystore", bytes([0x00, 0xA4, 0x04, 0x00, len(LEGACY_AID)]) + LEGACY_AID),
    ("the public key of the card, in the clear", bytes([0xB0, 0xB2, 0x00, 0x00])),
)


def labgrid(place: str, *verbs: str, identity: str) -> str:
    out = subprocess.run(
        ["labgrid-client", "-x", javacard_seat.COORDINATOR, "-p", place, *verbs],
        capture_output=True,
        text=True,
        env={**os.environ, "LG_USERNAME": identity},
    )
    if out.returncode:
        raise RuntimeError(f"labgrid-client {' '.join(verbs)} failed: {out.stderr.strip() or out.stdout.strip()}")
    return out.stdout


def exchange(connection, capdu: bytes) -> dict:
    """One command and its answer, as it was on the wire."""
    response, sw1, sw2 = connection.transmit(list(capdu))
    return {"request": capdu.hex().upper(), "response": bytes(response).hex().upper(), "sw": f"{sw1:02X}{sw2:02X}"}


def run(connection, script=SCRIPT) -> dict:
    """Connect, read the ATR, then every command of the script with its answer."""
    connection.connect()
    try:
        got = {"atr": bytes(connection.getATR()).hex().upper(), "exchanges": []}
        for name, capdu in script:
            got["exchanges"].append({"name": name, **exchange(connection, capdu)})
    finally:
        connection.disconnect()
    return got


def legacy_hexid(public: bytes) -> str:
    """The fingerprint the legacy shows for a card: the first four bytes, in hex, of
    `tagged_hash("smartcard/pubkey", <key of the card>)` (src/keystore/memorycard.py:356-358),
    where the tag is hashed twice before the key (src/helpers.py:33-36). The key is the 64 bytes
    the legacy keeps of the 65 the card answers (`secp256k1.ec_pubkey_parse`,
    src/keystore/javacard/applets/securechannel.py:57): x then y, each backwards.
    `public` is what the card answered to `GET_PUBKEY`. The model does not hash, so the
    transcript carries what the legacy computes."""
    hashtag = hashlib.sha256(b"smartcard/pubkey").digest()
    held = public[1:33][::-1] + public[33:65][::-1]
    return hashlib.sha256(hashtag + hashtag + held).digest()[:4].hex()


def transcript(got: dict, reader: str, place: str, identity: str) -> dict:
    """The file: the card, the way to it, the exchanges."""
    card = {"atr": got["atr"], "reader": reader, "place": place, "lease": identity,
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    # a card that answered its key (65 bytes from 04, status 9000) has a fingerprint to show
    for asked in got["exchanges"]:
        public = bytes.fromhex(asked["response"])
        if asked["request"] == SCRIPT[1][1].hex().upper() and asked["sw"] == "9000" and len(public) == 65 and public[0] == 4:
            card["hexid"] = legacy_hexid(public)
    return {"card": card, "exchanges": got["exchanges"]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="record what a card answers, exchange by exchange")
    parser.add_argument("--out", type=Path, required=True, help="where the transcript is written")
    parser.add_argument("--identity", default=f"card-record-{os.getpid()}")
    parser.add_argument("--place", default=javacard_seat.PLACE, help="the labgrid place that is leased")
    parser.add_argument("--reader", default=javacard_seat.READER, help="the reader, as PC/SC names it")
    args = parser.parse_args(argv)
    if args.place == javacard_seat.PLACE:
        os.environ["PCSCLITE_CSOCK_NAME"] = javacard_seat.LANE_SOCKET  # before the PC/SC library is loaded
    try:
        from smartcard.Exceptions import SmartcardException
        from smartcard.System import readers
    except ImportError:
        print("this Python has no pyscard: the recorder needs the bench host's", file=sys.stderr)
        return 2
    try:
        labgrid(args.place, "acquire", identity=args.identity)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(f"the seat {args.place} is not to be had: {error}", file=sys.stderr)
        return 3
    try:
        found = [reader for reader in readers() if str(reader) == args.reader]
        if not found:
            print(f"no reader {args.reader!r}: {[str(r) for r in readers()]}", file=sys.stderr)
            return 1
        deadline = time.time() + javacard_seat.SECONDS_TO_WAIT
        while True:
            try:
                got = run(found[0].createConnection())
                break
            except SmartcardException:
                # the virtual card connects to its lane instance again every half second
                if time.time() > deadline:
                    print(f"the card did not answer in {javacard_seat.SECONDS_TO_WAIT} s", file=sys.stderr)
                    return 1
                time.sleep(1)
    finally:
        labgrid(args.place, "release", identity=args.identity)
    record = transcript(got, args.reader, args.place, args.identity)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    sys.exit(main())
