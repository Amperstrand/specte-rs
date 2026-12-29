"""The browser build of the legacy firmware: the web simulator's trace bridge as a target.

The web simulator (Amperstrand/specter-diy-web-simulator, a fork of cryptoadvance's) builds
the legacy firmware frozen into a MicroPython wasm and runs it in a worker of its page. A
dedicated build of it carries the trace console: `web/browser/runtime/browser_trace.py`,
generated from the trace launcher of this harness (tools/legacy_sim/gen_trace_browser.py),
hooks the same gui.* points as the unix simulator and speaks the same JSON lines, through two
files under /bridge that the worker polls; `trace-boot.py` is the entry the worker selects
when its start message says `trace`. `web/tools/trace-bridge.mjs` opens one headless Chromium
page on the built checkout (Playwright, 127.0.0.1 only, free ports), wraps the worker so the
start message selects that entry and inserts the card the unix simulator always has, and
serves the unix simulator's GUI and USB protocols on two TCP ports of its own. So the
channels of the legacy simulator (legacy_sim.GuiChannel, UsbChannel, LazyUsbChannel) connect
to it unchanged, and the keywords need nothing of their own.

    SPECTER_WEB_SIMULATOR=<a built checkout of the web simulator> \\
    robot --pythonpath python --variable SPECTER_TARGET:browser ...

The checkout is built with its own run-local.sh (BUILD_ONLY=1 SPECTER_REF=<firmware sha>):
the page needs web/index.html and the build that web/browser/current.json names. The bridge
needs node, web/node_modules/playwright (npm ci in web/) and the browser that `npx playwright
install chromium` brings. No port is fixed and no network namespace is needed.

What the browser build does not have: a reset (platform.reboot is pyb.hard_reset there, which
its runtime lacks: a wipe through the UI does not start the session over), a framebuffer dump
over the console (no screenshot), and the unix build's oracle identity (tools/oracle_identity.py
is for the simulator it names). Its network is the one the generated module starts with
(regtest). Its storage is the page's and goes with the page: every start is a fresh device.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import shutil
import socket
import subprocess
import time
from pathlib import Path

from .legacy_sim import ACK_SECONDS, GuiChannel, LazyUsbChannel

BRIDGE = Path("tools") / "trace-bridge.mjs"  # of the web simulator's web/ directory
BOOT_SECONDS = 180.0  # the page, the wasm (9 MB) and the firmware's import chain, under a cold browser


def default_simulator_root() -> Path | None:
    named = os.environ.get("SPECTER_WEB_SIMULATOR")
    return Path(named) if named else None


def port_free(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


class BrowserSim:
    """The browser build behind the trace bridge: one page is one device, fresh at every start."""

    def __init__(self, simulator_root: Path | str | None = None, network: str = "regtest", fresh: bool = True,
                 screenshots: bool = False, log_path: Path | None = None, sd: bool = True,
                 bridge: Path | str = BRIDGE, node: str | None = None):
        self.root = Path(simulator_root) if simulator_root else default_simulator_root()
        self.network = network
        self.fresh = fresh
        self.screenshots = screenshots
        self.log_path = log_path
        self.sd = sd
        self.bridge = Path(bridge)
        self.node = node
        self.proc: subprocess.Popen | None = None
        self.boot_seconds: float | None = None
        self.gui_port: int | None = None
        self.usb_port: int | None = None
        self.http_port: int | None = None
        self.identity_info: dict | None = None
        self.gui: GuiChannel | None = None
        self.usb: LazyUsbChannel | None = None
        self._log = None

    # ------------------------------------------------------------------ lifecycle
    def needs(self) -> list[tuple[Path, str]]:
        web = self.root / "web"
        return [(web / "index.html", "the page"), (web / self.bridge, "the trace bridge"),
                (web / "browser" / "current.json", "a build (run-local.sh, BUILD_ONLY=1 SPECTER_REF=<sha>)"),
                (web / "node_modules" / "playwright" / "package.json", "playwright (npm ci in web/)")]

    def command(self) -> list[str]:
        node = self.node or shutil.which("node")
        if node is None:
            raise RuntimeError("node is not on PATH: the trace bridge of the web simulator is a node program")
        return [node, str(self.bridge), "--web", "."] + ([] if self.sd else ["--no-sd"])

    def argv(self) -> list[str]:
        """What is started: the bridge, with the log of what it saw — an absolute path, as the
        bridge runs in the checkout's web/ and not where the harness was called."""
        return self.command() + (["--log", str(Path(self.log_path).resolve()) + ".bridge"] if self.log_path else [])

    def start(self) -> None:
        if self.root is None:
            raise RuntimeError("no web simulator: set SPECTER_WEB_SIMULATOR to a built checkout of "
                               "Amperstrand/specter-diy-web-simulator")
        missing = [f"{what} is missing: {path}" for path, what in self.needs() if not path.exists()]
        if missing:
            raise RuntimeError("the web simulator at " + str(self.root) + ": " + "; ".join(missing))
        if self._log is None:
            self._log = open(self.log_path, "ab") if self.log_path else subprocess.DEVNULL
        # the bridge runs in the checkout's web/: it is given paths that mean the same there
        cmd = self.argv()
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(self.root / "web"), stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=self._log, text=True)
            ports = self._ports()
            self.gui_port, self.usb_port, self.http_port = ports["gui"], ports["usb"], ports["http"]
            self.gui = GuiChannel(self.gui_port)
            self.identity_info = self.identity()
        except Exception:
            self.stop()
            raise
        self.usb = LazyUsbChannel(self)

    def _ports(self) -> dict:
        """The line the bridge prints once it is up: its three ports."""
        began = time.monotonic()
        ready, _, _ = select.select([self.proc.stdout], [], [], BOOT_SECONDS)
        line = self.proc.stdout.readline() if ready else ""
        if not line:
            tail = self._tail()
            raise RuntimeError(f"the trace bridge said nothing within {BOOT_SECONDS:.0f} s "
                               f"(exit code {self.proc.poll()}){tail}")
        try:
            ports = json.loads(line)
            return {"gui": int(ports["gui"]), "usb": int(ports["usb"]), "http": int(ports["http"])}
        except (ValueError, KeyError) as e:
            raise RuntimeError(f"the trace bridge said {line.strip()!r}, not its ports: {e}") from None
        finally:
            self.boot_seconds = time.monotonic() - began

    def _tail(self) -> str:
        if self.log_path is None:
            return ""
        bridge_log = Path(str(Path(self.log_path).resolve()) + ".bridge")
        return "\n" + bridge_log.read_text(errors="replace")[-1500:] if bridge_log.exists() else ""

    def identity(self) -> dict:
        """What this browser build runs, as the device says it and as the build says of itself:
        the firmware commit, the simulator commit and the digests of the three artifacts."""
        assert self.gui is not None
        self.gui.command({"cmd": "identity"}, timeout=ACK_SECONDS)
        with self.gui.lock:
            answer = next((e for e in reversed(self.gui.trace) if e.get("event") == "identity"), None)
        if answer is None:
            raise RuntimeError("the browser build did not say what it runs")
        web = self.root / "web"
        current = json.loads((web / "browser" / "current.json").read_text())
        build = web / current["build"]
        info = json.loads((build / "build-info.json").read_text()) if (build / "build-info.json").exists() else {}
        digests = {name: hashlib.sha256((build / name).read_bytes()).hexdigest()
                   for name in ("micropython.wasm", "micropython.js", "micropython.data")
                   if (build / name).exists()}
        return dict(answer, network=self.network, bridge="browser-trace",
                    simulator={"repository": info.get("simulator", {}).get("repository"),
                               "commit": info.get("simulator", {}).get("commit")},
                    application={"repository": info.get("source", {}).get("repository"),
                                 "commit": info.get("source", {}).get("commit"),
                                 "version": info.get("firmware_version")},
                    toolchain=info.get("toolchain"), artifact_set_sha256=info.get("artifact_set_sha256"),
                    artifacts=digests, build=str(build))

    def exited(self) -> bool:
        """True once the bridge ended: a crashed page or a killed browser, never a reboot (the
        browser build has none)."""
        return self.proc is not None and self.proc.poll() is not None

    def restart(self) -> None:
        """Start the bridge again: a fresh page, a fresh device (its storage went with the page)."""
        if not self.exited():
            raise RuntimeError("the browser build is still running; restart is only for a bridge that ended")
        self.stop()
        self.start()

    def _wait_port(self, port: int, timeout: float = 60.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                raise RuntimeError(f"the trace bridge exited with code {self.proc.returncode}{self._tail()}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    return
            except OSError:
                time.sleep(0.01)
        raise TimeoutError(f"the trace bridge did not open TCP port {port}")

    def stop(self) -> None:
        for channel in (self.gui, self.usb):
            if channel is not None:
                try:
                    channel.close()
                except Exception:
                    pass
        self.gui = self.usb = None
        proc, self.proc = self.proc, None
        if proc is not None:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            for pipe in (proc.stdin, proc.stdout):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass
        if self._log not in (None, subprocess.DEVNULL):
            self._log.close()
            self._log = None
