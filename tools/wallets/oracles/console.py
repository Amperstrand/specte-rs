#!/usr/bin/env python3
"""The console server of an oracle: the wallet-independent half of the console protocol
(WALLET-BEHAVIOR-08, leg 2: `ORACLE-PROTOCOL.md`).

An oracle is the real upstream application, at its pin, run headlessly and deterministically
as a process that speaks the console of `specte-device`'s loopback
(`rust/board/device/src/session/protocol.rs`): what drives the Rust device drives the
upstream the same way. This module holds everything that is not the wallet: the argv, the
reader of stdin, the validation of the commands against the table of the protocol, the
`ack` with its `seq`, the discipline of stdout, and the endings. The wallet is an ADAPTER:

    <oracle> <network> --frontend=<wallet> [<options of the wallet>]

with the options of every oracle:

    --out <dir> --name <journey>   write the story-shaped recording at exit

THE ADAPTER (a duck-typed object; `krux_oracle.py` is the first one, the tests' `Fake` another)

    frontend: str               the name of the wallet, as `--frontend` names it
    start() -> None             start the upstream; returns at once
    apply(cmd: dict) -> None    hand over a command of the table (validated); returns at
                                once: its answer comes as events
    poll_event() -> dict|None   the next event, at once, or None when there is none yet:
         {"event": "state",  "screen": {the screen object}}   the upstream waits for input
         {"event": "refused", "error": "…"}                   the command was not taken: the
                                                                upstream still waits where it did
         {"event": "end", "how": "finished"|"died", "error": str|None, "screen": {…}|None}
                                                                the upstream's run is over
    close(code: int) -> None    stop the threads, write what is to write; the process exits
                                with `code` after it

The events come in this order: a `state` first (the first screen); then, for every command
handed over, either one `refused`, or one `state`, or one `end`. Nothing else writes on the
protocol stream: the module redirects `sys.stdout` and file descriptor 1 to stderr, and
writes the protocol through a duplicate of the original descriptor 1.

The lines of stdin: one JSON object a line; a blank line is ignored; a line that is not
JSON is answered `{"event":"ack","ok":false,"error":"bad command: …"}`; a command out of
the table, `"unknown command"`; a command of the table with a missing or ill-typed field,
`"bad command: …"`; EOF exits 0 at once. `seq` starts at 1 and counts the commands
answered (a bad line is a command answered).
"""

import argparse
import importlib
import json
import os
import select
import sys
import time

NETWORKS = ("main", "testnet", "regtest")

# the table of the protocol: a command and the fields it takes (name, type)
TABLE = {
    "button": (("value", str),),
    "key": (("value", str),),
    "click": (("text", str),),
    "tap": (("x", int), ("y", int)),
    "type": (("value", str),),
    # the console of the Specter model names the keyboard `text` (`Action("text", …)`): the
    # same command, so that one engine drives both
    "text": (("value", str),),
    "mnemonic": (("value", str),),
    "pin": (("value", str),),
    "digits": (("value", str),),
    "screen": (),
    "qr": (("frame", str),),
    "scan": (("frame", str),),
}

BAD = "bad command: "
UNKNOWN = "unknown command"


def validate(cmd):
    """(kind, problem) of a parsed line: `kind` is None for a line that is no command
    object; `problem` is None for a command the adapter takes."""
    if not isinstance(cmd, dict):
        return None, BAD + "not an object"
    kind = cmd.get("cmd")
    if not isinstance(kind, str):
        return None, BAD + "no cmd"
    if kind not in TABLE:
        return kind, UNKNOWN
    for name, typ in TABLE[kind]:
        if name not in cmd:
            return kind, "%s%s takes a %s" % (BAD, kind, name)
        value = cmd[name]
        if isinstance(value, bool) or not isinstance(value, typ):
            return kind, "%sthe %s of %s is no %s" % (BAD, name, kind, typ.__name__)
    return kind, None


class Protocol:
    """The writer of the protocol lines: one JSON object a line, flushed, and the `seq`."""

    def __init__(self, out):
        self.out = out
        self.seq = 0

    def emit(self, obj):
        self.out.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.out.flush()

    def screen(self, screen, seq):
        """A screen object as the protocol says it: the object the adapter built, with
        `event` and the `seq` of the command it answers (0 for the first)."""
        self.emit({"event": "screen", **screen, "seq": seq})


    def ack(self, cmd, ok, error=None):
        """`{"event":"ack","cmd":<cmd>,"ok":…,"error":null|"…","seq":N}` for the command
        counted last."""
        self.emit({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": self.seq})


class Lines:
    """The lines of a file descriptor (stdin), as they come: `ready(timeout)` says whether
    a line can be read without waiting, `readline()` gives the next line (without its
    newline) or None at the end; `closed()` says whether the end came. A line still being
    written is left in the descriptor until it is whole."""

    def __init__(self, fd):
        self.fd = fd
        self.buf = b""
        self.eof = False

    def _pull(self, wait):
        """Reads what is there (waiting up to `wait` s); False at the end."""
        try:
            there, _, _ = select.select([self.fd], [], [], wait)
        except (OSError, ValueError):
            self.eof = True
            return False
        if not there:
            return True
        try:
            chunk = os.read(self.fd, 65536)
        except OSError:
            chunk = b""
        if not chunk:
            self.eof = True
            return False
        self.buf += chunk
        return True

    def closed(self):
        """Whether the end of the input came (every line was read)."""
        return self.eof and not self.buf

    def ready(self, timeout):
        """Whether a whole line can be read now (waiting up to `timeout` s for one)."""
        if b"\n" in self.buf or self.eof:
            return bool(self.buf)
        came = self._pull(timeout)
        if came and b"\n" not in self.buf:
            self._pull(0)  # a last line without its newline, then the end: seen at once
        return b"\n" in self.buf or (self.eof and bool(self.buf))

    def readline(self):
        """The next line, without its newline; None when there is none to read."""
        if not self.ready(0):
            return None
        line, _, self.buf = self.buf.partition(b"\n")
        return line.decode("utf-8", "replace")


def say(text, limit=160):
    """A line of stdin as an error says it: one line, bounded."""
    return " ".join(text.split())[:limit]


def serve(adapter, proto, lines):
    """The loop of the protocol over one adapter: the first screen, then a command a line,
    each answered by zero or more `screen` objects and one `ack`. Returns the exit code:
    0 when the upstream ended its run or stdin closed, 1 when the application died. The
    adapter is closed (`close(code)`) before it returns: the caller has nothing more to do."""
    adapter.start()
    proto.seq = 0
    state = {"current": None, "pending": None, "code": None, "shown": False}

    def ended(how, error, screen):
        pending = state["pending"]
        if pending is not None:
            if how == "finished":
                # what was drawn after the last input, then the answer of the command that
                # ended the run
                proto.screen(screen, pending[1])
                proto.ack(pending[0], True)
                state["code"] = 0
            else:
                proto.emit({"event": "error", "where": "app", "error": error})
                proto.ack(pending[0], False, "the application ended: " + error)
                state["code"] = 1
        else:
            # the run ended with no command to answer: the last screen is said, and the
            # console closes (the reader sees the end of its stream)
            if how == "finished":
                proto.screen(screen, proto.seq)
                state["code"] = 0
            else:
                proto.emit({"event": "error", "where": "app", "error": error})
                state["code"] = 1
        state["shown"] = True
        state["pending"] = None

    def on_event(ev):
        kind = ev["event"]
        if kind == "state" and ev.get("quiet"):
            # the screen changed since the one shown (a command refused half-way): it is
            # the current one, and nothing is written
            if state["pending"] is None:
                state["current"] = ev["screen"]
            return
        if kind == "state":
            screen = ev["screen"]
            pending = state["pending"]
            state["current"] = screen
            if pending is not None:
                proto.screen(screen, pending[1])
                proto.ack(pending[0], True)
                state["pending"] = None
            else:
                # the first screen (a state nobody asked for is shown the same way)
                proto.screen(screen, proto.seq)
                state["shown"] = True
        elif kind == "refused":
            pending = state["pending"]
            if pending is not None:
                proto.ack(pending[0], False, ev.get("error") or "refused")
                state["pending"] = None
        elif kind == "end":
            ended(ev.get("how", "finished"), ev.get("error"), ev.get("screen") or {})

    def on_line(line):
        text = line.strip()
        if not text:
            return  # a blank line is ignored
        try:
            cmd = json.loads(text)
        except ValueError:
            cmd = None
        if cmd is None:
            proto.seq += 1
            proto.ack(None, False, BAD + say(text))
            return
        kind, problem = validate(cmd)
        proto.seq += 1
        if problem is not None:
            proto.ack(kind, False, problem)
            return
        if kind == "screen":
            current = state["current"]
            if current is None:
                proto.ack(kind, False, "no screen: the application is not up")
            else:
                proto.screen(current, proto.seq)
                proto.ack(kind, True)
            return
        state["pending"] = (kind, proto.seq)
        adapter.apply(cmd)

    try:
        while state["code"] is None:
            ev = adapter.poll_event()
            if ev is not None:
                on_event(ev)
                continue
            if not state["shown"]:
                # the first screen is the first line: nothing is read before the upstream
                # came to its first state (a command that waits already is taken there)
                time.sleep(0.002)
                continue
            if state["pending"] is not None:
                # one command at a time: while the upstream takes it, nothing is read but
                # the end of the input
                if lines.closed():
                    state["code"] = 0
                else:
                    time.sleep(0.002)
                continue
            if not lines.ready(0.05):
                if lines.closed():
                    state["code"] = 0  # EOF: exit 0 at once
                continue
            line = lines.readline()
            if line is None:
                state["code"] = 0  # EOF: exit 0 at once
                continue
            on_line(line)
    finally:
        # the adapter stops its threads and writes what is to write: the process exits
        # with the code after it
        adapter.close(state["code"] if state["code"] is not None else 0)
    return state["code"]


class Parser(argparse.ArgumentParser):
    """An argument parser that refuses with ONE line on stderr and exit 2 (no usage)."""

    def error(self, message):
        self.exit(2, "error: %s\n" % message)


def main(argv=None):
    """The entry point of every oracle: `<network> --frontend=<wallet> [options]`."""
    argv = list(sys.argv[1:] if argv is None else argv)
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    parser = Parser(prog="oracle", description="an oracle on the console protocol of specte-device")
    parser.add_argument("network", nargs="?", default="regtest", help="main, testnet or regtest (the wallet says what it does with it)")
    parser.add_argument("--frontend", required=True, help="the wallet (krux, seedsigner, specter-diy)")
    parser.add_argument("--out", default=None, help="a directory for the story-shaped recording written at exit")
    parser.add_argument("--name", default=None, help="the name of the journey in that recording")
    common, _ = parser.parse_known_args(argv)
    if common.network not in NETWORKS:
        parser.error("unknown network %s (main, testnet, regtest)" % common.network)
    wallet = common.frontend
    try:
        module = importlib.import_module(wallet.replace("-", "_") + "_oracle")
    except ImportError:
        parser.error("no oracle for the frontend %s" % wallet)
    module.add_arguments(parser)
    args = parser.parse_args(argv)
    adapter = module.build(args)

    if os.environ.get("ORACLE_DEBUG"):
        # a stuck oracle says where every thread is, on stderr, every N seconds
        import faulthandler

        faulthandler.dump_traceback_later(max(int(os.environ["ORACLE_DEBUG"]), 1), repeat=True, file=sys.stderr)
    # stdout carries ONLY the protocol: a duplicate of descriptor 1 is the protocol
    # stream; everything else (the banner of pygame, the prints of the upstream, the
    # tracebacks, the warnings) goes to stderr, `sys.stdout` included
    out = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr
    os.dup2(2, 1)
    code = 2
    try:
        code = serve(adapter, Protocol(out), Lines(0))
    except KeyboardInterrupt:
        code = 130
    except BrokenPipeError:
        code = 0
    out.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
