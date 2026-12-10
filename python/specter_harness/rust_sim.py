"""Rust target: the specte-rs core (rust/sim) driven exactly like a device.

`SPECTER_TARGET:rust_sim` starts the `specte-sim` binary, which runs the Rust
spec interpreter (`rust/model`) and speaks the harness protocol on the same
ports as the legacy simulator: 8787 for UI snapshots, 8789 for the host
protocol. Frames are rendered by Slint's software renderer (headless) and the
`screenshot` command returns them as PNG.

The binary is taken from $SPECTER_RUST_SIM, else from the cargo target
directory (`cargo build` in rust/ builds it).
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

from .legacy_sim import GUI_PORT, USB_PORT, GuiChannel, UsbChannel, port_free

ROOT = Path(__file__).resolve().parents[2]


def _cargo_target() -> Path | None:
    try:
        out = subprocess.run(["cargo", "metadata", "--format-version", "1", "--no-deps"], cwd=ROOT / "rust",
                             capture_output=True, text=True, timeout=20).stdout
        import json
        return Path(json.loads(out)["target_directory"])
    except Exception:  # noqa: BLE001
        return None


def sim_binary() -> Path:
    env = os.environ.get("SPECTER_RUST_SIM")
    candidates = [Path(env)] if env else []
    candidates += [ROOT / "rust" / "target" / "debug" / "specte-sim"]
    t = _cargo_target()
    if t:
        candidates.append(t / "debug" / "specte-sim")
    for c in candidates:
        if c.is_file() and os.access(c, os.X_OK):
            return c
    raise RuntimeError("specte-sim binary not found: run `cargo build` in rust/ (or set SPECTER_RUST_SIM)")


class RustSim:
    """Same interface as LegacySim: start(), stop(), .gui, .usb."""

    def __init__(self, network: str = "regtest", fresh: bool = True, screenshots: bool = False,
                 log_path: Path | None = None, binary: Path | None = None):
        self.network = network
        self.fresh = fresh
        self.screenshots = screenshots
        self.binary = binary or sim_binary()
        self.log_path = Path(log_path) if log_path else None
        self.proc: subprocess.Popen | None = None
        self.gui: GuiChannel | None = None
        self.usb: UsbChannel | None = None
        self.qr = None
        self.xvfb = None
        self._log = None

    def start(self) -> None:
        if not port_free(GUI_PORT):
            raise RuntimeError(f"TCP port {GUI_PORT} is in use; run inside a network namespace (tools/netns-exec).")
        env = dict(os.environ, SPECTER_NETWORK=self.network)
        self._log = open(self.log_path, "wb") if self.log_path else subprocess.DEVNULL
        self.proc = subprocess.Popen([str(self.binary)], env=env, stdout=self._log,
                                     stderr=subprocess.STDOUT, start_new_session=True)
        try:
            self._wait_port(GUI_PORT)
            self.gui = GuiChannel(GUI_PORT)
            self._wait_port(USB_PORT, timeout=5)
            self.usb = UsbChannel(USB_PORT)
        except Exception:
            self.stop()
            raise

    def _wait_port(self, port: int, timeout: float = 20.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                raise RuntimeError(f"specte-sim exited with code {self.proc.returncode}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    return
            except OSError:
                time.sleep(0.005)
        raise TimeoutError(f"specte-sim did not open TCP port {port}")

    def stop(self) -> None:
        if self.gui is not None:
            try:
                self.gui.send_line("quit")
            except Exception:  # noqa: BLE001
                pass
        for ch in (self.gui, self.usb):
            if ch is not None:
                try:
                    ch.close()
                except Exception:  # noqa: BLE001
                    pass
        if self.proc is not None:
            try:
                os.killpg(os.getpgid(self.proc.pid), 15)
            except ProcessLookupError:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(self.proc.pid), 9)
                except ProcessLookupError:
                    pass
        if self._log not in (None, subprocess.DEVNULL):
            self._log.close()
        self.proc = None

    def capture(self, path: Path) -> Path:
        """PNG of the current frame, rendered by the Slint software renderer."""
        if self.gui is None:
            raise AssertionError("rust_sim is not running")
        self.gui.command({"cmd": "screenshot", "path": str(path)}, timeout=10)
        return path
