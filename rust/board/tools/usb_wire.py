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
    # judges what each signed, and the vectors of the signature
    # (rust/wallet/src/signing/oracle_answers.json) go to both devices, whole answers compared.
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
    ("a carriage return ends a command that holds two line feeds", [b"hello\n\ngetlabel\r"],
     [(1, None, UNKNOWN)]),                                                                # usb.py:124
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
    ("over 240 bytes the legacy echoes the hundred bytes that follow them",                 # specter.py:653, :707
     reads_of(b"y" * 240 + b"z" * 100 + b"w" * 60) + [b"\r\n"],
     [(8, None, b"error: Can't find matching app for this request:\n\n b'" + b"z" * 100 + b"'\r\n")]),
    ("241 bytes: the legacy echoes the one byte that follows its first 240",               # specter.py:653, :707
     reads_of(b"x" * 241) + [b"\r\n"],
     [(5, None, b"error: Can't find matching app for this request:\n\n b'x'\r\n")]),
    ("the echo of what follows the first 240 takes the quotes MicroPython picks",
     reads_of(b"x" * 240 + b"it's a \\ test '" + b"x" * 82 + b"w" * 20) + [b"\r\n"],
     [(7, None, b"error: Can't find matching app for this request:\n\n b\"it's a \\\\ test '" + b"x" * 82 + b"www\"\r\n")]),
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
        for rank, data in enumerate(writes):
            if began is None:
                began = time.monotonic()
            sock.sendall(data)
            # after the last write the device has all it needs to acknowledge: it gets the
            # time of a whole answer before the ACK is called missing
            drain(pause if rank < len(writes) - 1 else max(pause, settle))
            marks.append(sum(len(data) for _, data in reads))
        if tap is not None:
            if not marks or marks[-1] < len(ACK):
                raise WireError(f"no ACK before the user was asked: {sum(len(w) for w in writes)} bytes in "
                                f"{len(writes)} writes, {sum(marks)} came back: {reads[-3:]!r}")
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
        self.session = None
        try:
            self.session = DeviceSession(target="legacy_sim", legacy_root=legacy_root,
                                         artifacts=self.scratch, log_path=out / "simulator.log")
            self.sim = self.session._backend
            self.to_the_menu()
        except BaseException:
            # the simulator is up from the first line on: it does not outlive a start that failed
            self.close()
            raise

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
        """A tap on the panel once the screen has the button: a wallet to confirm takes
        longer to show than a transaction to sign."""
        for _ in range(50):
            if any(button.get("text") == text for button in self.session.current_screen().get("buttons") or []):
                break
            time.sleep(0.1)
        self.session.click(text)

    def say(self) -> dict:
        info = dict(self.sim.identity_info or {})
        return {key: info.get(key) for key in ("code", "application", "tree", "binary")}

    def asks(self, writes: list[bytes], tap: str | None = None, **how) -> dict:
        return ask(ORACLE, writes, tap=(lambda: self.tap(tap)) if tap else None, tap_name=tap, **how)

    def close(self) -> None:
        if self.session is not None:
            self.session.close()
        shutil.rmtree(self.scratch, ignore_errors=True)


class Port:
    """The loopback of the device crate: its console on a pipe, its wire on a TCP port."""

    def __init__(self, address: tuple[str, int], real: bool = False, out: Path | None = None):
        more = [f"--usb={address[0]}:{address[1]}"] + (["--wallet=real"] if real else [])
        self.address = address
        self.out = out if out is not None else Path(tempfile.mkdtemp(prefix="usb-wire-port-"))
        self.out.mkdir(parents=True, exist_ok=True)
        self.port = None
        self.device = None
        try:
            self.port = console.LoopbackPort("regtest", more=more)
            self.port.quiet_seconds = QUIET
            self.device = journey.Device(self.port, self.out, restart=None)
            with contextlib.redirect_stdout(sys.stderr):  # the boot report is the harness's to print
                up = console.wait_for_boot(self.port, 20)
            if not up:
                raise WireError("the loopback did not come up")
            self.device.screen = self.device.command('{"cmd":"screen"}')
        except BaseException:
            # the loopback is a process from its first line on: it does not outlive a failed start
            self.close()
            raise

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
        for _ in range(50):
            if any(button.get("text") == text for button in (self.device.screen or {}).get("buttons") or []):
                break
            time.sleep(0.1)
            self.console_says()
        self.device.command(json.dumps({"cmd": "click", "text": text}))

    def say(self) -> dict:
        return self.device.control("!identity")

    def asks(self, writes: list[bytes], tap: str | None = None, **how) -> dict:
        answer = ask(self.address, writes, tap=(lambda: self.tap(tap)) if tap else None, tap_name=tap, **how)
        self.console_says()
        return answer

    def close(self) -> None:
        if self.device is not None:
            self.device.log.close()
        if self.port is not None:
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
        kept = carry_the_pins(vectors, args.vectors)
        if args.vectors:
            args.vectors.write_text(json.dumps(vectors, indent=1) + "\n", encoding="utf-8")
            print(f"wrote {args.vectors} ({len(cases)} cases, {kept} pinned difference(s) kept)")
        return 0
    finally:
        oracle.close()


def same_answer(was: dict, exchange: dict) -> bool:
    """Whether the oracle answered as it did before: the same bytes, or the same shape where
    the reply is random."""
    if was.get("shape") and exchange.get("shape"):
        return True
    return was["reply"] == exchange["reply"]


def carry_the_pins(vectors: dict, path: Path) -> int:
    """What `replay --pin` or `replay --stand-in` wrote before stays: the port's reply, and the
    issue or the word of the stand-in, for every case whose name and oracle's answers are what
    they were. Said: how many were kept."""
    if not path.is_file():
        return 0
    try:
        before = {case["name"]: case for case in json.loads(path.read_text(encoding="utf-8"))["cases"]}
    except (ValueError, KeyError, TypeError):
        return 0
    kept = 0
    for case in vectors["cases"]:
        old = before.get(case["name"])
        held = old is not None and (is_an_issue(old.get("issue")) or old.get("stand_in")) \
            and len(old["exchanges"]) == len(case["exchanges"])
        if not held:
            continue
        if not all(same_answer(was, exchange) for was, exchange in zip(old["exchanges"], case["exchanges"])):
            continue
        for was, exchange in zip(old["exchanges"], case["exchanges"]):
            if "the_port" in was:
                exchange["the_port"] = was["the_port"]
        if is_an_issue(old.get("issue")):
            case["issue"] = old["issue"]
        else:
            case["stand_in"] = old["stand_in"]
        kept += 1
    return kept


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
    for it, and an issue's number says why), `stand_in` (the same, of a difference of the
    recorded stand-in that is said and not fixed) or `new`. A case with no exchange is `same`
    when the port made none."""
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
        elif expected.get("the_port") == exchange["reply"] and is_an_issue(case.get("issue")):
            out.append("known")
        elif expected.get("the_port") == exchange["reply"] and case.get("stand_in"):
            out.append("stand_in")
        else:
            out.append("new")
    return out


AN_ISSUE = re.compile(r"#\d+")


def is_an_issue(text: object) -> bool:
    """Only an issue's number speaks for a difference of the port (`#176`)."""
    return isinstance(text, str) and AN_ISSUE.fullmatch(text) is not None


WORST = {"same": 0, "shape": 1, "stand_in": 2, "known": 3, "new": 4}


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
            why = f" ({case['issue']})" if worst == "known" else ""
            why = f" (a difference of the recorded stand-in: {case['stand_in']})" if worst == "stand_in" else why
            print(f"    {worst}{why}", flush=True)
            if (args.pin or args.stand_in) and worst not in ("same", "shape") \
                    and (not args.only or case["name"] in args.only):
                for expected, exchange in zip(case["exchanges"], got):
                    if expected["reply"] != exchange["reply"]:
                        expected["the_port"] = exchange["reply"]
                case.pop("issue", None)
                case.pop("stand_in", None)
                if args.pin:
                    case["issue"] = args.pin
                else:
                    case["stand_in"] = args.stand_in
        if args.pin or args.stand_in:
            VECTORS.write_text(json.dumps(vectors, indent=1) + "\n", encoding="utf-8")
            said = f"the cases named by --only: {sorted(args.only)}" if args.only else "every case"
            if args.pin:
                print(f"pinned in {VECTORS}: the port's replies where they differ, as {args.pin!r} ({said})")
            else:
                print(f"pinned in {VECTORS}: the port's replies where they differ ({said}), a "
                      f"difference of the recorded stand-in: {args.stand_in!r}")
        report = {"began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "identity": port.say(),
                  "cases": rows}
        (out / "port.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        count = {name: sum(row["verdict"] == name for row in rows) for name in WORST}
        print(f"{len(rows)} cases: {count['same']} the same bytes, {count['shape']} of the same shape, "
              f"{count['known']} a known difference with its issue, {count['stand_in']} a difference "
              f"of the recorded stand-in, {count['new']} a difference that is new")
        return 1 if count["new"] else 0
    finally:
        port.close()


# prove: the oracle and the port asked the same questions.


def both(oracle: Oracle, port: Port, name: str, request: bytes, tap: str | None = None) -> dict:
    """The same command, in the same writes, to both devices: what each read, and the exchanges
    made of it."""
    writes = reads_of(request)
    pause = PAUSE if len(writes) < 3 else 0.1
    sides = {"oracle": oracle.asks(writes, tap, pause=pause), "port": port.asks(writes, tap, pause=pause)}
    for side in sides.values():
        side["exchanges"] = exchanges_of(side)
    return {"name": name, "writes": [text(data) for data in writes], **sides}


def answers(side: dict) -> list[str]:
    return [exchange["reply"] for exchange in side.get("exchanges") or exchanges_of(side)]


def body(side: dict) -> bytes:
    """The answer without its ACK and its end of line."""
    reply = answers(side)[0]
    if not (reply.startswith(text(ACK)) and reply.endswith("\r\n")):
        raise WireError(f"not an answer of the wire: {reply!r}")
    return bytes_of(reply[len(ACK):-2])


def a_psbt(core: journey.Core) -> bytes:
    return (journey.a_transaction_of_the_device(core) or "").encode("ascii")


def reads_as_an_account_key(answer: bytes) -> bool:
    """Whether an answer is an account key of the test network, as the journey reads one
    (`journey.xpub_of`: 111 characters of base58, a compressed key), with the version of testnet
    in front (`tpub`, 0x043587CF on testnet and on regtest alike)."""
    try:
        journey.xpub_of(answer.decode("ascii"))
    except (journey.JourneyError, UnicodeDecodeError, ValueError):
        return False
    return answer.startswith(b"tpub")


# What the vectors of the signature are: the answers of the oracle, kept by
# rust/board/tools/legacy_answers.py record and replayed by the crates of the port.
ANSWERS = ROOT / "rust" / "wallet" / "src" / "signing" / "oracle_answers.json"

# The findings of the port that the proof held as known differences until 2026-12-11, when
# the port was brought to the oracle's bytes (docs/research/experiments/
# 2026-12-11-signature-parity): the proof demands the same bytes now, and names the finding
# where the two differ.
FINDINGS = {"high_r": "#181", "the_maps": "#182", "the_echo": "#176"}


def der(signature: str) -> int:
    """The bits of R in a DER signature as Core shows it (hex): 256 is a high R, one that the
    legacy renounces (the leading zero byte of a 33-byte integer)."""
    assert signature[0:2] == "30", "a DER sequence"
    at = 4  # past the tag of the sequence and its length
    assert signature[at:at + 2] == "02", "the integer R"
    length = int(signature[at + 2:at + 4], 16)
    return int(signature[at + 4:at + 4 + 2 * length], 16).bit_length()


def maps_of(core: journey.Core, psbt: bytes) -> list:
    """What Core reads in the first input of a PSBT (`decodepsbt`): the fields it holds."""
    return sorted(core.ask("decodepsbt", text(psbt))["inputs"][0])


def finalized(core: journey.Core, signed: bytes) -> dict:
    """Core on a signed PSBT, before anything is sent: the transaction it finalizes to, and the
    signature of every input as Core reads it from that transaction (`decoderawtransaction`),
    with the bits of its R."""
    final = core.ask("finalizepsbt", text(signed), wallet=core.wallet)
    if not final.get("complete"):
        return {"complete": False}
    transaction = core.ask("decoderawtransaction", final["hex"])
    signatures = [vin.get("txinwitness", []) or [vin.get("scriptSig", {}).get("hex", "")]
                  for vin in transaction["vin"]]
    return {"complete": True, "txid": transaction["txid"], "bytes": len(final["hex"]) // 2,
            "signatures": signatures, "r_bits": [der(stack[0]) for stack in signatures]}


def findings_of(oracle: dict, port: dict, maps: dict | None) -> dict:
    """Where two answers of a sign differ, with the finding it was: the signatures, a high R,
    or the fields of the inputs. Empty when nothing differs."""
    said = {}
    if oracle.get("signatures") != port.get("signatures"):
        said["signatures"] = True
        if oracle.get("r_bits") and port.get("r_bits") and max(oracle["r_bits"]) < 256 <= max(port["r_bits"]):
            said["finding"] = FINDINGS["high_r"]
    if maps is not None and maps["oracle"] != maps["port"]:
        said["maps"] = True
        said.setdefault("finding", FINDINGS["the_maps"])
    return said


def the_mempool_takes(core: journey.Core, signed: bytes) -> bool:
    """Core's own verdict on a signed PSBT's transaction, without sending it."""
    final = core.ask("finalizepsbt", text(signed), wallet=core.wallet)
    return bool(final.get("complete")) and bool(
        core.ask("testmempoolaccept", json.dumps([final["hex"]]), wallet="miner")[0]["allowed"])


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
    checks: dict[str, bool] = {}
    transcript: list[dict] = []
    # nothing that is started outlives the proof, whatever fails after it: each is closed as
    # soon as the next line is reached, and all of them are closed on the way out, in reverse
    with contextlib.ExitStack() as started:
        oracle = Oracle(out)
        started.callback(oracle.close)
        port = Port(address, real=True, out=out)
        started.callback(port.close)
        core = journey.Core(args.bitcoind)
        started.callback(core.stop)
        port.to_the_menu()
        report = {"began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "oracle": oracle.say(), "port": port.say(), "the_port_listens_on": list(address),
                  "core": args.bitcoind}

        def ask_both(name: str, request: bytes, tap: str | None = None, keep: bool = True) -> dict:
            row = both(oracle, port, name, request, tap)
            if keep:
                transcript.append(row)
            for side in ("oracle", "port"):
                print("\n".join(lines_of(f"{name} [{side}]", row[side])))
            print(f"    oracle: {[x[:72] for x in answers(row['oracle'])]!r}\n"
                  f"    port:   {[x[:72] for x in answers(row['port'])]!r}", flush=True)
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
            checks[f"the_xpub_reads_as_an_account_key_{path}"] = reads_as_an_account_key(a)

        # 3. a transaction of the device's account, confirmed on both: the two answers are
        #    parsed by Core, the signature of every input is the same bytes, the whole answers
        #    are the same bytes, and Core takes each to its mempool; the one transaction they
        #    make goes to a block, as the journeys do
        given = a_psbt(core)
        row = ask_both("sign, confirmed", b"sign " + given + b"\r\n", tap="Confirm")
        confirmed = row
        by_oracle, by_port = body(row["oracle"]), body(row["port"])
        checks["each_answer_is_a_psbt"] = by_oracle.startswith(b"cHNi") and by_port.startswith(b"cHNi")
        read = [finalized(core, signed) for signed in (by_oracle, by_port)]
        row["core"] = read
        row["maps"] = {"given": maps_of(core, given), "oracle": maps_of(core, by_oracle),
                       "port": maps_of(core, by_port)}
        checks["core_finalizes_each"] = all(said.get("complete") for said in read)
        if not checks["core_finalizes_each"]:
            raise WireError(f"Core did not finalize both answers: {read}")
        checks["the_signatures_of_every_input_are_equal"] = read[0]["signatures"] == read[1]["signatures"]
        checks["no_signature_has_a_high_r"] = all(max(said["r_bits"]) < 256 for said in read)
        checks["the_two_finalized_transactions_are_one"] = read[0]["txid"] == read[1]["txid"]
        row["core_mempool"] = [the_mempool_takes(core, signed) for signed in (by_oracle, by_port)]
        checks["the_mempool_takes_each"] = all(row["core_mempool"])
        to_a_block = core.judge(text(by_oracle))
        row["core_block"] = to_a_block
        checks["core_takes_the_transaction_to_a_block"] = bool(to_a_block.get("complete")) \
            and to_a_block.get("confirmations") == 1 and to_a_block.get("txid") == read[0]["txid"]
        row["the_same_bytes"] = by_oracle == by_port
        checks["the_whole_answer_is_the_same_bytes"] = row["the_same_bytes"]
        checks["the_port_leaves_out_what_the_legacy_leaves_out"] = row["maps"]["port"] == row["maps"]["oracle"]
        said = findings_of(read[0], read[1], row["maps"])
        if said:
            row["differs"] = said

        # 3b. the same twelve times over: the same signature and the same whole answer every
        #     time, and a high R on neither device
        dozen = []
        for n in range(12):
            row = ask_both(f"sign, transaction {n + 1} of 12", b"sign " + a_psbt(core) + b"\r\n", tap="Confirm",
                           keep=False)
            a, b = body(row["oracle"]), body(row["port"])
            row["core"] = [finalized(core, signed) for signed in (a, b)]
            row["same_bytes"] = row["core"][0]["signatures"] == row["core"][1]["signatures"]
            row["high_r"] = [max(said["r_bits"]) >= 256 for said in row["core"]]
            row["the_same_bytes"] = a == b
            said = findings_of(row["core"][0], row["core"][1], None)
            if said:
                row["differs"] = said
            print(f"    same signature: {row['same_bytes']}, same answer: {row['the_same_bytes']}; "
                  f"R of 256 bits: oracle {row['high_r'][0]}, port {row['high_r'][1]}", flush=True)
            dozen.append({"name": row["name"], "core": row["core"], "same_bytes": row["same_bytes"],
                          "the_same_bytes": row["the_same_bytes"], "high_r": row["high_r"],
                          **({"differs": row["differs"]} if "differs" in row else {})})
        transcript.append({"name": "sign, twelve transactions", "rows": dozen})
        report["the_same_bytes"] = {
            "of": len(dozen) + 1,
            "signatures": sum(row["same_bytes"] for row in dozen) + checks["the_signatures_of_every_input_are_equal"],
            "whole_answers": sum(row["the_same_bytes"] for row in dozen) + int(confirmed["the_same_bytes"]),
        }
        checks["core_finalizes_all_24"] = all(said.get("complete") for row in dozen for said in row["core"])
        checks["the_oracle_never_signs_a_high_r"] = not any(row["high_r"][0] for row in dozen)
        checks["the_port_never_signs_a_high_r"] = not any(row["high_r"][1] for row in dozen)
        checks["the_signatures_are_the_same_bytes_in_all"] = all(row["same_bytes"] for row in dozen)
        checks["the_whole_answers_are_the_same_bytes_in_all"] = all(row["the_same_bytes"] for row in dozen)
        report["findings"] = FINDINGS

        # 4. the same, refused on both: the line of a refusal, and no signature anywhere
        row = ask_both("sign, refused", b"sign " + a_psbt(core) + b"\r\n", tap="Cancel")
        a, b = answers(row["oracle"]), answers(row["port"])
        same("sign_refused_is_the_same_line", a, b)
        checks["sign_refused_is_the_legacy_line"] = [the_body(line) for line in a] == [text(CANCELLED)]

        # 5. random bytes: a shape on each
        row = ask_both("getrandom 16", b"getrandom 16\r\n")
        a, b = body(row["oracle"]), body(row["port"])
        checks["getrandom_is_32_hex_on_each"] = re.fullmatch(rb"[0-9a-f]{32}", a) is not None \
            and re.fullmatch(rb"[0-9a-f]{32}", b) is not None

        # 6. an unknown command, an empty line and a doubled EOL: the same bytes (#176 for the
        #    first, since the port echoes what follows the first 240 bytes of a request)
        for name, request in (("an unknown command", b"hello\r\n"), ("an empty line", b"\r\n"),
                              ("a doubled EOL", b"junk\r\n\r\ngetlabel\r\n")):
            row = ask_both(name, request)
            same(f"{name}_is_the_same_bytes", answers(row["oracle"]), answers(row["port"]))
        checks["an_unknown_command_is_the_legacy_line"] = \
            [the_body(line) for line in answers(transcript[-3]["oracle"])] == [text(UNKNOWN)]

        # 7. a request no app knows, longer than the 240 bytes the legacy reads before it
        #    answers that (src/specter.py:653, :707): both echo the hundred bytes that follow
        for name, request, echo in (
            ("a request of 400 bytes no app knows", b"y" * 240 + b"z" * 100 + b"w" * 60, b"z" * 100),
            ("a request of 241 bytes no app knows", b"x" * 241, b"x"),
        ):
            row = ask_both(name, request + b"\r\n")
            a, b = answers(row["oracle"]), answers(row["port"])
            same(f"{name}_is_the_same_bytes", a, b)
            checks[f"{name}_echoes_what_follows"] = the_body(a[0]) == \
                text(b"error: Can't find matching app for this request:\n\n b'" + echo + b"'\r\n")

        # 8. the vectors of the signature, what the oracle answered when they were made
        #    (rust/board/tools/legacy_answers.py record): the same requests to both devices,
        #    the wallets added as a host adds them. The oracle answers as it did, and the
        #    port answers the oracle's bytes, whole answers (#181, #182)
        if ANSWERS.is_file():
            vectors = json.loads(ANSWERS.read_text(encoding="utf-8"))
            added: list[str] = []
            alike = {"oracle": 0, "port": 0, "of": 0}
            kept = []
            for case in vectors["cases"]:
                for wallet in case.get("wallets", []):
                    if wallet not in added:
                        ask_both(f"addwallet {wallet.split('&')[0]}", wallet.encode("ascii") + b"\r\n",
                                 tap="Confirm", keep=False)
                        added.append(wallet)
                row = ask_both(case["name"], b"sign " + case["request"].encode("ascii") + b"\r\n",
                               tap="Confirm", keep=False)
                a, b = body(row["oracle"]), body(row["port"])
                wanted = case["oracle"].encode("ascii")
                alike["of"] += 1
                alike["oracle"] += a == wanted
                alike["port"] += b == wanted
                kept.append({"name": case["name"], "oracle": text(a), "port": text(b),
                             "the_oracle_as_recorded": a == wanted, "the_port_as_recorded": b == wanted})
                print(f"    as recorded: oracle {a == wanted}, port {b == wanted}", flush=True)
            transcript.append({"name": "the vectors of the oracle on both devices", "alike": alike, "cases": kept})
            checks["the_oracle_answers_the_vectors_again"] = alike["oracle"] == alike["of"]
            checks["the_port_answers_the_vectors_byte_for_byte"] = alike["port"] == alike["of"]

        report["checks"] = checks
        report["transcript"] = transcript
        (out / "proof.json").write_text(
            json.dumps(report, indent=1, default=lambda thing: text(thing) if isinstance(thing, bytes) else repr(thing))
            + "\n", encoding="utf-8")
        for key, value in checks.items():
            print(f"{'ok  ' if value else 'FAIL'} {key}")
        return 0 if all(checks.values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("what", choices=("record", "replay", "prove"))
    parser.add_argument("--out", type=Path, required=True, help="where the transcripts go")
    parser.add_argument("--vectors", type=Path, default=VECTORS,
                        help="record: the file the vectors are written to")
    held = parser.add_mutually_exclusive_group()
    held.add_argument("--pin", metavar="ISSUE", type=an_issue,
                      help="replay: write the port's replies into the vectors where they differ, "
                           "as a known difference of that issue (#NNN)")
    held.add_argument("--stand-in", metavar="TEXT",
                      help="replay: the same, for a difference of the recorded stand-in that is said "
                           "and not fixed; needs --only, and names why in TEXT")
    parser.add_argument("--only", action="append", default=[], metavar="CASE",
                        help="replay --pin or --stand-in: hold these cases alone")
    parser.add_argument("--port", type=int, default=BESIDE_THE_ORACLE,
                        help="prove: where the port listens beside the oracle")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    args = parser.parse_args()
    if args.stand_in is not None and not args.only:
        parser.error("--stand-in names its cases with --only: a difference of the stand-in is held case by case")
    return {"record": record, "replay": replay, "prove": prove}[args.what](args)


def an_issue(text: str) -> str:
    """An issue's number, or argparse's refusal: no other text speaks for a difference."""
    if not is_an_issue(text):
        raise argparse.ArgumentTypeError(f"an issue's number, #NNN, not {text!r}")
    return text


if __name__ == "__main__":
    sys.exit(main())
