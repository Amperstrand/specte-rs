#!/usr/bin/env python3
"""The console of a board over a socket of this host: what the reader of BoardConsole hands over,
and when.

  .venv/bin/python tools/test_serial_board.py

A server of this file answers the lines it is sent as the console of a board does: one JSON line
for one, sent whole or in pieces; several in one write; one longer than a read of the port; two
megabytes at once. No board and no simulator is needed: the console is `socket://127.0.0.1:<port>`.
"""
from __future__ import annotations

import contextlib
import queue
import socketserver
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from specter_harness.serial_board import BoardConsole, SerialBoard  # noqa: E402


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), None)
        self.reply = lambda line: []

    def finish_request(self, request, client_address):
        """One line read, pieces written: each is (seconds to wait first, bytes)."""
        file = request.makefile("rb")
        try:
            for line in file:
                for wait, piece in self.reply(line.rstrip(b"\n")):
                    if wait:
                        time.sleep(wait)
                    request.sendall(piece)
        except OSError:
            pass  # the console was closed under the server
        finally:
            file.close()
            request.close()


@contextlib.contextmanager
def console(reply):
    """A console of a board whose answers `reply(line)` gives, on a port of this host."""
    server = Server()
    server.reply = reply
    serving = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05},
                               daemon=True)
    serving.start()
    gui = BoardConsole(f"socket://127.0.0.1:{server.server_address[1]}")
    try:
        yield gui
    finally:
        gui.close()
        server.shutdown()
        server.server_close()
        serving.join(5)


def answered(*pieces: bytes):
    return lambda line: [(0, piece) for piece in pieces]


def line_of(gui: BoardConsole) -> bytes:
    return gui.lines.get(timeout=5.0)


def event_of(gui: BoardConsole) -> dict:
    return gui.events.get(timeout=5.0)


def nothing_comes(gui: BoardConsole) -> bool:
    """Whether nothing more is handed over in the time one read of the port took before."""
    with contextlib.suppress(queue.Empty):
        gui.lines.get(timeout=0.6)
        return False
    return True


class AnAnswerCostsWhatTheDeviceCosts(unittest.TestCase):
    def test_an_answer_is_in_hand_before_a_fifth_of_a_second(self):
        with console(answered(b'{"seq":1,"screen":"home"}\n')) as gui:
            began = time.monotonic()
            gui.send_line('{"cmd":"tap","at":0}')
            self.assertEqual(event_of(gui)["screen"], "home")
            self.assertLess(time.monotonic() - began, 0.2)

    def test_a_hundred_answers_take_less_than_three_seconds(self):
        with console(answered(b'{"seq":1,"screen":"home"}\n')) as gui:
            began = time.monotonic()
            for _ in range(100):
                gui.send_line('{"cmd":"tap","at":0}')
                event_of(gui)
        self.assertLess(time.monotonic() - began, 3.0)

    def test_two_megabytes_in_lines_of_two_kilobytes_are_in_hand_in_under_a_second(self):
        line = b'{"event":"fb","part":1,"data":"' + b"A" * 2014 + b'"}\n'
        self.assertEqual(len(line), 2048)
        with console(answered(line * 1000)) as gui:
            gui.send_line("!fb")
            began = time.monotonic()
            for _ in range(1000):
                event_of(gui)
        self.assertLess(time.monotonic() - began, 1.0)


class WhatTheReaderHandsOver(unittest.TestCase):
    def test_a_line_sent_in_pieces_is_one_line(self):
        text = b'{"seq":1,"screen":"sent in two pieces"}'
        with console(lambda line: [(0.02, text[:9]), (0.02, text[9:] + b"\n")]) as gui:
            gui.send_line("go")
            self.assertEqual(line_of(gui), text)
            self.assertTrue(nothing_comes(gui))

    def test_a_line_that_comes_byte_by_byte_is_one_line(self):
        text = b'{"seq":1,"screen":"sent as on a slow line"}'
        with console(lambda line: [(0, bytes([byte])) for byte in text + b"\n"]) as gui:
            gui.send_line("go")
            self.assertEqual(line_of(gui), text)
            self.assertEqual(event_of(gui)["screen"], "sent as on a slow line")
            self.assertTrue(nothing_comes(gui))

    def test_lines_sent_in_one_write_are_one_line_each(self):
        with console(answered(b'{"seq":1}\n{"seq":2}\n{"seq":3}\n')) as gui:
            gui.send_line("go")
            self.assertEqual([event_of(gui)["seq"] for _ in range(3)], [1, 2, 3])
            self.assertEqual([line_of(gui) for _ in range(3)],
                             [b'{"seq":1}', b'{"seq":2}', b'{"seq":3}'])
            self.assertTrue(nothing_comes(gui))

    def test_a_line_longer_than_a_read_of_the_port_is_whole(self):
        text = "x" * 20000
        whole = f'{{"seq":1,"text":"{text}"}}'.encode()
        with console(answered(whole + b"\n")) as gui:
            gui.send_line("go")
            self.assertEqual(event_of(gui)["text"], text)
            self.assertEqual(line_of(gui), whole)

    def test_a_part_of_the_framebuffer_goes_to_the_events_and_to_no_log(self):
        with console(answered(b'{"event":"fb","part":1,"data":"QUJD"}\n')) as gui:
            gui.send_line("!fb")
            self.assertEqual(event_of(gui)["part"], 1)
            self.assertTrue(nothing_comes(gui))
            self.assertEqual(gui.raw_log, [])

    def test_a_line_that_is_not_json_is_an_event_of_the_console(self):
        with console(answered(b"booting the board\n")) as gui:
            gui.send_line("!status")
            self.assertEqual(event_of(gui), {"event": "console", "text": "booting the board"})

    def test_a_line_that_is_bad_json_is_a_protocol_error(self):
        with console(answered(b'{"seq":\n')) as gui:
            gui.send_line("!status")
            self.assertEqual(event_of(gui), {"event": "protocol_error", "raw": '{"seq":'})

    def test_numbers_that_start_again_are_numbered_on(self):
        answers = iter([b'{"seq":1}\n', b'{"seq":2}\n', b'{"seq":1}\n'])
        with console(lambda line: [(0, next(answers))]) as gui:
            gui.send_line("one")
            self.assertEqual(event_of(gui)["seq"], 1)
            gui.send_line("two")
            self.assertEqual(event_of(gui)["seq"], 2)
            gui.send_line("after the reboot")
            self.assertEqual(event_of(gui)["seq"], 3)

    def test_nothing_sent_is_nothing_handed_over(self):
        with console(lambda line: []) as gui:
            gui.send_line("!status")
            time.sleep(0.6)
            self.assertEqual(list(gui.lines.queue), [])
            self.assertEqual(list(gui.events.queue), [])
            self.assertEqual(gui.trace, [])
            self.assertTrue(gui._thread.is_alive())

    def test_a_wait_for_what_never_comes_ends_with_its_timeout(self):
        with console(lambda line: []) as gui:
            board = SerialBoard(url=gui.url)
            board.gui = gui
            began = time.monotonic()
            self.assertIsNone(board._ask("!status", lambda ev: ev.get("event") == "status", 0.3))
            took = time.monotonic() - began
            self.assertLess(took, 0.6)
            self.assertGreaterEqual(took, 0.29)
            self.assertTrue(gui._thread.is_alive())

    def test_framebuffer_keeps_ack_when_unrelated_events_precede_it(self):
        dump = (
            b'{"event":"screen","seq":1}\n'
            b'{"event":"fb","w":1,"lines":1,"bpp":4,"pitch":4,"pf":0,"bg":"0x0","fmt":"rle"}\n'
            b'{"event":"fb","part":1,"data":"AQAAAA=="}\n'
            b'{"event":"ack","cmd":"fb","ok":true,"parts":1,"seq":1}\n'
        )
        with console(answered(dump)) as gui:
            board = SerialBoard(url=gui.url)
            board.gui = gui
            header, parts, ack = board.framebuffer(timeout=2.0)
            self.assertEqual(header["w"], 1)
            self.assertEqual(parts, {1: "AQAAAA=="})
            self.assertEqual(ack["parts"], 1)
            self.assertEqual(event_of(gui)["event"], "screen")


class TheReaderEndsWhenThePortIsClosed(unittest.TestCase):
    def test_close_ends_the_reader_at_once_and_without_an_error(self):
        errors = []
        hook = threading.excepthook
        threading.excepthook = lambda args: errors.append(args.exc_value)
        self.addCleanup(setattr, threading, "excepthook", hook)
        with console(lambda line: []) as gui:
            time.sleep(0.05)
            began = time.monotonic()
            gui.close()
            gui._thread.join(5.0)
            self.assertLess(time.monotonic() - began, 1.0)
            self.assertFalse(gui._thread.is_alive())
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
