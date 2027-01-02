#!/usr/bin/env python3
"""The console server of the oracles (``tools/wallets/oracles/console.py``) on a FAKE adapter:
no upstream, no display, no network. What is checked: the first screen, the numbering of
``seq``, every command of the table (and the unknown and the ill-formed ones), blank lines,
EOF, the two endings, ``screen``, a refusal, and that nothing but protocol lines is written.

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_oracle_console.py

In the gate this file joins ``tools_tests`` of ``tools/gate.sh`` (the list of the fast tests
of the tools, run as ``.venv/bin/python <file> -v``): it needs the interpreter of the
repository and nothing else.
"""
import contextlib
import io
import json
import os
import queue
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "wallets" / "oracles"))
import console  # noqa: E402


class Fake:
    """A fake upstream behind the adapter interface of ``console``: it comes to a first
    screen, and answers every command by the reaction its script has for it (a new state
    by default, with the command in it)."""

    frontend = "fake"

    def __init__(self, reactions=None, first=True):
        self.reactions = reactions or {}
        self.events = queue.Queue()
        self.applied = []
        self.started = 0
        self.closed_with = None
        if first:
            self.events.put({"event": "state", "screen": {"state": "fake.first"}})

    def start(self):
        self.started += 1

    def apply(self, cmd):
        self.applied.append(cmd)
        reaction = self.reactions.get(cmd.get("cmd"), ("state", None))
        if reaction[0] == "state":
            self.events.put({"event": "state", "screen": {"state": "fake.after", "cmd": cmd}})
        elif reaction[0] == "refused":
            self.events.put({"event": "refused", "error": reaction[1]})
        elif reaction[0] == "quiet":
            # a refusal half-way, then the screen changed: said without being shown
            self.events.put({"event": "refused", "error": reaction[1]})
            self.events.put({"event": "state", "screen": {"state": "fake.changed"}, "quiet": True})
        elif reaction[0] == "end":
            self.events.put({"event": "end", "how": reaction[1], "error": reaction[2], "screen": {"state": "fake.last"}})
        elif reaction[0] == "die":
            self.events.put({"event": "end", "how": "died", "error": reaction[1], "screen": None})
        elif reaction[0] == "nothing":
            pass

    def poll_event(self):
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def close(self, code):
        self.closed_with = code


class Feeder:
    """The lines of stdin, as ``console.Lines`` gives them: whole lines, then the end."""

    def __init__(self, lines):
        self.lines = list(lines)

    def ready(self, timeout):
        return bool(self.lines)

    def readline(self):
        return self.lines.pop(0) if self.lines else None

    def closed(self):
        return not self.lines


def serve(fake, lines):
    """The protocol stream of a session, as the objects written."""
    out = io.StringIO()
    began = time.monotonic()
    code = console.serve(fake, console.Protocol(out), Feeder(lines))
    assert time.monotonic() - began < 20, "the console did not come to its end"
    return code, [json.loads(line) for line in out.getvalue().splitlines()], out.getvalue()


def line(cmd):
    return json.dumps(cmd)


class Table(unittest.TestCase):
    """The validation of the commands against the table of the protocol."""

    def test_every_command_of_the_table_is_taken_well_formed(self):
        good = {
            "button": {"value": "PRESS"}, "key": {"value": "KEY1"}, "click": {"text": "Yes"},
            "tap": {"x": 10, "y": 20}, "type": {"value": "abc"}, "text": {"value": "abc"},
            "mnemonic": {"value": "abandon abandon"}, "pin": {"value": "1234"}, "digits": {"value": "12"},
            "screen": {}, "qr": {"frame": "a code"}, "scan": {"frame": "a code"},
        }
        self.assertEqual(sorted(good), sorted(console.TABLE))
        for kind, fields in good.items():
            self.assertEqual(console.validate({"cmd": kind, **fields}), (kind, None), kind)

    def test_unknown_command(self):
        self.assertEqual(console.validate({"cmd": "poke"}), ("poke", "unknown command"))
        self.assertEqual(console.validate({"cmd": "buttons", "value": "PRESS"}), ("buttons", "unknown command"))

    def test_ill_formed(self):
        for cmd in [[], "x", 5, None, {}, {"cmd": 5}]:
            kind, problem = console.validate(cmd)
            self.assertIsNone(kind)
            self.assertTrue(problem.startswith("bad command: "), cmd)
        for cmd in [{"cmd": "button"}, {"cmd": "button", "value": 5}, {"cmd": "button", "value": None},
                    {"cmd": "tap", "x": 1}, {"cmd": "tap", "x": "1", "y": 2}, {"cmd": "tap", "x": True, "y": 2},
                    {"cmd": "tap", "x": 1.5, "y": 2}, {"cmd": "click", "text": ["a"]}, {"cmd": "scan", "frame": 3}]:
            kind, problem = console.validate(cmd)
            self.assertEqual(kind, cmd["cmd"])
            self.assertTrue(problem.startswith("bad command: "), cmd)


class Session(unittest.TestCase):
    def test_the_first_screen_then_a_screen_and_an_ack_a_command(self):
        fake = Fake()
        code, events, raw = serve(fake, [line({"cmd": "button", "value": "PRESS"}), line({"cmd": "key", "value": "KEY1"})])
        self.assertEqual(code, 0)
        kinds = [(e["event"], e.get("seq")) for e in events]
        self.assertEqual(kinds, [("screen", 0), ("screen", 1), ("ack", 1), ("screen", 2), ("ack", 2)])
        self.assertEqual(events[0]["state"], "fake.first")
        self.assertEqual(events[0]["event"], "screen")
        self.assertEqual([e["ok"] for e in events if e["event"] == "ack"], [True, True])
        self.assertEqual([c["value"] for c in fake.applied], ["PRESS", "KEY1"])
        self.assertEqual(fake.started, 1)
        self.assertEqual(fake.closed_with, 0)
        # one JSON object a line, nothing else
        self.assertTrue(all(raw_line.startswith("{") and raw_line.endswith("}") for raw_line in raw.splitlines()))

    def test_the_ack_has_the_shape_of_the_protocol(self):
        fake = Fake()
        _, events, _ = serve(fake, [line({"cmd": "button", "value": "PRESS"}), "not json", line({"cmd": "poke"})])
        acks = [e for e in events if e["event"] == "ack"]
        for ack in acks:
            self.assertEqual(sorted(ack), ["cmd", "error", "event", "ok", "seq"])
        self.assertEqual(acks[0], {"event": "ack", "cmd": "button", "ok": True, "error": None, "seq": 1})
        self.assertEqual(acks[1], {"event": "ack", "cmd": None, "ok": False, "error": "bad command: not json", "seq": 2})
        self.assertEqual(acks[2], {"event": "ack", "cmd": "poke", "ok": False, "error": "unknown command", "seq": 3})
        self.assertEqual([c["cmd"] for c in fake.applied], ["button"])  # the others never reach the upstream

    def test_every_command_of_the_table_reaches_the_adapter(self):
        commands = [
            {"cmd": "button", "value": "PRESS"}, {"cmd": "key", "value": "KEY1"}, {"cmd": "click", "text": "Yes"},
            {"cmd": "tap", "x": 10, "y": 20}, {"cmd": "type", "value": "abc"}, {"cmd": "text", "value": "abc"},
            {"cmd": "mnemonic", "value": "abandon abandon"}, {"cmd": "pin", "value": "1234"}, {"cmd": "digits", "value": "12"},
            {"cmd": "qr", "frame": "a code"}, {"cmd": "scan", "frame": "a code"},
        ]
        fake = Fake()
        code, events, _ = serve(fake, [line(cmd) for cmd in commands])
        self.assertEqual(code, 0)
        self.assertEqual(fake.applied, commands)
        acks = [e for e in events if e["event"] == "ack"]
        self.assertEqual([a["seq"] for a in acks], list(range(1, len(commands) + 1)))
        self.assertTrue(all(a["ok"] for a in acks))
        # an accepted command is always answered with a screen before its ack
        positions = [(i, e["event"]) for i, e in enumerate(events)]
        for n, (i, kind) in enumerate(positions):
            if kind == "ack" and events[i]["ok"]:
                self.assertEqual(positions[i - 1][1], "screen", "before ack %d" % events[i]["seq"])

    def test_nothing_is_read_before_the_first_screen(self):
        # a command already waiting on stdin is taken at the FIRST state, after its screen
        class Late(Fake):
            calls = 0

            def poll_event(self):
                self.calls += 1
                return super().poll_event() if self.calls >= 4 else None

        late = Late()
        self.addCleanup(setattr, Late, "calls", 0)
        code, events, _ = serve(late, [line({"cmd": "button", "value": "PRESS"}), line({"cmd": "screen"})])
        self.assertEqual(code, 0)
        self.assertEqual([(e["event"], e["seq"], e.get("state")) for e in events],
                         [("screen", 0, "fake.first"), ("screen", 1, "fake.after"), ("ack", 1, None),
                          ("screen", 2, "fake.after"), ("ack", 2, None)])

    def test_blank_lines_are_ignored(self):
        fake = Fake()
        code, events, _ = serve(fake, ["", "   ", line({"cmd": "button", "value": "PRESS"}), "", "\t"])
        self.assertEqual(code, 0)
        self.assertEqual(len([e for e in events if e["event"] == "ack"]), 1)
        self.assertEqual(events[-1]["seq"], 1)

    def test_bad_lines_are_answered_and_counted(self):
        fake = Fake()
        code, events, _ = serve(fake, ["garbage", json.dumps(["a", "list"]), json.dumps({"cmd": "tap", "x": "1", "y": 2}),
                                       json.dumps({"cmd": "click"}), line({"cmd": "button", "value": "PRESS"})])
        acks = [e for e in events if e["event"] == "ack"]
        self.assertEqual([a["seq"] for a in acks], [1, 2, 3, 4, 5])
        self.assertEqual([a["ok"] for a in acks], [False, False, False, False, True])
        self.assertEqual(acks[0]["error"], "bad command: garbage")
        self.assertEqual(acks[1]["error"], "bad command: not an object")
        self.assertTrue(acks[2]["error"].startswith("bad command: the x of tap"))
        self.assertEqual(acks[3]["error"], "bad command: click takes a text")
        # a refused line writes no screen
        screens = [e for e in events if e["event"] == "screen"]
        self.assertEqual(len(screens), 2)  # the first, and the one of the button
        # a long, multi-line garbage is said in one bounded line
        code, events, _ = serve(Fake(), ["x" * 500 + "\n" + "y" * 10])
        self.assertLessEqual(len(events[-1]["error"]), len("bad command: ") + 160)

    def test_screen_gives_the_current_state_again(self):
        fake = Fake()
        code, events, _ = serve(fake, [line({"cmd": "screen"}), line({"cmd": "button", "value": "PRESS"}), line({"cmd": "screen"})])
        screens = [e for e in events if e["event"] == "screen"]
        self.assertEqual([s["state"] for s in screens], ["fake.first", "fake.first", "fake.after", "fake.after"])
        self.assertEqual([s["seq"] for s in screens], [0, 1, 2, 3])
        acks = [e for e in events if e["event"] == "ack"]
        self.assertEqual([a["cmd"] for a in acks], ["screen", "button", "screen"])
        self.assertTrue(all(a["ok"] for a in acks))
        self.assertEqual([c["cmd"] for c in fake.applied], ["button"])  # `screen` is the console's own

    def test_a_refusal_is_one_ack_without_a_screen_and_the_new_screen_is_kept(self):
        fake = Fake(reactions={"mnemonic": ("quiet", "mnemonic: the upstream showed its error page: boom")})
        code, events, _ = serve(fake, [line({"cmd": "mnemonic", "value": "x"}), line({"cmd": "screen"})])
        self.assertEqual(code, 0)
        self.assertEqual([(e["event"], e.get("seq")) for e in events],
                         [("screen", 0), ("ack", 1), ("screen", 2), ("ack", 2)])
        self.assertEqual(events[1]["error"], "mnemonic: the upstream showed its error page: boom")
        self.assertFalse(events[1]["ok"])
        self.assertEqual(events[2]["state"], "fake.changed")  # what the upstream shows now

    def test_eof_exits_zero_at_once(self):
        fake = Fake()
        code, events, _ = serve(fake, [])
        self.assertEqual(code, 0)
        self.assertEqual([e["event"] for e in events], ["screen"])
        self.assertEqual(fake.closed_with, 0)
        fake = Fake()
        code, events, _ = serve(fake, [line({"cmd": "button", "value": "PRESS"})])
        self.assertEqual(code, 0)
        self.assertEqual(fake.closed_with, 0)

    def test_the_upstream_finished_is_the_end(self):
        fake = Fake(reactions={"button": ("end", "finished", None)})
        code, events, _ = serve(fake, [line({"cmd": "button", "value": "PRESS"}), line({"cmd": "button", "value": "PRESS"})])
        self.assertEqual(code, 0)
        self.assertEqual([(e["event"], e.get("seq")) for e in events], [("screen", 0), ("screen", 1), ("ack", 1)])
        self.assertEqual(events[1], {"event": "screen", "state": "fake.last", "seq": 1})  # what was drawn after the last input
        self.assertTrue(events[2]["ok"])
        self.assertEqual(len(fake.applied), 1)  # the second line was never read: the oracle exits
        self.assertEqual(fake.closed_with, 0)

    def test_the_application_died_is_the_end(self):
        fake = Fake(reactions={"button": ("die", "ValueError: nope")})
        code, events, _ = serve(fake, [line({"cmd": "button", "value": "PRESS"})])
        self.assertEqual(code, 1)
        self.assertEqual([e["event"] for e in events], ["screen", "error", "ack"])
        self.assertEqual(events[1], {"event": "error", "where": "app", "error": "ValueError: nope"})
        self.assertEqual(events[2]["ok"], False)
        self.assertEqual(events[2]["error"], "the application ended: ValueError: nope")
        self.assertEqual(events[2]["seq"], 1)
        self.assertEqual(fake.closed_with, 1)

    def test_the_run_ends_with_no_command_pending(self):
        # a state nobody asked for, then the end while the console waits for stdin
        fake = Fake(first=False)
        fake.events.put({"event": "end", "how": "finished", "error": None, "screen": {"state": "fake.last"}})
        code, events, _ = serve(fake, [])
        self.assertEqual(code, 0)
        self.assertEqual([e["event"] for e in events], ["screen"])
        fake = Fake(first=False)
        fake.events.put({"event": "end", "how": "died", "error": "TypeError: x", "screen": None})
        code, events, _ = serve(fake, [])
        self.assertEqual(code, 1)
        self.assertEqual([e["event"] for e in events], ["error"])

    def test_only_protocol_objects_are_written(self):
        fake = Fake()
        code, events, raw = serve(fake, [line({"cmd": "button", "value": "PRESS"}), "junk", line({"cmd": "poke"}), line({"cmd": "screen"})])
        self.assertEqual(code, 0)
        for parsed, raw_line in zip(events, raw.splitlines()):
            self.assertIn(parsed["event"], ("screen", "ack", "error"))
            self.assertEqual(json.loads(raw_line), parsed)
        self.assertEqual(raw.count("\n"), len(events))
        self.assertNotIn("fake", "".join(e.get("error") or "" for e in events))


class Reader(unittest.TestCase):
    """``console.Lines`` on a real pipe: the lines as they come, in pieces, then the end."""

    def test_whole_lines_from_pieces_then_the_end(self):
        read_end, write_end = os.pipe()
        lines = console.Lines(read_end)
        self.assertFalse(lines.ready(0))
        os.write(write_end, b'{"cmd":"scr')
        self.assertFalse(lines.ready(0.05))
        os.write(write_end, b'een"}\n\n{"cmd":"button","value":"A"}\n{"cmd":')
        self.assertTrue(lines.ready(0.1))
        self.assertEqual(lines.readline(), '{"cmd":"screen"}')
        self.assertEqual(lines.readline(), "")
        self.assertEqual(lines.readline(), '{"cmd":"button","value":"A"}')
        self.assertFalse(lines.closed())
        os.write(write_end, b'"tap","x":1,"y":2}')  # the last line, without its newline
        os.close(write_end)
        self.assertTrue(lines.ready(0.5))
        self.assertEqual(lines.readline(), '{"cmd":"tap","x":1,"y":2}')
        self.assertTrue(lines.closed())
        self.assertFalse(lines.ready(0))
        self.assertIsNone(lines.readline())
        os.close(read_end)


class Arguments(unittest.TestCase):
    """The parser refuses with one line and exit 2."""

    def test_one_line_and_two(self):
        parser = console.Parser(prog="oracle")
        parser.add_argument("--frontend", required=True)
        out = io.StringIO()
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(out):
            parser.parse_args(["regtest"])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(out.getvalue().count("\n"), 1)
        self.assertTrue(out.getvalue().startswith("error: "))


if __name__ == "__main__":
    unittest.main()
