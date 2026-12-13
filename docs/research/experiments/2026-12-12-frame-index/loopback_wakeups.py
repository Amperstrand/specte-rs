#!/usr/bin/env python3
"""How often the main thread of a loopback wakes while it shows an animated code, and while it
idles (2026-12-12, Refs #266).

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/research/experiments/2026-12-12-frame-index/loopback_wakeups.py <label> <loopback binary> [arguments of the loopback...]

Starts the loopback binary named (it becomes `SPECTE_LOOPBACK` for the tools), unlocks it,
scans the seven-payment PSBT of the fixtures as Crypto-psbt and confirms. Then it sends
nothing for two seconds and reads, from `/proc/<pid>/task/<pid>/status` of the loopback (Linux
only), how many times its main thread gave up the processor (`voluntary_ctxt_switches`): in
one second on the first screen, before anything is typed (idle), and in those two seconds on
`alert.tx_signed` (animated). The part on the panel is read before and after (`!fb`, then
`zbarimg`), so a low count is known to be a panel that still moves.

A loopback that takes `--count-turns` (this branch) also says its own count on its error
stream as it ends; it is kept under `loop_stats`.

Prints one JSON object.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TOOLS = ROOT / "rust" / "board" / "tools"
sys.path.insert(0, str(TOOLS))

import journey  # noqa: E402
import qr_sign  # noqa: E402
from console import LoopbackPort, event_of  # noqa: E402
from fb import decode as decode_frame, framebuffer, to_image  # noqa: E402

PART = re.compile(r"UR:CRYPTO-PSBT/(\d+)-(\d+)/")


def switches(pid: int) -> tuple[int, int]:
    status = Path(f"/proc/{pid}/task/{pid}/status").read_text(encoding="utf-8")
    fields = {key.strip().lower(): value.strip() for key, value in (line.split(":", 1) for line in status.splitlines() if ":" in line)}
    return int(fields["voluntary_ctxt_switches"]), int(fields["nonvoluntary_ctxt_switches"])


def over(pid: int, seconds: float) -> dict:
    before = switches(pid)
    began = time.monotonic()
    time.sleep(seconds)
    after = switches(pid)
    return {
        "seconds": round(time.monotonic() - began, 3),
        "voluntary": after[0] - before[0],
        "nonvoluntary": after[1] - before[1],
    }


def run(label: str, binary: str, extra: list[str]) -> dict:
    os.environ["SPECTE_LOOPBACK"] = str(binary)
    out = Path(tempfile.mkdtemp(prefix="loopback-wakeups-"))
    port = LoopbackPort("regtest", quiet_seconds=0.2, more=extra, stderr=subprocess.PIPE)
    device = journey.Device(port, out)
    try:
        deadline = time.monotonic() + 60
        while device.screen is None:
            raw = port.readline()
            if raw is None:
                # nothing for `quiet_seconds`: a loopback built unoptimized takes a moment
                # to come up, longer when the host is busy
                assert time.monotonic() < deadline, "the loopback said nothing of its first screen"
                continue
            first = event_of(raw)
            if first is not None and first.get("event") == "screen":
                device.screen = first
        pid = port.child.pid
        identity = device.control("!identity")

        def panel(name: str) -> str | None:
            header, dump, _ = framebuffer(device.port)
            png = out / name
            to_image(header, decode_frame(header, dump)).save(png)
            decoded = qr_sign.decode_panel(png)
            assert decoded["agree"] == "agree", decoded
            found = PART.search((decoded["text"] or "").upper())
            return found.group(1) + "-" + found.group(2) if found else None

        idle = over(pid, 1.0)

        journey.unlock_with(device, journey.TEST_WORDS)
        device.command(json.dumps({"cmd": "click", "text": "Scan QR code"}))
        raw_psbt = base64.b64decode(
            (TOOLS / "fixtures" / "seven-payment.psbt.base64").read_text(encoding="utf-8").strip(),
            validate=True,
        )
        legacy = qr_sign.LegacyQr()
        complete = False
        for frame in legacy.iter_frames(raw_psbt, "crypto"):
            _, ack = device.ask(json.dumps({"cmd": "qr", "frame": frame}))
            assert ack and ack.get("ok"), ack
            if ack.get("complete"):
                complete = True
                break
        assert complete, "the fountain scan did not complete"
        device.command(json.dumps({"cmd": "click", "text": "Confirm"}))
        assert device.screen.get("template") == "qr_alert", device.screen
        before = panel("before.png")
        animated = over(pid, 2.0)
        after = panel("after.png")

        device.log.close()
        port.close()
        said = port.child.stderr.read().decode("utf-8", errors="replace") if port.child.stderr else ""
        stats = [
            event for event in map(event_of, said.splitlines())
            if event is not None and event.get("event") == "loop_stats"
        ]
        return {
            "label": label,
            "arguments": extra,
            "binary_sha256": hashlib.sha256(Path(binary).read_bytes()).hexdigest(),
            "clock": identity.get("clock"),
            "idle_first_screen": idle,
            "animated_alert_tx_signed": animated,
            "part_before": before,
            "part_after": after,
            "loop_stats": stats[0] if stats else None,
        }
    finally:
        if port.child.poll() is None:
            port.child.kill()
            port.child.wait(timeout=5)
        for stream in (port.child.stdout, port.child.stderr):
            if stream is not None and not stream.closed:
                stream.close()
        shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3:]), indent=2))
