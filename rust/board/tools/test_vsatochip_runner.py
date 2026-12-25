#!/usr/bin/env python3
"""The runner `vsatochip/vsatochip.sh` refuses what is not its own, and takes the applet of the
card of the bench from the card (the two findings of Codex on #474).

  .venv/bin/python rust/board/tools/test_vsatochip_runner.py

Nothing of the bench is touched: the commands the runner calls (`docker`, `systemctl`,
`labgrid-client`, the tool) are stubs on the PATH of the run, the card of the bench is a socket
of the test, and the chain of a lane is two files in a directory of the test. The script runs as
it is, through bash.
"""

from __future__ import annotations

import os
import socket
import subprocess
import tempfile
import threading
import os
import signal
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "vsatochip" / "vsatochip.sh"
ROOT = HERE.parents[2]  # what the runner calls $ROOT
OTHER = "/elsewhere/a-second-checkout"

# What the runner asks of the host is written down and answers well.
STUB = """#!/bin/bash
printf '%s\\n' "${0##*/} $*" >> "$VCARD_TEST_LOG"
# `systemctl restart` may be told to fail: the card of the bench that does not start
[[ $1 == restart && ${VCARD_TEST_RESTART_RC:-0} -ne 0 ]] && exit "$VCARD_TEST_RESTART_RC"
exit 0
"""
# The coordinator of the test: who holds the place is one file, and nothing else is known.
LG_STUB = """#!/bin/bash
printf '%s\\n' "labgrid-client $*" >> "$VCARD_TEST_LOG"
holder=""; [ -f "${VCARD_TEST_STATE:-/nonexistent}" ] && holder="$(cat "$VCARD_TEST_STATE")"
case "$*" in
  *" acquire") printf '%s\\n' "${LG_USERNAME:-}" > "$VCARD_TEST_STATE" ;;
  *" release") : > "$VCARD_TEST_STATE" ;;
  *" show")
    if [ -n "$holder" ]; then printf "Place 'vcard-satochip':\\n  acquired: ai-legion/%s\\n" "$holder"
    else printf "Place 'vcard-satochip':\\n  acquired: None\\n"; fi ;;
esac
exit 0
"""
TOOL = """#!/bin/bash
# satochip-tool, as the runner asks of it: `--socket <path> <command>`, or `<command>`
printf '%s\\n' "satochip-tool $*" >> "$VCARD_TEST_LOG"
[[ ${1:-} == --socket ]] && shift 2
case "${1:-}" in
  status) printf 'socket: the one of the test\\nstatus: protocol %s, applet %s, PIN tries 5, PUK tries 3, no seed, set up\\n' \\
             "$VCARD_TEST_PROTOCOL" "$VCARD_TEST_APPLET" ;;
  readers) echo "SatochipSim 00 00" ;;
  serve) echo serving; exec sleep 120 ;;
esac
exit 0
"""


def sleeper() -> int:
    """A process that stands for one of the chain (a relay), not a child of this one: when the
    runner kills it, it is reaped at once, as the relay of a run is."""
    pid = subprocess.run(["bash", "-c", "sleep 120 > /dev/null 2>&1 & echo $!"], capture_output=True, text=True, check=True).stdout.strip()
    return int(pid)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Run:
    """A work directory of the runner, its stubs, and a card of the bench made of two sockets."""

    def __init__(self, top: Path) -> None:
        self.work = top / "work"
        (self.work / "run").mkdir(parents=True)
        self.bin = top / "bin"
        self.bin.mkdir()
        self.log = top / "calls.log"
        self.holder = top / "holder"   # what the coordinator of the test says: who holds the place
        self.identity = f"test-vsatochip-runner-{os.getpid()}"
        for name, body in (("docker", STUB), ("systemctl", STUB), ("labgrid-client", LG_STUB), ("satochip-tool", TOOL)):
            path = self.bin / name
            path.write_text(body)
            path.chmod(0o755)
        # the control port of the card: one line answered to every command
        self.port = free_port()
        self.control = socket.socket()
        self.control.settimeout(1.0)
        self.control.bind(("127.0.0.1", self.port))
        self.control.listen(4)
        self.serving = True
        self.thread = threading.Thread(target=self.answer, daemon=True)
        self.thread.start()
        # the socket of the lane pcscd instance: there, so that `-S` says so
        self.lane = self.work / "run" / "pcscd-lane.comm"
        self.lane_socket = socket.socket(socket.AF_UNIX)
        self.lane_socket.bind(str(self.lane))

    def env(self, bench: bool, applet: tuple[str, str], restart_rc: int = 0) -> dict[str, str]:
        """The environment of a run: the stubs first on the PATH, the card of the test for the card of the bench."""
        return dict(
            os.environ,
            PATH=f"{self.bin}:{os.environ['PATH']}",
            VCARD_WORK=str(self.work),
            VCARD_SIM=str(self.work.parent),
            SATOCHIP_TOOL="satochip-tool",
            VCARD_TEST_LOG=str(self.log),
            VCARD_TEST_PROTOCOL=applet[0],
            VCARD_TEST_APPLET=applet[1],
            VCARD_BENCH_PCSCD_SOCKET=str(self.lane),
            VCARD_BENCH_CONTROL_PORT=str(self.port),
            VCARD_TEST_RESTART_RC=str(restart_rc),
            VCARD_TEST_STATE=str(self.holder),
            LG_USERNAME=self.identity,
            **({"VCARD_BENCH": "1"} if bench else {}),
        )

    def answer(self) -> None:
        while self.serving:
            try:
                conn, _ = self.control.accept()
            except TimeoutError:
                continue   # nothing came in a second: the listener stays
            except OSError:
                return
            with conn:
                conn.settimeout(2.0)
                try:
                    asked = conn.makefile("rb").readline().decode(errors="replace").strip()
                except OSError:
                    asked = ""
                conn.sendall(f"OK {'pong' if asked == 'ping' else asked}\n".encode())

    def run(self, *args: str, bench: bool = False, applet: tuple[str, str] = ("0.14", "0.2"), restart_rc: int = 0) -> subprocess.CompletedProcess:
        env = self.env(bench, applet, restart_rc)
        # the stubs are what the runner will call: said before anything runs, never the host's own
        for name in ("docker", "systemctl", "labgrid-client", "satochip-tool"):
            found = subprocess.run(["bash", "-c", f"command -v {name}"], env=env, capture_output=True, text=True).stdout.strip()
            if found != str(self.bin / name):
                raise RuntimeError(f"{name} would be {found}, not the stub")
        return subprocess.run(["bash", str(RUNNER), *args], env=env, capture_output=True, text=True, timeout=120)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def close(self) -> None:
        self.serving = False
        self.control.close()
        self.lane_socket.close()


class Refusal:
    """What a refusal of the runner says: 2, whose chain it is, where this one's goes."""

    def refused(self, done: subprocess.CompletedProcess) -> None:
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn(f"a chain of another checkout ({OTHER}) is up at", done.stderr)
        self.assertIn("not this one's to touch; VCARD_WORK is the directory of this one", done.stderr)

class TheChainOfAnotherCheckout(Refusal, unittest.TestCase):
    """`fresh` and `control` at a VCARD_WORK where the chain is another checkout's."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="vsatochip-runner-")
        self.addCleanup(tmp.cleanup)
        self.run = Run(Path(tmp.name))
        self.addCleanup(self.run.close)
        (self.run.work / "vpcd.conf").write_text("FRIENDLYNAME SatochipSim\n")
        (self.run.work / "checkout").write_text(OTHER + "\n")


    def test_fresh_is_refused_and_the_relay_of_the_other_stands(self) -> None:
        relay = subprocess.Popen(["sleep", "120"])
        self.addCleanup(relay.wait)
        self.addCleanup(relay.kill)
        (self.run.work / "relay.pid").write_text(f"{relay.pid}\n")
        done = self.run.run("fresh")
        self.refused(done)
        self.assertEqual(self.run.calls(), [])
        self.assertIsNone(relay.poll(), "the relay of the other checkout was stopped")

    def test_fresh_is_refused_for_the_card_of_the_bench(self) -> None:
        (self.run.work / "lease").write_text("1\n")
        done = self.run.run("fresh", bench=True)
        self.refused(done)
        self.assertEqual(self.run.calls(), [], "the card of the bench was asked something")

    def test_control_is_refused(self) -> None:
        for asked in ("unplug", "replug", "fresh", "cycle", "ping"):
            with self.subTest(asked):
                done = self.run.run("control", asked)
                self.refused(done)
        self.assertEqual(self.run.calls(), [])

    def test_down_is_refused_whatever_runs_of_that_chain(self) -> None:
        # the pcscd container of the other checkout is gone (docker ps says no container), its
        # bridge and its relay stand: a container that died takes no ownership with it
        relay = subprocess.Popen(["sleep", "120"])
        self.addCleanup(relay.wait)
        self.addCleanup(relay.kill)
        (self.run.work / "relay.pid").write_text(f"{relay.pid}\n")
        done = self.run.run("down")
        self.refused(done)
        self.assertEqual(self.run.calls(), [])
        self.assertIsNone(relay.poll(), "the relay of the other checkout was stopped")
        self.assertTrue((self.run.work / "vpcd.conf").exists(), "its files were removed")

    def test_up_takes_no_chain_of_another_checkout_whatever_runs(self) -> None:
        relay = subprocess.Popen(["sleep", "120"])
        self.addCleanup(relay.wait)
        self.addCleanup(relay.kill)
        (self.run.work / "relay.pid").write_text(f"{relay.pid}\n")
        done = self.run.run("up", "0.14-0.2")
        self.refused(done)
        self.assertEqual(self.run.calls(), [])
        self.assertIsNone(relay.poll(), "the relay of the other checkout was stopped")

    def test_a_start_that_fails_is_undone(self) -> None:
        # no applet of the version in VCARD_SIM: the pcscd of the chain was started, and then
        # the script had to stop: nothing of that half chain is left
        (self.run.work / "vpcd.conf").unlink()
        (self.run.work / "checkout").unlink()
        done = self.run.run("up", "0.14-0.2")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("no applet of version 0.14-0.2", done.stderr)
        calls = self.run.calls()
        self.assertTrue(any(call.startswith("docker run -d") for call in calls), calls)
        ran = next(i for i, call in enumerate(calls) if call.startswith("docker run -d"))
        self.assertTrue(any(call.startswith("docker rm -f") for call in calls[ran:]), calls[ran:])
        self.assertEqual(sorted(p.name for p in self.run.work.iterdir()), ["run"], "files of the half chain are left")

    def test_the_chain_of_this_checkout_goes_on(self) -> None:
        (self.run.work / "checkout").write_text(str(ROOT) + "\n")
        done = self.run.run("fresh")
        self.assertEqual(done.returncode, 3, done.stderr)  # the pcscd of the chain is not up: said after the guard
        self.assertIn("the pcscd container is not running", done.stderr)
        self.assertNotIn("not this one's to touch", done.stderr)
        self.assertTrue(any(call.startswith("docker ps") for call in self.run.calls()))

    def test_nothing_up_is_said_as_before(self) -> None:
        (self.run.work / "vpcd.conf").unlink()
        (self.run.work / "checkout").unlink()
        done = self.run.run("fresh")
        self.assertEqual(done.returncode, 3)
        self.assertIn("nothing is up", done.stderr)


class TheCardOfTheBench(Refusal, unittest.TestCase):
    """`up` under VCARD_BENCH=1: the card says which applet it is, not the request."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="vsatochip-runner-")
        self.addCleanup(tmp.cleanup)
        self.run = Run(Path(tmp.name))
        self.addCleanup(self.run.close)
        self.addCleanup(self.give_back)

    def give_back(self) -> None:
        if (self.run.work / "lease").exists():
            self.run.run("down", bench=True)

    def took(self, calls: list[str]) -> None:
        self.assertTrue(any(call.startswith("labgrid-client") and call.endswith(" acquire") for call in calls), calls)
        self.assertIn("systemctl restart vcard-satochip.service", calls)

    def gave_back(self, calls: list[str]) -> None:
        self.assertTrue(any(call.startswith("labgrid-client") and call.endswith(" release") for call in calls), calls)
        self.assertIn("systemctl stop vcard-satochip.service", calls)
        self.assertFalse((self.run.work / "lease").exists())

    def test_a_version_the_card_is_not_is_refused_and_the_place_given_back(self) -> None:
        done = self.run.run("up", "0.16-0.2", bench=True)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("the card of the bench is of applet 0.14-0.2, not 0.16-0.2", done.stderr)
        self.assertIn("another version is the chain of this lane", done.stderr)
        calls = self.run.calls()
        self.took(calls)
        self.gave_back(calls)
        self.assertNotIn("up:", done.stdout)
        self.assertFalse((self.run.work / "version").exists(), "the version asked for was left behind")

    def test_bench_up_takes_no_simulator_chain_of_another_checkout(self) -> None:
        # no lease at VCARD_WORK, but the simulator chain of another checkout (its relay
        # standing): `up` under VCARD_BENCH=1 neither takes the lease nor touches that chain
        relay = subprocess.Popen(["sleep", "120"])
        self.addCleanup(relay.wait)
        self.addCleanup(relay.kill)
        (self.run.work / "relay.pid").write_text(f"{relay.pid}\n")
        (self.run.work / "checkout").write_text(OTHER + "\n")
        (self.run.work / "vpcd.conf").write_text("FRIENDLYNAME SatochipSim\n")
        done = self.run.run("up", "0.14-0.2", bench=True)
        self.refused(done)
        self.assertEqual(self.run.calls(), [])
        self.assertIsNone(relay.poll(), "the relay of the other checkout was stopped")
        self.assertEqual((self.run.work / "checkout").read_text().strip(), OTHER, "the chain was taken for this one's")

    def lost_lease(self) -> subprocess.Popen:
        """The files of a chain of this checkout on the card of the bench, its relay standing,
        and a coordinator that says another holds the place now (it started again, another lane since)."""
        relay = sleeper()
        self.addCleanup(self.end, relay)
        (self.run.work / "relay.pid").write_text(f"{relay}\n")
        (self.run.work / "lease").write_text("1\n")
        (self.run.work / "lease.identity").write_text(self.run.identity + "\n")
        (self.run.work / "checkout").write_text(str(ROOT) + "\n")
        (self.run.work / "version").write_text("0.14-0.2\n")
        self.run.holder.write_text("another-lane\n")
        return relay

    @staticmethod
    def end(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def test_down_stops_no_card_of_a_lease_this_chain_lost(self) -> None:
        relay = self.lost_lease()
        done = self.run.run("down", bench=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("not in the hands of this chain any more (acquired: ai-legion/another-lane", done.stderr)
        calls = self.run.calls()
        self.assertTrue(any(call.startswith("labgrid-client") and call.endswith(" show") for call in calls), calls)
        self.assertFalse(any(call.startswith("systemctl") for call in calls), calls)
        self.assertFalse(any(call.endswith(" release") for call in calls), calls)
        self.assertFalse(Path(f"/proc/{relay}").exists(), "the relay of this checkout was left running")
        self.assertFalse((self.run.work / "lease").exists(), "the files of the lost lease were left")
        self.assertEqual(self.run.holder.read_text().strip(), "another-lane", "the place of another was let go")

    def test_fresh_and_control_are_refused_once_the_lease_is_gone(self) -> None:
        relay = self.lost_lease()
        for step in ("fresh", "control"):
            done = self.run.run(step, bench=True)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn("the card of the bench is not this one's to touch", done.stderr)
        self.assertEqual(self.run.calls(), [f"labgrid-client -x 127.0.0.1:20408 -p vcard-satochip show"] * 2)
        self.assertTrue(Path(f"/proc/{relay}").exists(), "the relay of this checkout was stopped")
        self.assertTrue((self.run.work / "lease").exists())

    def test_up_takes_the_lease_again_once_the_old_one_is_gone(self) -> None:
        self.lost_lease()
        done = self.run.run("up", "0.14-0.2", bench=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("not in the hands of this chain any more", done.stderr)
        self.took(self.run.calls())
        self.assertEqual(self.run.holder.read_text().strip(), self.run.identity)

    def test_no_hands_on_the_card_of_the_bench_without_a_lease(self) -> None:
        # the files of a simulator chain of this checkout (no lease): the control port of the
        # card of the bench is not reached from there
        (self.run.work / "checkout").write_text(str(ROOT) + "\n")
        (self.run.work / "vpcd.conf").write_text("FRIENDLYNAME SatochipSim\n")
        done = self.run.run("control", "ping", bench=True)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("no lease of vcard-satochip", done.stderr)
        self.assertEqual(self.run.calls(), [])

    def test_a_card_that_does_not_start_gives_the_place_back(self) -> None:
        done = self.run.run("up", "0.14-0.2", bench=True, restart_rc=1)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.gave_back(self.run.calls())
        self.assertNotIn("up:", done.stdout)

    def test_the_version_the_card_is_goes_on(self) -> None:
        done = self.run.run("up", "0.14-0.2", bench=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("(the card of the bench, under the lease of vcard-satochip)", done.stdout)
        self.assertIn("status: protocol 0.14, applet 0.2", done.stdout)
        self.assertTrue((self.run.work / "lease").exists())
        self.assertEqual((self.run.work / "version").read_text().strip(), "0.14-0.2")
        done = self.run.run("down", bench=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.gave_back(self.run.calls())

    def test_fresh_with_another_version_is_refused(self) -> None:
        done = self.run.run("up", "0.14-0.2", bench=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        restarts = self.run.calls().count("systemctl restart vcard-satochip.service")
        done = self.run.run("fresh", "0.16-0.2", bench=True)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("the card of the bench is of one applet (0.14-0.2)", done.stderr)
        time.sleep(0.2)
        self.assertEqual(self.run.calls().count("systemctl restart vcard-satochip.service"), restarts)
        self.assertTrue((self.run.work / "lease").exists(), "the place is still this run's")


if __name__ == "__main__":
    unittest.main()
