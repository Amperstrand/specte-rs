#!/usr/bin/env python3
"""The wallet flag of the loopback console: what the tool passes is what the example reads,
and the normal path of the console runs the real wallet.

  .venv/bin/python rust/board/tools/test_loopback_console.py

The first classes read `command_for`, hold the places that name the wallet flags against each
other, and drive a Python stand-in behind the pty of the tool. The last class starts the
console tool with the loopback example (`SPECTE_LOOPBACK`, or built here) and reads `!identity`
and `!status` over its socket: with no flag and with `--real` it runs `specte-wallet`; with
`--recorded` it runs `recorded`.
"""

from __future__ import annotations

import json
import os
import select
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import loopback_console  # noqa: E402

EXAMPLE = HERE.parents[0] / "device" / "examples" / "loopback.rs"
# the arguments of the example are read by the module its examples share (#293)
EXAMPLE_COMMON = HERE.parents[0] / "device" / "examples" / "loopback" / "common.rs"
WALLET_SRC = HERE.parents[0] / "device" / "src" / "wallet.rs"


class TheCommand(unittest.TestCase):
    def test_the_default_passes_no_wallet_flag(self) -> None:
        self.assertEqual(loopback_console.command_for(Path("/x/loopback")), ["/x/loopback"])
        self.assertEqual(loopback_console.command_for(Path("/x/loopback"), False), ["/x/loopback"])

    def test_recorded_adds_the_recorded_flag_after_the_program(self) -> None:
        self.assertEqual(loopback_console.command_for(Path("/x/loopback"), True),
                         ["/x/loopback", "--wallet=recorded"])

    def test_without_a_program_the_example_is_built_and_the_flag_follows_it(self) -> None:
        calls = []

        def build() -> list[str]:
            calls.append(1)
            return ["/built/examples/loopback"]

        self.assertEqual(loopback_console.command_for(None, True, build=build),
                         ["/built/examples/loopback", "--wallet=recorded"])
        self.assertEqual(loopback_console.command_for(None, False, build=build), ["/built/examples/loopback"])
        self.assertEqual(len(calls), 2)


class TheFlag(unittest.TestCase):
    def test_the_device_crate_names_both_wallet_flags(self) -> None:
        wallet_source = WALLET_SRC.read_text()
        self.assertIn(f'"{loopback_console.RECORDED_FLAG}"', wallet_source)
        self.assertIn(f'"{loopback_console.WALLET_FLAG}"', wallet_source)
        # the example reads its arguments through the mode alone: nothing in it looks for
        # one wallet flag by itself any more, which is what made the real wallet an opt-in
        self.assertIn("WalletMode::from_args", EXAMPLE_COMMON.read_text())
        for source in (EXAMPLE.read_text(), EXAMPLE_COMMON.read_text()):
            self.assertNotIn('"--wallet=real"', source)
            self.assertNotIn('"--wallet=recorded"', source)

    def test_journey_s_console_port_names_the_real_flag_the_same_way(self) -> None:
        source = (HERE / "journey.py").read_text()
        self.assertIn(f'"{loopback_console.WALLET_FLAG}"', source)

    def test_real_and_recorded_are_mutually_exclusive(self) -> None:
        proc = subprocess.run(
            [sys.executable, loopback_console.__file__, "--real", "--recorded", "--loopback", "/x/loopback"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 2)


class BehindThePty(unittest.TestCase):
    def test_the_stand_in_receives_the_recorded_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stand_in = Path(tmp) / "says_its_arguments.py"
            stand_in.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]), flush=True)\nsys.stdin.buffer.read(1)\n")
            command = loopback_console.command_for(None, True, build=lambda: [sys.executable, str(stand_in)])
            dev = loopback_console.Device(command)
            try:
                line = b""
                deadline = time.time() + 10
                while b"\n" not in line and time.time() < deadline:
                    chunk = dev.read()
                    if chunk:
                        line += chunk
                    else:
                        time.sleep(0.05)
                self.assertEqual(json.loads(line.decode()), ["--wallet=recorded"])
            finally:
                dev.end()


class TheCard(unittest.TestCase):
    """The card flag: every connection gets a copy of the image, so a fresh device has a
    fresh card."""

    def test_the_card_flag_names_the_image_after_the_wallet_flag(self) -> None:
        built = lambda: ["/built/examples/loopback"]  # noqa: E731
        self.assertEqual(
            loopback_console.command_for(None, True, build=built, sd=Path("/x/seed.img")),
            ["/built/examples/loopback", "--wallet=recorded", "--sd=/x/seed.img"],
        )
        self.assertEqual(
            loopback_console.command_for(None, False, build=built, sd=Path("/x/seed.img")),
            ["/built/examples/loopback", "--sd=/x/seed.img"],
        )
        self.assertEqual(loopback_console.command_for(None, False, build=built), ["/built/examples/loopback"])

    def test_every_connection_gets_its_own_copy_and_a_fresh_one_at_that(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            seed = Path(tmp) / "seed.img"
            seed.write_bytes(b"the volume")
            cards = loopback_console.cards_for(loopback_console.command_for(Path("/x/loopback"), True, sd=seed))
            self.assertIsNotNone(cards)
            first = cards.for_connection()
            second = cards.for_connection()
            self.assertEqual([arg for arg in first if not arg.startswith(loopback_console.CARD_FLAG)],
                             ["/x/loopback", "--wallet=recorded"])
            one, two = (Path(arg[len(loopback_console.CARD_FLAG):]) for arg in (first[2], second[2]))
            self.assertNotEqual(one, two, "a connection does not find what the one before wrote")
            self.assertEqual((one.read_bytes(), two.read_bytes()), (b"the volume", b"the volume"), "each is the image")
            third = Path(cards.for_connection()[2][len(loopback_console.CARD_FLAG):])
            self.assertEqual(third.name, "0003.img")
            # a connection that is over takes its card with it, unless the run keeps them
            cards.done(first)
            self.assertFalse(one.exists(), "the card of a connection gone with it")
            self.assertTrue(two.exists(), "and not the one of another")
            cards.close()
            self.assertFalse(one.exists(), "the copies go with the run")

    def test_without_the_card_flag_there_are_no_cards(self) -> None:
        self.assertIsNone(loopback_console.cards_for(loopback_console.command_for(Path("/x/loopback"), True)))

    def test_the_example_reads_the_flag_the_tool_passes(self) -> None:
        source = EXAMPLE.read_text()
        self.assertIn('arg.strip_prefix("--sd=")', source)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _read_event(sock: socket.socket, buf: bytearray, kind: str, timeout: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while b"\n" in buf:
            idx = buf.index(b"\n")
            raw = bytes(buf[:idx]).rstrip(b"\r")
            del buf[:idx + 1]
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("event") == kind:
                return event
        ready, _, _ = select.select([sock], [], [], max(0.05, deadline - time.monotonic()))
        if not ready:
            continue
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf.extend(chunk)
    raise AssertionError(f"did not receive {kind!r} event within {timeout}s")


class TheWalletIdentity(unittest.TestCase):
    """The console of the loopback started with no flag runs the real wallet; `--recorded` runs
    the recorded answers. Fails on main before #288."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.loopback = os.environ.get("SPECTE_LOOPBACK")
        if cls.loopback is None:
            cls.loopback = loopback_console.build_loopback()[0]

    def query_console(self, extra_flags: list[str]) -> tuple[dict, dict]:
        port = _free_port()
        proc = subprocess.Popen(
            [sys.executable, loopback_console.__file__, "--loopback", self.loopback,
             "--port", str(port), "--quiet", *extra_flags],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        conn = None
        try:
            assert proc.stdout is not None
            url = proc.stdout.readline().decode().strip()
            self.assertEqual(url, f"socket://127.0.0.1:{port}")
            conn = socket.create_connection(("127.0.0.1", port), timeout=10)
            buf = bytearray()
            _read_event(conn, buf, "screen")
            conn.sendall(b"!identity\n")
            identity = _read_event(conn, buf, "identity")
            conn.sendall(b"!status\n")
            status = _read_event(conn, buf, "status")
            return identity, status
        finally:
            if conn is not None:
                conn.close()
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()

    def test_no_flag_runs_the_real_wallet(self) -> None:
        identity, status = self.query_console([])
        self.assertIs(identity["wallet"], True)
        self.assertEqual(identity["crypto"], "specte-wallet")
        self.assertEqual(identity["entropy"], "host-urandom")
        self.assertIsInstance(status["crypto"], dict)

    def test_real_flag_stays_accepted_and_runs_the_real_wallet(self) -> None:
        identity, status = self.query_console(["--real"])
        self.assertIs(identity["wallet"], True)
        self.assertEqual(identity["crypto"], "specte-wallet")
        self.assertIsInstance(status["crypto"], dict)

    def test_recorded_flag_runs_the_recorded_answers(self) -> None:
        identity, status = self.query_console(["--recorded"])
        self.assertIs(identity["wallet"], False)
        self.assertEqual(identity["crypto"], "recorded")
        self.assertEqual(identity["entropy"], "not built in")
        self.assertIsNone(status["crypto"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
