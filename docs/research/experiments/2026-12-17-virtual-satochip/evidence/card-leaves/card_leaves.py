"""What happens when the card leaves the reader while a transaction is on screen (no hardware)."""
import json, os, subprocess, sys, time
from pathlib import Path

TOOLS, OUT = sys.argv[1], Path(sys.argv[2])
SOCK, PIN = "/tmp/specte-vcard/satochip.sock", "1234"
sys.path.insert(0, TOOLS)
import journey as j  # noqa: E402
import console  # noqa: E402
import satochip_journey as sj  # noqa: E402

OUT.mkdir(parents=True, exist_ok=True)
ports = dict(line.split("=") for line in Path("/tmp/specte-vcard/ports").read_text().split())
def ctl(cmd):
    import socket
    with socket.create_connection(("127.0.0.1", int(ports["CTRL"])), timeout=5) as s:
        s.sendall((cmd + "\n").encode()); return s.recv(200).decode().strip()
def relay_alive():
    pid = Path("/tmp/specte-vcard/relay.pid").read_text().strip()
    try: os.kill(int(pid), 0); return True
    except OSError: return False
def screen(dev): return dev.command(json.dumps({"cmd": "screen"}))
def brief(ev): return [{k: e.get(k) for k in ("event", "popup", "screen", "title", "result") if e.get(k) is not None} for e in ev]

rec = {"name": "card-leaves-in-sign", "checks": {}}
core = j.Core("bitcoind")
port = console.LoopbackPort("regtest", more=["--wallet=real", f"--smartcard=unix:{SOCK}"])
dev = j.Device(port, OUT)
try:
    rec["booted"] = console.wait_for_boot(port, 120.0)
    rec["unlock"] = sj.journey_unlock(dev, PIN, provision=True)
    core.fund(j.TEST_FINGERPRINT, j.TEST_XPUB)
    psbt = core.psbt()
    t0 = time.monotonic()
    events, _ = dev.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 120.0)
    rec["review"] = [e for e in events if e.get("event") == "screen"][-1]
    rec["review_picture"] = (dev.picture("1-review") or Path()).name
    rec["control"] = {"unplug": ctl("unplug")}
    time.sleep(2)
    rec["relay_alive_after_unplug"] = relay_alive()
    try:
        events, _ = dev.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 60.0)
        rec["after_confirm"] = brief(events)
    except Exception as error:  # noqa: BLE001
        rec["after_confirm"] = f"{type(error).__name__}: {error}"
    rec["seconds_to_answer"] = round(time.monotonic() - t0, 2)
    rec["after_confirm_picture"] = (dev.picture("2-after-confirm") or Path()).name
    try: rec["screen_after"] = brief([screen(dev)])[0]
    except Exception as error:  # noqa: BLE001
        rec["screen_after"] = f"{type(error).__name__}: {error}"
    rec["device_process_alive"] = port.proc.poll() is None if hasattr(port, "proc") and port.proc else None
    rec["relay_alive_after_the_answer"] = relay_alive()
    rec["control"]["replug"] = ctl("replug")
    time.sleep(2)
    # the card is back: is the device, and the relay, good for a signature again?
    try:
        before = brief([screen(dev)])[0]
        if before.get("title") != "What do you want to do?":
            sj.back_to_main(dev)
        t1 = time.monotonic()
        events, _ = dev.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 120.0)
        taps = 0
        while not any(e.get("event") == "host" for e in events) and taps < 8:
            events, _ = dev.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0); taps += 1
        answer = [e for e in events if e.get("event") == "host"]
        rec["after_replug"] = {"taps": taps + 1, "result": (answer[-1]["result"][:80] if answer else brief(events)),
                               "seconds": round(time.monotonic() - t1, 2)}
        if answer and not answer[-1]["result"].startswith("error"):
            rec["after_replug"]["core"] = core.judge(answer[-1]["result"])
    except Exception as error:  # noqa: BLE001
        rec["after_replug"] = f"{type(error).__name__}: {error}"
    rec["relay_alive_at_end"] = relay_alive()
    rec["relay_log"] = Path("/tmp/specte-vcard/relay.log").read_text().strip().splitlines()
    rec["vicc_tail"] = Path("/tmp/specte-vcard/vicc.log").read_text().strip().splitlines()[-12:]
finally:
    core.stop()
    try: port.stop()
    except Exception: pass
(OUT / "card-leaves.json").write_text(json.dumps(rec, indent=2))
print(json.dumps({k: v for k, v in rec.items() if k not in ("unlock",)}, indent=1)[:3800])
print("unlock checks:", rec.get("unlock", {}).get("checks"))
