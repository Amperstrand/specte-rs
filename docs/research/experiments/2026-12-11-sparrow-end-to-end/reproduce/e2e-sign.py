#!/usr/bin/env python3
"""e2e-sign.py <psbt file> <out dir>: the Rust device as the signer of a PSBT that Sparrow wrote.

Run in the worktree of the storage branch (the tools of `rust/board/tools` on its path), with the
environment of a journey (`CARGO_TARGET_DIR` of the lane, `SPECTER_LEGACY_ROOT` if a tool asks).

A fresh loopback with the real wallet; the public test vector is recovered (`card_drives.unlocked`,
the way of the journeys); the PSBT is asked of the device as a request of the host, which is what
the USB carrier brings on the real device (`{"cmd":"host","request":"sign <psbt>"}`); the review
is read from the console and pictured from the framebuffer; `Confirm` is tapped; the answer of
the host is the signed PSBT, written beside this record for Sparrow to load.

Nothing here is a claim about a panel: the pictures are the renderer's, and the taps are lines.
Nothing is taken for the device's word: the signature is judged by Bitcoin Core and by Sparrow
after this, not here.
"""
from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "rust/board/tools")
import card_drives  # noqa: E402
import journey  # noqa: E402
from console import LoopbackPort  # noqa: E402


def main() -> int:
    psbt_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    record: dict = {"name": "sparrow-sign", "began_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "psbt_file": str(psbt_path), "checks": {}}
    began = time.monotonic()
    restart = lambda: LoopbackPort("regtest", more=["--wallet=real"])  # noqa: E731
    device = journey.Device(restart(), out, restart)
    record["boot_seconds"] = round(device.fresh(), 3)
    click = lambda text: device.command(json.dumps({"cmd": "click", "text": text}))  # noqa: E731
    screen = lambda: device.command(json.dumps({"cmd": "screen"}))  # noqa: E731
    card_drives.unlocked(click, device.command, journey.TEST_WORDS, screen)
    record["identity"] = device.control("!identity")
    record["status"] = device.control("!status")
    record["wallets"] = device.host("listwallets")
    record["fingerprint"] = device.host("fingerprint")
    # Sparrow writes the PSBT in its binary form ("psbt\xff..."), as the card of a Specter-DIY
    # holds it: the host of the legacy base64-encodes the bytes of the file before "sign "
    # (src/hosts/sd.py of the legacy). The same is done here for the line of the console.
    raw = psbt_path.read_bytes()
    record["file_bytes"] = len(raw)
    record["file_is_binary_psbt"] = raw[:5] == b"psbt\xff"
    psbt = base64.b64encode(raw).decode()
    record["psbt_chars"] = len(psbt)
    events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 60)
    shown = [event for event in events if event.get("event") == "screen"]
    first = shown[-1] if shown else {}
    record["review"] = {"screen": first.get("screen"), "popup": first.get("popup"), "title": first.get("title"),
                        "labels": first.get("labels"), "buttons": [b.get("text") for b in first.get("buttons") or []]}
    record["picture"] = (device.picture("review") or Path()).name
    buttons = record["review"]["buttons"]
    if "Next" in buttons or "Details" in buttons or "More" in buttons:
        for text in ("Details", "More", "Next"):
            if text in buttons:
                second = click(text)
                record["review_page_2"] = {"title": second.get("title"), "labels": second.get("labels"),
                                           "buttons": [b.get("text") for b in second.get("buttons") or []]}
                record["picture_2"] = (device.picture("review-page-2") or Path()).name
                break
    if "--cancel" in sys.argv[3:]:
        # the negative case: the user refuses on the panel; nothing may be signed
        events, ack = device.ask(json.dumps({"cmd": "click", "text": "Cancel"}), 60)
        answers = [event for event in events if event.get("event") == "host"]
        record["cancelled"] = {"ack": ack, "answers": [a.get("result") for a in answers],
                               "a_signed_psbt_was_written": False}
        record["seconds"] = round(time.monotonic() - began, 3)
        (out / "sign.json").write_text(json.dumps(record, indent=1))
        print(json.dumps({"cancelled": record["cancelled"]}))
        device.say("quit")
        device.port.send("quit")
        device.port.close()
        return 0
    events, ack = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 60)
    answers = [event for event in events if event.get("event") == "host"]
    record["ack_of_confirm"] = ack
    if not answers:
        record["error"] = f"no answer of the host after Confirm: {ack}"
        record["seconds"] = round(time.monotonic() - began, 3)
        (out / "sign.json").write_text(json.dumps(record, indent=1))
        print(json.dumps({"error": record["error"]}))
        return 1
    signed = answers[-1]["result"]
    record["signed_chars"] = len(signed)
    record["signed_prefix"] = signed[:12]
    record["signed_is_an_error"] = signed.startswith("error")
    (out / "signed.psbt").write_text(signed + "\n")
    record["seconds"] = round(time.monotonic() - began, 3)
    (out / "sign.json").write_text(json.dumps(record, indent=1))
    print(json.dumps({k: record.get(k) for k in ("boot_seconds", "wallets", "fingerprint", "psbt_chars",
                                                  "signed_chars", "signed_is_an_error", "error")}))
    device.say("quit")
    device.port.send("quit")
    device.port.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
