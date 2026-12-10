#!/usr/bin/env python3
"""The wire of Specter-DIY: what the oracle writes on it, what the port writes, and the two
against each other.

The oracle is the legacy simulator (the tree `SPECTER_LEGACY_ROOT` names, its unix binary
built), which answers on 127.0.0.1:8789 once its main menu is reached. The port is the
loopback of the device crate with `--usb=<address>` (`rust/board/device/examples/loopback.rs`
and `loopback/usb.rs`). Both are given the same commands in the same bytes, write by write,
and what came back is kept, with when it came.

    # the oracle alone, in a network namespace (its three ports are fixed): the vectors and a
    # transcript. The vectors are what rust/board/device/tests/wire.rs replays against the codec.
    <netns> .venv/bin/python rust/board/tools/usb_wire.py record --out <dir>

    # the port alone, anywhere: the vectors against it. Needs the loopback: built here, or named
    # by SPECTE_LOOPBACK, as journey.py has it.
    .venv/bin/python rust/board/tools/usb_wire.py replay --out <dir>

    # both, in a network namespace, with the test mnemonic on each: the proof. Bitcoin Core
    # judges what each signed.
    <netns> .venv/bin/python rust/board/tools/usb_wire.py prove --out <dir>

Every command is sent as the legacy's framing is put to the test: writes of at most 64
bytes, a pause after each, so that the oracle reads each one alone (as `usb.read(64)` gives
it) and the port is given the same reads. A command that needs the user is acknowledged
first: the ACK is read before anyone taps.

The key material is the test mnemonic of the stories (public) and what a regtest node of the
run makes; `getrandom` is a shape, never a value that is compared.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import select
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BOARD = HERE.parents[0]
sys.path.insert(0, str(HERE))

import console  # noqa: E402
import journey  # noqa: E402

WORDS = journey.TEST_WORDS  # the test mnemonic of the stories
PIN = journey.PIN
ACK = b"ACK\r\n"
ORACLE = ("127.0.0.1", 8789)
# where the port listens when it shares the namespace with the oracle: the legacy's client
# looks for a simulator on 8789 to 8798 (hwidevice.py:224)
BESIDE_THE_ORACLE = 8790
VECTORS = BOARD / "device" / "tests" / "wire_vectors.json"
PAUSE = 0.4  # seconds after a write: the oracle reads a write alone, and answers at once
SETTLE = 0.8  # seconds of silence after the last write before an answer is called missing
QUIET = 0.3  # seconds of silence of the port's console before it is read to the end
ABOUT = ("What the legacy simulator (the oracle) wrote on its USB wire for a list of commands, "
         "byte for byte and exchange by exchange. Replayed against the codec by "
         "rust/board/device/tests/wire.rs and against the port by rust/board/tools/test_usb_wire.py. "
         "Made by rust/board/tools/usb_wire.py record.")

# What the oracle answers, byte for byte.
UNKNOWN = b"error: Can't find matching app for this request:\n\n b''\r\n"
LABEL = b"Specter-DIY\r\n"
EMPTY = b"\r\n"
CANCELLED = b"error: User cancelled\r\n"


class WireError(Exception):
    """What a device wrote is not what the wire says."""


class Shape:
    """An answer known by its shape alone: what is random stays so."""

    def __init__(self, pattern: str):
        self.pattern = pattern

    def holds(self, reply: str) -> bool:
        return re.fullmatch(self.pattern, reply) is not None


ANY = object()  # an answer the recorder learns from the oracle and writes down


def reads_of(data: bytes, size: int = 64) -> list[bytes]:
    """The bytes as reads of the port give them: `usb.read(64)`."""
    return [data[at:at + size] for at in range(0, len(data), size)]


# The cases: a name, the writes, and the exchanges the oracle is meant to make of them (after
# which write the ACK comes, what the user taps between the ACK and the answer, what it
# writes). The line of src/hosts/usb.py each is written from is cited where there is one.
CASES: list[tuple[str, list[bytes], list[tuple[int, str | None, object]]]] = [
    ("a command ended by CRLF", [b"hello\r\n"], [(1, None, UNKNOWN)]),                      # usb.py:124
    ("a command ended by a line feed alone", [b"hello\n"], [(1, None, UNKNOWN)]),
    ("a command ended by a carriage return alone", [b"hello\r"], [(1, None, UNKNOWN)]),
    ("the client's form: the start-over and the command in one write",                      # hwidevice.py:265-271
     [b"\r\n\r\ngetlabel\r\n"], [(1, None, LABEL)]),
    ("an empty command answers an empty line", [b"\r\n"], [(1, None, EMPTY)]),               # usb.py:71-73
    ("the client's form of an empty command", [b"\r\n\r\n\r\n"], [(1, None, EMPTY)]),
    ("the start-over alone leaves an empty command under way", [b"\r\n\r\n", b"\r\n"],      # usb.py:135-139
     [(2, None, EMPTY)]),
    ("the start-over drops what came before it", [b"junk\r\n\r\ngetlabel\r\n"],             # usb.py:128-134
     [(1, None, LABEL)]),
    ("the start-over drops the command under way", [b"getlabel and ju", b"\r\n\r\ngetlabel\r\n"],
     [(2, None, LABEL)]),
    ("what follows the start-over is kept until its end", [b"old\r\n\r\ngetla", b"bel\r\n"],
     [(2, None, LABEL)]),
    ("two line feeds start over", [b"hello\n\ngetlabel\n"], [(1, None, LABEL)]),
    ("two carriage returns start over", [b"hello\r\rgetlabel\r"], [(1, None, LABEL)]),
    ("CRLF ends the command before two line feeds start over", [b"getlabel\n\ngetlabel\r\n"],
     [(1, None, UNKNOWN)]),                                                                # usb.py:124-142
    ("CRLF is looked for before two carriage returns start over", [b"getlabel\r\rgetlabel\r\n"],
     [(1, None, UNKNOWN)]),
    ("of two commands in one read the second is thrown away", [b"hello\r\ngetlabel\r\n"],
     [(1, None, UNKNOWN)]),                                                                # usb.py:143-145
    ("an end that comes in two reads ends two commands", [b"getlabel\r", b"\n"],
     [(1, None, LABEL), (2, None, EMPTY)]),
    ("three carriage returns: a start-over, then an empty command", [b"hello\r\r\r"],
     [(1, None, EMPTY)]),
    ("a command with no end is no command", [b"getlabel"], []),                            # usb.py:119-121
    ("a command longer than a read comes in reads of 64 bytes",
     reads_of(b"x" * 150) + [b"\r\n"], [(4, None, UNKNOWN)]),                              # usb.py:110
    ("over 240 bytes the legacy echoes the hundred bytes that follow them",                 # specter.py:645, :707
     reads_of(b"y" * 240 + b"z" * 100 + b"w" * 60) + [b"\r\n"],
     [(8, None, b"error: Can't find matching app for this request:\n\n b'" + b"z" * 100 + b"'\r\n")]),
    ("the wallets of the device", [b"listwallets\r\n"], [(1, None, ANY)]),
    ("a long answer, in pieces of 32 bytes", [b"getrandom 200\r\n"],
     [(1, None, Shape(r"[0-9a-f]{400}\r\n"))]),                                              # usb.py:91-97
    ("the words of a mnemonic the host sends, refused by the user",
     reads_of(WORDS.encode()) + [b"\r\n"], [(len(reads_of(WORDS.encode())) + 1, "Cancel", CANCELLED)]),
    ("set_mnemonic from a host: no app takes it",
     reads_of(b"set_mnemonic " + WORDS.encode()) + [b"\r\n"],
     [(len(reads_of(b"set_mnemonic " + WORDS.encode())) + 1, None, UNKNOWN)]),
    ("the acknowledgement comes before the user is asked", [b"setlabel Home\r\n"],
     [(1, "Confirm", b"Home\r\n")]),                                                     # usb.py:161-162
    ("the label the user confirmed", [b"getlabel\r\n"], [(1, None, b"Home\r\n")]),
    ("a label the user refuses", [b"setlabel Elsewhere\r\n"], [(1, "Cancel", CANCELLED)]),  # label.py:41-42
    ("the label stayed", [b"getlabel\r\n"], [(1, None, b"Home\r\n")]),
    ("a label that is nothing is refused before any screen", [b"setlabel\r\n"],
     [(1, None, b"error: Device label cannot be empty\r\n")]),                              # label.py:34-35
    ("a label of spaces alone is nothing", [b"setlabel   \r\n"],
     [(1, None, b"error: Device label cannot be empty\r\n")]),
    ("the label is still the one confirmed", [b"getlabel\r\n"], [(1, None, b"Home\r\n")]),
]


# The wire as a host sees it.


def ask(address: tuple[str, int], writes: list[bytes], tap=None, pause: float = PAUSE,
        settle: float = SETTLE, tap_name: str | None = None) -> dict:
    """One connection: the writes with a pause after each, and all that came back.

    Said: when each read came (seconds after the first write), how many bytes had come after
    each write, and when the user was asked (`tap`, asked by the name of what was tapped), if
    it was: after the ACK, never before."""
    sock = socket.create_connection(address, timeout=5)
    sock.setblocking(False)
    reads: list[tuple[float, bytes]] = []
    began: float | None = None

    def drain(seconds: float) -> None:
        end = time.monotonic() + seconds
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return
            there, _, _ = select.select([sock], [], [], left)
            if not there:
                continue
            try:
                data = sock.recv(65536)
            except (BlockingIOError, InterruptedError):
                continue
            if not data:
                return
            reads.append((round(time.monotonic() - began, 4), data))

    marks: list[int] = []
    tapped: float | None = None
    try:
        for data in writes:
            if began is None:
                began = time.monotonic()
            sock.sendall(data)
            drain(pause)
            marks.append(sum(len(data) for _, data in reads))
        if tap is not None:
            if not marks or marks[-1] < len(ACK):
                raise WireError(f"no ACK before the user was asked: {reads!r}")
            tapped = round(time.monotonic() - began, 4)
            tap()
        drain(settle)
    finally:
        sock.close()
    return {"writes": [bytes(data) for data in writes], "reads": reads, "marks": marks,
            "tapped": tapped, "tap": tap_name if tapped is not None else None}


def exchanges_of(answer: dict) -> list[dict]:
    """The exchanges of what came back: each is the ACK, then the answer up to its end of a
    line; and the write after which its ACK had come. An answer of the legacy ends with
    `\r\n` and holds no other (specter.py:707 writes `\n` alone inside its own)."""
    total = b"".join(data for _, data in answer["reads"])
    out: list[dict] = []
    ends_of_acks: list[int] = []
    at = 0
    while at < len(total):
        if total[at:at + len(ACK)] != ACK:
            raise WireError(f"{total[at:at + 12]!r} where the ACK belongs")
        end = total.find(b"\r\n", at + len(ACK))
        if end < 0:
            raise WireError(f"an answer without its end: {total[at:]!r}")
        out.append({"after": 0, "tap": None, "reply": total[at:end + 2].decode("latin-1")})
        ends_of_acks.append(at + len(ACK))
        at = end + 2
    for exchange, ack_ends in zip(out, ends_of_acks):
        # the ACK of an exchange is there once as many bytes as its end came
        after = [write for write, mark in enumerate(answer["marks"], start=1) if mark >= ack_ends]
        if not after:
            raise WireError(f"an ACK never came: {answer['marks']}")
        exchange["after"] = after[0]
    if answer["tapped"] is not None:
        out[0]["tapped"] = answer["tapped"]
        out[0]["tap"] = answer["tap"]
    return out


def text(data: bytes) -> str:
    """Bytes as a JSON string keeps them whole: one character for one byte."""
    return data.decode("latin-1")


def legacy_command(writes: list[bytes]) -> list[bytes]:
    """The commands `USBHost.read_to_file` (src/hosts/usb.py:103-149) says are ready for a list
    of reads, the file in memory: the legacy's own lines, as near as Python allows them.

    It is what the recorder writes beside each exchange, so that the codec is judged on the
    command it gives too, and not only on when it says the command is ready."""
    data = b""
    ready = []
    for res in writes:
        if len(res) == 0:
            continue
        if b"\n" not in res and b"\r" not in res:
            data += res
            continue

        def take(res: bytes, data: bytes) -> tuple[bool, bytes, bytes]:
            """(ready, the file, the read after the start-over), as the legacy's returns say."""
            for eol in [b"\r\n", b"\r", b"\n"]:
                if eol * 2 in res:
                    arr = res.split(eol * 2)
                    data = b""
                    res = arr[-1]
                    if eol not in res:
                        return False, data + res, res
                if eol in res:
                    arr = res.split(eol)
                    return True, data + arr[0], res
            raise WireError("a read with an end of a line has one of the three")

        done, data, _ = take(res, data)
        if done:
            ready.append(data)
            data = b""
    return ready


def bytes_of(text_: str) -> bytes:
    return text_.encode("latin-1")


def lines_of(name: str, answer: dict) -> list[str]:
    out = [f"--- {name}"]
    out += [f"> {data!r}" for data in answer["writes"]]
    out += [f"< +{at:6.3f}s {data!r}" for at, data in answer["reads"]]
    return out


# The two devices.


class Oracle:
    """The legacy simulator with the test mnemonic at its main menu."""

    def __init__(self, out: Path):
        sys.path.insert(0, str(ROOT / "python"))
        from specter_harness.device import DeviceSession  # the harness starts the simulator
        legacy_root = os.environ.get("SPECTER_LEGACY_ROOT")
        self.scratch = Path(tempfile.mkdtemp(prefix="usb-wire-oracle-"))
        self.session = DeviceSession(target="legacy_sim", legacy_root=legacy_root,
                                     artifacts=self.scratch, log_path=out / "simulator.log")
        self.sim = self.session._backend
        self.to_the_menu()

    def to_the_menu(self) -> None:
        session = self.session
        session.enter_pin(PIN)
        session.enter_pin(PIN)
        session.click("Enter recovery phrase")
        session.enter_mnemonic(WORDS)
        session.click(journey.DONE)
        menu = session.current_screen(timeout=30)
        if menu.get("screen") != "Menu":
            raise WireError(f"the oracle is not at its main menu: {menu.get('screen')}")

    def tap(self, text: str) -> None:
        self.session.click(text)

    def say(self) -> dict:
        info = dict(self.sim.identity_info or {})
        return {key: info.get(key) for key in ("code", "application", "tree", "binary")}

    def asks(self, writes: list[bytes], tap: str | None = None, **how) -> dict:
        return ask(ORACLE, writes, tap=(lambda: self.tap(tap)) if tap else None, tap_name=tap, **how)

    def close(self) -> None:
        self.session.close()
        shutil.rmtree(self.scratch, ignore_errors=True)


class Port:
    """The loopback of the device crate: its console on a pipe, its wire on a TCP port."""

    def __init__(self, address: tuple[str, int], real: bool = False, out: Path | None = None):
        more = [f"--usb={address[0]}:{address[1]}"] + (["--wallet=real"] if real else [])
        self.address = address
        self.port = console.LoopbackPort("regtest", more=more)
        self.port.quiet_seconds = QUIET
        self.out = out if out is not None else Path(tempfile.mkdtemp(prefix="usb-wire-port-"))
        self.out.mkdir(parents=True, exist_ok=True)
        self.device = journey.Device(self.port, self.out, restart=None)
        with contextlib.redirect_stdout(sys.stderr):  # the boot report is the harness's to print
            up = console.wait_for_boot(self.port, 20)
        if not up:
            self.close()
            raise WireError("the loopback did not come up")
        self.device.screen = self.device.command('{"cmd":"screen"}')

    def to_the_menu(self) -> None:
        journey.unlock_with(self.device, WORDS)

    def console_says(self) -> list[dict]:
        """What the console has to say of what the wire asked: read to its silence."""
        events: list[dict] = []
        while True:
            raw = self.port.readline()
            if raw is None:
                return events
            self.device.say(f"< {raw.decode('utf-8', errors='replace')}")
            event = console.event_of(raw)
            if event is None:
                continue
            events.append(event)
            if event.get("event") == "screen":
                self.device.screen = event

    def tap(self, text: str) -> None:
        """A tap on the console while a request of the wire waits for the user."""
        self.console_says()
        self.device.command(json.dumps({"cmd": "click", "text": text}))

    def say(self) -> dict:
        return self.device.control("!identity")

    def asks(self, writes: list[bytes], tap: str | None = None, **how) -> dict:
        answer = ask(self.address, writes, tap=(lambda: self.tap(tap)) if tap else None, tap_name=tap, **how)
        self.console_says()
        return answer

    def close(self) -> None:
        self.device.log.close()
        self.port.close()


def a_free_port() -> tuple[str, int]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return "127.0.0.1", probe.getsockname()[1]


def loopback_program() -> str | None:
    """The loopback, built already: the one SPECTER_LOOPBACK names, or the example cargo put in
    a build directory it uses here. `None` leaves the port to `cargo host-run`
    (`console.LoopbackPort`), which builds it."""
    named = os.environ.get("SPECTE_LOOPBACK")
    if named:
        return named
    import platform
    homes = [os.environ.get("CARGO_TARGET_DIR"), str(BOARD / "target"), str(ROOT / "rust" / "target")]
    machine = platform.machine()
    triple = {"x86_64": "x86_64-unknown-linux-gnu", "aarch64": "aarch64-unknown-linux-gnu"}.get(machine)
    if triple is None:
        return None
    for home in homes:
        if not home:
            continue
        built = Path(home) / triple / "debug" / "examples" / "loopback"
        if built.is_file():
            return str(built)
    return None


def the_loopback() -> str:
    """The loopback program for a test: built already, or through cargo when cargo is there.
    `unittest.SkipTest` when neither is."""
    import unittest
    program = loopback_program()
    if program is None and shutil.which("cargo") is None:
        raise unittest.SkipTest("no loopback is built and cargo is not on the PATH: build it with "
                                "`cd rust/board && cargo host-test -p specte-device --no-run`, or name "
                                "one in SPECTE_LOOPBACK")
    return program or "cargo host-run"


# record: the oracle makes the vectors.


def record(args) -> int:
    """The oracle on every case: checked against what the case means, then written as the vectors."""
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    oracle = Oracle(out)
    try:
        cases = []
        for name, writes, meant in CASES:
            tap = next((text_ for _, text_, _ in meant if text_), None)
            answer = oracle.asks(writes, tap)
            got = exchanges_of(answer)
            print("\n".join(lines_of(name, answer)), flush=True)
            commands = legacy_command(writes)
            if len(got) != len(meant) or len(commands) != len(got):
                raise WireError(f"{name}: {len(got)} exchanges, the legacy's rule says "
                                f"{len(commands)}, the case means {len(meant)}")
            for exchange, command, (after, _, expected) in zip(got, commands, meant):
                exchange["command"] = text(command)
                if exchange["after"] != after:
                    raise WireError(f"{name}: the ACK came after write {exchange['after']}, "
                                    f"the case means {after}")
                if not holds(expected, the_body(exchange["reply"])):
                    raise WireError(f"{name}: the oracle wrote {the_body(exchange['reply'])!r}, "
                                    f"the case means {expected!r}")
                exchange["tap"] = tap if exchange is got[0] else None
                if isinstance(expected, Shape):
                    exchange["shape"] = expected.pattern
            cases.append({"name": name, "writes": [text(data) for data in writes], "exchanges": got})
            print(f"    {len(got)} exchange(s), as the case means", flush=True)
        vectors = {
            "about": ABOUT,
            "oracle": {**oracle.say(), "recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "state": "the test mnemonic of the stories at its main menu, regtest; a label "
                                "is set by one of the cases and stays for those after it"},
            "cases": cases,
        }
        if args.vectors:
            args.vectors.write_text(json.dumps(vectors, indent=1) + "\n", encoding="utf-8")
            print(f"wrote {args.vectors} ({len(cases)} cases)")
        return 0
    finally:
        oracle.close()


def holds(expected: object, reply: str) -> bool:
    if expected is ANY:
        return True
    if isinstance(expected, Shape):
        return expected.holds(reply)
    return reply == text(expected)


def the_body(reply: str) -> str:
    """An exchange without its ACK: the answer, with its end of a line."""
    if not reply.startswith(text(ACK)):
        raise WireError(f"{reply[:16]!r} where the ACK belongs")
    return reply[len(ACK):]


# replay: the vectors against the port.


def verdicts(case: dict, got: list[dict]) -> list[str]:
    """Of each exchange: `same`, `shape`, `known` (the port's reply is the one the vectors hold
    for it, with its issue) or `new`. A case with no exchange is `same` when the port made none."""
    meant = case["exchanges"]
    if not meant:
        return ["same"] if not got else ["new"]
    if [(e["after"], e.get("tap")) for e in got] != [(e["after"], e.get("tap")) for e in meant]:
        return ["new"]
    out = []
    for expected, exchange in zip(meant, got):
        if expected["reply"] == exchange["reply"]:
            out.append("same")
        elif expected.get("shape") and Shape(expected["shape"]).holds(the_body(exchange["reply"])):
            out.append("shape")
        elif expected.get("the_port") == exchange["reply"] and case.get("issue"):
            out.append("known")
        else:
            out.append("new")
    return out


WORST = {"same": 0, "shape": 1, "known": 2, "new": 3}


def replay(args) -> int:
    """The vectors against the port: the same writes, and what the port answers."""
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    port = Port(a_free_port(), real=False, out=out)
    try:
        port.to_the_menu()
        rows = []
        for case in vectors["cases"]:
            writes = [bytes_of(data) for data in case["writes"]]
            tap = next((e.get("tap") for e in case["exchanges"] if e.get("tap")), None)
            answer = port.asks(writes, tap)
            got = exchanges_of(answer)
            marks = verdicts(case, got)
            worst = max(marks, key=WORST.get)
            rows.append({"name": case["name"], "oracle": [e["reply"] for e in case["exchanges"]],
                         "port": [e["reply"] for e in got], "verdict": worst, "exchanges": marks})
            print("\n".join(lines_of(case["name"], answer)))
            print(f"    {worst}" + (f" ({case['issue']})" if worst == "known" else ""), flush=True)
            if args.pin and worst in ("known", "new") and (not args.only or case["name"] in args.only):
                for expected, exchange in zip(case["exchanges"], got):
                    if expected["reply"] != exchange["reply"]:
                        expected["the_port"] = exchange["reply"]
                case["issue"] = args.pin
        if args.pin:
            VECTORS.write_text(json.dumps(vectors, indent=1) + "\n", encoding="utf-8")
            said = f"the cases named by --only: {sorted(args.only)}" if args.only else "every case"
            print(f"pinned in {VECTORS}: the port's replies where they differ, as {args.pin!r} ({said})")
        report = {"began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "identity": port.say(),
                  "cases": rows}
        (out / "port.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        count = {name: sum(row["verdict"] == name for row in rows) for name in WORST}
        print(f"{len(rows)} cases: {count['same']} the same bytes, {count['shape']} of the same shape, "
              f"{count['known']} a known difference, {count['new']} a difference that is new")
        return 1 if count["new"] else 0
    finally:
        port.close()


# prove: the oracle and the port asked the same questions.


def both(oracle: Oracle, port: Port, name: str, request: bytes, tap: str | None = None) -> dict:
    """The same command, in the same writes, to both devices."""
    writes = reads_of(request)
    return {"name": name, "writes": [text(data) for data in writes],
            "oracle": oracle.asks(writes, tap, pause=PAUSE if len(writes) < 3 else 0.1),
            "port": port.asks(writes, tap, pause=PAUSE if len(writes) < 3 else 0.1)}


def answers(side: dict) -> list[str]:
    return [exchange["reply"] for exchange in exchanges_of(side)]


def body(side: dict) -> bytes:
    """The answer without its ACK and its end of line."""
    reply = answers(side)[0]
    if not (reply.startswith(text(ACK)) and reply.endswith("\r\n")):
        raise WireError(f"not an answer of the wire: {reply!r}")
    return bytes_of(reply[len(ACK):-2])


def a_psbt(core: journey.Core) -> bytes:
    return (journey.a_transaction_of_the_device(core) or "").encode("ascii")


def judge(core: journey.Core, signed: bytes) -> dict:
    """Core on what a device signed, as the journeys judge it (journey.Core.judge), and the
    signature of every input as Core reads it back from the transaction it finalized. The node
    of a run has no index of its transactions: the raw one is read through the block the
    miner's wallet names."""
    said = core.judge(text(signed))
    if not said.get("complete"):
        return said
    block = core.ask("gettransaction", said["txid"], wallet="miner").get("blockhash")
    transaction = core.ask("decoderawtransaction", core.call("getrawtransaction", said["txid"], "false", block))
    said["signatures"] = [vin.get("txinwitness", []) or [vin.get("scriptSig", {}).get("hex", "")]
                          for vin in transaction["vin"]]
    return said


def prove(args) -> int:
    """The oracle and the port, the test mnemonic on each, asked the same questions."""
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    address = ("127.0.0.1", args.port)
    oracle = Oracle(out)
    port = Port(address, real=True, out=out)
    core = journey.Core(args.bitcoind)
    checks: dict[str, bool] = {}
    transcript: list[dict] = []
    try:
        port.to_the_menu()
        report = {"began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "oracle": oracle.say(), "port": port.say(), "the_port_listens_on": list(address),
                  "core": args.bitcoind}

        def ask_both(name: str, request: bytes, tap: str | None = None) -> dict:
            row = both(oracle, port, name, request, tap)
            transcript.append(row)
            for side in ("oracle", "port"):
                print("\n".join(lines_of(f"{name} [{side}]", row[side])))
            print(f"    oracle: {answers(row['oracle'])!r}\n    port:   {answers(row['port'])!r}", flush=True)
            return row

        def same(name: str, a, b) -> bool:
            checks[name] = a == b
            return a == b

        # 1. the fingerprint: equal hex, and the one of the vector
        row = ask_both("fingerprint", b"fingerprint\r\n")
        a, b = body(row["oracle"]), body(row["port"])
        same("the_fingerprint_is_equal_hex", a, b)
        checks["the_fingerprint_is_the_vectors"] = a.decode("ascii", "replace") == journey.TEST_FINGERPRINT

        # 2. the account keys at four paths: equal strings
        for path in ("m/84h/1h/0h", "m/44h/1h/0h", "m/49h/1h/0h", "m/86h/1h/0h"):
            row = ask_both(f"xpub {path}", f"xpub {path}\r\n".encode())
            a, b = body(row["oracle"]), body(row["port"])
            same(f"the_xpub_is_equal_{path}", a, b)
            checks[f"the_xpub_is_an_xpub_{path}"] = len(a) == 111

        # 3. a transaction of the device's account, confirmed on both: the signatures of every
        #    input are equal, and Core takes each to its mempool and a block
        row = ask_both("sign, confirmed", b"sign " + a_psbt(core), tap="Confirm")
        by_oracle, by_port = body(row["oracle"]), body(row["port"])
        checks["each_answer_is_a_psbt"] = by_oracle.startswith(b"cHNi") and by_port.startswith(b"cHNi")
        judged = [judge(core, signed) for signed in (by_oracle, by_port)]
        row["core"] = judged
        checks["core_takes_each_to_a_block"] = all(said.get("complete") and said.get("confirmations") == 1
                                                   for said in judged)
        signatures = [said.get("signatures") for said in judged]
        checks["the_signatures_of_every_input_are_equal"] = signatures[0] == signatures[1] and bool(signatures[0])
        checks["the_two_answers_are_the_same_bytes"] = by_oracle == by_port

        # 4. the same, refused on both: the line of a refusal, and no signature anywhere
        row = ask_both("sign, refused", b"sign " + a_psbt(core), tap="Cancel")
        a, b = answers(row["oracle"]), answers(row["port"])
        same("sign_refused_is_the_same_line", a, b)
        checks["sign_refused_is_the_legacy_line"] = a == [text(CANCELLED)]

        # 5. random bytes: a shape on each
        row = ask_both("getrandom 16", b"getrandom 16\r\n")
        a, b = body(row["oracle"]), body(row["port"])
        checks["getrandom_is_32_hex_on_each"] = re.fullmatch(rb"[0-9a-f]{32}", a) is not None \
            and re.fullmatch(rb"[0-9a-f]{32}", b) is not None

        # 6. an unknown command, an empty line and a doubled EOL: the same answers and framing.
        #    What differs is said with the issue of the port's finding, not hidden.
        vectors = json.loads(VECTORS.read_text(encoding="utf-8")) if VECTORS.is_file() else {"cases": []}
        held = {case["name"]: case for case in vectors["cases"]}
        for name, request in (("an unknown command", b"hello there\r\n"), ("an empty line", b"\r\n"),
                              ("a doubled EOL", b"junk\r\n\r\ngetlabel\r\n")):
            row = ask_both(name, request)
            a, b = answers(row["oracle"]), answers(row["port"])
            if a == b:
                checks[f"{name}_the_same_bytes"] = True
                continue
            expected = next((case for case in held.values()
                             if [bytes_of(w) for w in case["writes"]] == [request]), None)
            known = expected is not None and [e.get("the_port") for e in expected["exchanges"]] == b \
                and bool(expected.get("issue"))
            row["known_difference"] = expected.get("issue") if known else "new"
            checks[f"{name}_differs_as_known"] = known

        report["checks"] = checks
        report["transcript"] = transcript
        (out / "proof.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        for key, value in checks.items():
            print(f"{'ok  ' if value else 'FAIL'} {key}")
        return 0 if all(checks.values()) else 1
    finally:
        port.close()
        core.stop()
        oracle.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("what", choices=("record", "replay", "prove"))
    parser.add_argument("--out", type=Path, required=True, help="where the transcripts go")
    parser.add_argument("--vectors", type=Path, default=VECTORS,
                        help="record: the file the vectors are written to")
    parser.add_argument("--pin", metavar="ISSUE",
                        help="replay: write the port's replies into the vectors where they differ, "
                             "as a known difference of that issue")
    parser.add_argument("--only", action="append", default=[], metavar="CASE",
                        help="replay --pin: pin these cases alone")
    parser.add_argument("--port", type=int, default=BESIDE_THE_ORACLE,
                        help="prove: where the port listens beside the oracle")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    args = parser.parse_args()
    return {"record": record, "replay": replay, "prove": prove}[args.what](args)


if __name__ == "__main__":
    sys.exit(main())
