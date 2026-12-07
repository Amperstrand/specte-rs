#!/usr/bin/env python3
"""specter-diy simulator rig for the rewrite harness.

Runs a test command against the real MicroPython firmware (and, with --core, an isolated
bitcoind on regtest) from a scratch copy of the checkout. The checkout is only ever read.

    simrig.py materialize [--checkout DIR] [--home DIR]
    simrig.py run [--core] [--timeout 300] [--checkout DIR] [--home DIR] -- <command> [args...]

Why not just `python3 run_tests.py` from the legacy repo:

  * Ports. The GUI UART listens on 8787, which another service owns on this host, and the
    unix port silently binds port+1 when a port is busy while the controller keeps talking
    to 8787: the rig then talks to whatever listens there. The scratch copy uses 18787
    (GUI) and 18789 (USB), and refuses to start when one of them is taken.
  * Display. Without one, SDL segfaults inside libnvidia-eglcore; SDL_VIDEODRIVER=dummy.
  * Ownership. Legacy `util/controller.py` deletes ./fs/ at import time and owns the
    simulator process. Here the rig process owns the simulator, and the test command
    (robot, pytest) attaches to it when SIMRIG_PORT_USB is set.
  * Isolation. HOME is the scratch home and BTC_RPC_* point at the rig's own bitcoind, so
    the legacy RPC autodetection in util/rpc.py never looks at ~/.bitcoin.
  * Redirects. Arguments under <checkout>/test/integration/ are redirected to the copy.

Exit status: that of the command. 3 when the rig itself could not be started.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_CHECKOUT = Path("/root/src/specter-diy")
DEFAULT_HOME = Path.home() / ".cache" / "rewrite-harness" / "specter-sim"
GUI_PORT, USB_PORT = 18787, 18789
RPC_PORT, P2P_PORT = 18778, 18779
PORT_OFFSET = 10000  # added to the UART-derived port in the copy of f469-disco/libs/unix/pyb.py
MNEMONIC = "abandon " * 11 + "about"  # what the legacy sim.load() enters


def _patch(path: Path, replacements: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in replacements:
        if old not in text:
            sys.exit(f"simrig: {path} changed upstream, cannot apply the port patch ({old[:40]!r})")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


def _fresh(dst: Path, src: Path) -> bool:
    """True when dst is missing or older than src (nothing to do)."""
    return not dst.exists() or dst.stat().st_mtime + 1 < src.stat().st_mtime


def materialize(checkout: Path, home: Path, force: bool = False) -> Path:
    """Build the scratch home. Idempotent, and a no-op while the checkout has not changed."""
    rig = home / "test" / "integration"
    if not force and not _fresh(home / "bin" / "micropython_unix", checkout / "bin" / "micropython_unix") \
            and not _fresh(rig / "util" / "controller.py", checkout / "test" / "integration" / "util" / "controller.py"):
        return rig
    if not (checkout / "bin" / "micropython_unix").exists():
        sys.exit(f"simrig: {checkout / 'bin' / 'micropython_unix'} is missing (build the unix port first)")
    (home / "bin").mkdir(parents=True, exist_ok=True)
    shutil.copy2(checkout / "bin" / "micropython_unix", home / "bin" / "micropython_unix")
    libs = home / "f469-disco" / "libs"
    libs.mkdir(parents=True, exist_ok=True)
    for dst, src in ((home / "src", checkout / "src"),
                     (libs / "common", checkout / "f469-disco" / "libs" / "common"),
                     (home / "f469-disco" / "usermods", checkout / "f469-disco" / "usermods")):
        if not dst.exists():
            dst.symlink_to(src, target_is_directory=True)  # read by the simulator, never written
    unix = libs / "unix"
    if unix.exists():
        shutil.rmtree(unix)
    shutil.copytree(checkout / "f469-disco" / "libs" / "unix", unix,
                    ignore=shutil.ignore_patterns("__pycache__"))
    _patch(unix / "pyb.py", [
        ('port = int.from_bytes(name.encode(), "big")',
         f'port = int.from_bytes(name.encode(), "big") + {PORT_OFFSET}'),
        ("        port = 8789\n", f"        port = {USB_PORT}\n"),
    ])
    if rig.exists():
        shutil.rmtree(rig)
    shutil.copytree(checkout / "test" / "integration", rig,
                    ignore=shutil.ignore_patterns("__pycache__", "fs", "testdir", "*.pyc"))
    _patch(rig / "util" / "controller.py", [
        ("""        try:
            shutil.rmtree("./fs/")
        except:
            pass
""", f"""        # simrig: the rig process owns the simulator; attach to it when told to
        if os.environ.get("SIMRIG_PORT_USB"):
            self.gui = TCPSocket(int(os.environ.get("SIMRIG_PORT_GUI", "{GUI_PORT}")))
            time.sleep(0.3)
            self.usb = TCPSocket(int(os.environ["SIMRIG_PORT_USB"]))
            self.started = True
"""),
        ("TCPSocket(8787)", f"TCPSocket({GUI_PORT})"),
        ("TCPSocket(8789)", f"TCPSocket({USB_PORT})"),
    ])
    (home / "run").mkdir(exist_ok=True)
    return rig


def _port_open(port: int, timeout: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.2)
    return False


class Rig:
    """Starts the simulator (and bitcoind), unlocks the device, and always shuts both down."""

    def __init__(self, home: Path, rig: Path, checkout: Path, core: bool, log_path: Path):
        self.home, self.rig, self.checkout, self.core = home, rig, checkout, core
        self.procs: list[tuple[subprocess.Popen, str]] = []
        self.log = open(log_path, "ab")  # noqa: SIM115 - closed in close()

    def _spawn(self, argv: list[str], name: str) -> None:
        env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                   PYTHONDONTWRITEBYTECODE="1")
        env.pop("SIMRIG_PORT_USB", None)
        self.procs.append((subprocess.Popen(argv, cwd=str(self.rig), env=env, stdout=self.log,
                                            stderr=subprocess.STDOUT, start_new_session=True), name))

    def start(self) -> None:
        for d in ("fs", "testdir"):
            shutil.rmtree(self.rig / d, ignore_errors=True)
        self._spawn([str(self.home / "bin" / "micropython_unix"), "simulator.py"], "simulator")
        if not _port_open(GUI_PORT, 40):
            raise RuntimeError("the simulator did not open its GUI port (see the rig log)")
        if self.core:
            (self.rig / "testdir").mkdir(exist_ok=True)  # bitcoind refuses to create its datadir
            # Bitcoin Core 27 refuses the legacy wallet the 2021 tests create
            # (`rpc.createwallet(wname, True, True)`) with
            # "BDB wallet creation is deprecated ... re-enabled temporarily with the
            # -deprecatedrpc=create_bdb setting": the rig provides the environment the
            # legacy suite was written for, so that its baseline is green on this host.
            self._spawn(["bitcoind", f"-datadir={self.rig / 'testdir'}", "-regtest",
                         "-deprecatedrpc=create_bdb",
                         "-fallbackfee=0.0002", "-rpcuser=bitcoin", "-rpcpassword=secret",
                         f"-rpcport={RPC_PORT}", f"-port={P2P_PORT}"], "bitcoind")
            if not _port_open(RPC_PORT, 40):
                raise RuntimeError("bitcoind did not open its RPC port (see the rig log)")
        self._unlock()

    def _unlock(self) -> None:
        """The legacy sim.load() sequence: select PIN, confirm it, enter the recovery phrase."""
        sys.path.insert(0, str(self.rig))
        try:
            from util.controller import TCPSocket  # side-effect free: no SIMRIG env here
        finally:
            sys.path.pop(0)
        gui = TCPSocket(GUI_PORT)
        try:
            gui.send("")  # select PIN
            gui.send("")  # confirm PIN
            gui.send(1)
            gui.send(MNEMONIC)
            time.sleep(1)
            if not _port_open(USB_PORT, 15):
                raise RuntimeError("the simulator did not open its USB port after unlocking")
        finally:
            gui.s.close()

    def command_env(self) -> dict:
        env = dict(os.environ, HOME=str(self.home), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                   PYTHONDONTWRITEBYTECODE="1", SIMRIG_PORT_GUI=str(GUI_PORT), SIMRIG_PORT_USB=str(USB_PORT))
        if self.core:
            env.update(BTC_RPC_USER="bitcoin", BTC_RPC_PASSWORD="secret", BTC_RPC_HOST="127.0.0.1",
                       BTC_RPC_PORT=str(RPC_PORT), BTC_RPC_PROTOCOL="http")
        # what the legacy run_tests.py puts on sys.path, plus the rig's util package. Not the
        # firmware's src/: its platform.py would shadow the stdlib module of the same name.
        pp = [str(self.rig), str(self.checkout / "f469-disco" / "libs" / "common" / "embit" / "src")]
        env["PYTHONPATH"] = os.pathsep.join(pp + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        return env

    def stop(self) -> None:
        """Quit the simulator the way the legacy rig does, then SIGTERM every process group."""
        try:
            with socket.create_connection(("127.0.0.1", GUI_PORT), timeout=2) as s:
                s.sendall(b"quit\r\n")
            time.sleep(0.3)
        except OSError:
            pass
        for proc, name in self.procs:
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
        t0 = time.time()
        while time.time() - t0 < 15 and any(p.poll() is None for p, _ in self.procs):
            time.sleep(0.2)
        for proc, name in self.procs:
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
                print(f"simrig: {name} did not exit on SIGTERM, killed", file=sys.stderr)
        self.procs = []
        self.log.close()


def _redirect(arg: str, checkout: Path, rig: Path) -> str:
    prefix = str((checkout / "test" / "integration").resolve()) + os.sep
    full = str(Path(arg).resolve())
    return str(rig / full[len(prefix):]) if full.startswith(prefix) else arg


def cmd_run(args) -> int:
    checkout = Path(args.checkout).resolve()
    home = Path(args.home).resolve()
    rig = materialize(checkout, home)
    busy = [p for p in (GUI_PORT, USB_PORT) + ((RPC_PORT, P2P_PORT) if args.core else ()) if _port_open(p, 0.3)]
    if busy:
        print(f"simrig: port(s) {busy} already in use; refusing to start (check `ss -ltnp`)", file=sys.stderr)
        return 3
    home.mkdir(parents=True, exist_ok=True)
    rig_obj = Rig(home, rig, checkout, args.core, home / "rig.log")
    try:
        try:
            rig_obj.start()
        except Exception as e:  # noqa: BLE001 - reported, rig is still torn down
            print(f"simrig: could not start the rig: {e}", file=sys.stderr)
            return 3
        argv = [_redirect(a, checkout, rig) for a in args.command]
        exe = shutil.which(argv[0]) or shutil.which(argv[0], path=os.getcwd())
        if exe:  # the command runs in <home>/run: resolve it here, not there
            argv[0] = exe
        try:
            proc = subprocess.run(argv, cwd=str(home / "run"), env=rig_obj.command_env(),
                                  timeout=args.timeout)
            return proc.returncode
        except subprocess.TimeoutExpired:
            print(f"simrig: command timed out after {args.timeout}s", file=sys.stderr)
            return 124
    finally:
        rig_obj.stop()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("materialize", "run"):
        s = sub.add_parser(name)
        s.add_argument("--checkout", default=str(DEFAULT_CHECKOUT))
        s.add_argument("--home", default=str(DEFAULT_HOME))
        if name == "materialize":
            s.add_argument("--force", action="store_true")
        else:
            s.add_argument("--core", action="store_true", help="also start an isolated bitcoind on regtest")
            s.add_argument("--timeout", type=int, default=300)
            s.add_argument("command", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    if args.cmd == "materialize":
        materialize(Path(args.checkout).resolve(), Path(args.home).resolve(), args.force)
        print(f"simrig: scratch home ready at {Path(args.home).resolve()}")
        return 0
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        ap.error("no command given")
    args.command = command
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
