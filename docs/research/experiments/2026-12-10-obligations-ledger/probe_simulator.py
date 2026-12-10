#!/usr/bin/env python3
"""What the simulator answers in each of its builds: measured, not read (the obligations ledger, #145).

  tools/netns-exec .venv/bin/python docs/research/experiments/2026-12-10-obligations-ledger/probe_simulator.py \\
      --binary /path/to/specte-sim [--real] --words 12|24 --out answers.json

Starts the binary the way the harness starts it (RustSim of python/specter_harness/rust_sim.py:
the binary, SPECTER_NETWORK=regtest), with SPECTER_WALLET=real in its environment when --real is
given, which is what a run of tier B does. The device gets the PIN the stories give it and a key
recovered from public test words (BIP-84's vector for --words 12, BIP-39's last vector for
--words 24), then the host asks its requests.

Every answer is judged where the host can know it, against the derivation of
rust/board/tools/journey.py (hashlib, hmac and the arithmetic of secp256k1 in pure Python):
neither the Rust wallet nor the table of the recorded answers. What is not judged is written as
the device said it. The keys are those of the public vectors: nobody's.

The exit code is 0 when the questions were asked, whatever the answers were.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "rust" / "board" / "tools"))

from specter_harness.rust_sim import RustSim  # noqa: E402

import journey  # noqa: E402

PIN = "1234"
KEYS = {12: journey.TEST_WORDS, 24: journey.WORDS_24}
PSBT_PLACEHOLDER = "SIGNED-PSBT-PLACEHOLDER"


def story_request() -> tuple[str, str]:
    """The PSBT the story of a confirmed signature sends, and the PSBT the legacy answered."""
    stories = json.loads((ROOT / "spec" / "stories" / "legacy_v1.json").read_text(encoding="utf-8"))["stories"]
    step = next(s for s in stories if s["id"] == "host.sign_confirm")["steps"][-1]
    return step["request"], step["expect"]["response_psbt_sigs_like"]


def questions(words: str, ask_sign: bool) -> list[tuple[str, str, bool]]:
    sign = story_request()[0] if ask_sign else None
    table = [
        ("fingerprint", "fingerprint", False),
        ("xpub m/84h/1h/0h", "xpub m/84h/1h/0h", False),
        ("xpub m/44h/1h/0h", "xpub m/44h/1h/0h", False),
        ("xpub m/86h/1h/0h", "xpub m/86h/1h/0h", False),
        ("listwallets", "listwallets", False),
        ("getrandom 8", "getrandom 8", False),
        ("signmessage", "signmessage m/84h/1h/0h/0/0 ascii:hello from the host", True),
        ("slip77", "slip77", True),
        ("showaddr", "showaddr wpkh m/84h/1h/0h/0/0", True),
    ]
    if sign:
        table.append(("sign", sign, True))
    return table


def expected(words: str) -> dict:
    """What the host derives itself for the words."""
    fingerprint, xpub84 = journey.account_of(words, (84, 1, 0))
    return {
        "fingerprint": fingerprint,
        "xpub m/84h/1h/0h": xpub84,
        "xpub m/44h/1h/0h": journey.account_of(words, (44, 1, 0))[1],
        "showaddr": journey.address_of(xpub84, 0),
    }


def judge(name: str, answer: str, want: dict, sign_recorded: str) -> dict:
    """What the host can say of an answer: `ok`, `FAILS` or `not judged`, and why."""
    if name in want:
        return {"verdict": "ok" if answer == want[name] else "FAILS", "expected": want[name]}
    if name == "getrandom 8":
        length = "ok" if len(answer) == 16 and all(c in "0123456789abcdefABCDEF" for c in answer) else "FAILS"
        return {"verdict": length, "expected": "16 hexadecimal characters"}
    if name == "signmessage":
        return {"verdict": "not judged", "shape": f"{len(answer)} characters",
                "the_placeholder_of_87_A": answer == "A" * 87}
    if name == "sign":
        return {"verdict": "not judged", "a_psbt": answer.startswith("cHNidP8"),
                "the_placeholder_of_the_simulator": answer == PSBT_PLACEHOLDER,
                "the_psbt_the_legacy_answered": answer == sign_recorded, "characters": len(answer)}
    if name == "listwallets":
        try:
            return {"verdict": "not judged", "wallets": json.loads(answer)}
        except ValueError:
            return {"verdict": "not judged", "answer": answer[:200]}
    return {"verdict": "not judged", "characters": len(answer)}


def labels(ev: dict | None) -> list[str]:
    """The texts of the buttons of a screen event."""
    out = []
    for b in (ev or {}).get("buttons", []):
        out.append(b["text"] if isinstance(b, dict) else str(b))
    return out


def to_tap(ev: dict | None) -> str | None:
    """The label a user taps to confirm the panel: Confirm, else the key that closes or
    confirms it, in the order the device draws them."""
    for text in labels(ev):
        if text.endswith("Confirm") or text == "Continue":
            return text
    for text in ("OK", "\uf00c", "Close", "\uf053 Back", "\uf053"):
        if text in labels(ev):
            return text
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True, type=Path)
    ap.add_argument("--real", action="store_true", help="SPECTER_WALLET=real in the simulator's environment")
    ap.add_argument("--words", type=int, choices=(12, 24), default=12)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    words = KEYS[args.words]
    if args.real:
        os.environ["SPECTER_WALLET"] = "real"
    sign, sign_recorded = story_request()
    record = {
        "binary": str(args.binary), "binary_sha256": hashlib.sha256(args.binary.read_bytes()).hexdigest(),
        "SPECTER_WALLET": os.environ.get("SPECTER_WALLET"), "words": args.words, "answers": {},
        "panels": [],
    }
    want = expected(words)
    sim = RustSim(binary=args.binary)
    sim.start()
    try:
        gui = sim.gui
        seq = 0

        def screen(timeout: float = 20.0, quiet: float = 0.8) -> dict | None:
            """The last screen the device sent: what it sent since the call before is drained
            (a command's own screen comes back to the queue before its acknowledgement)."""
            nonlocal seq
            last = None
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                ev = gui.next_event(timeout=deadline - time.monotonic())
                if ev is None:
                    break
                if ev.get("event") == "screen" and ev.get("seq", 0) > seq:
                    last, seq = ev, ev["seq"]
                    deadline = min(deadline, time.monotonic() + quiet)
            return last

        def tap(text: str) -> None:
            gui.command({"cmd": "click", "text": text})

        gui.command({"cmd": "pin", "value": PIN})
        gui.command({"cmd": "pin", "value": PIN})
        menu = screen()
        tap("Enter recovery phrase")
        screen()
        gui.command({"cmd": "mnemonic", "value": words})
        shown = screen()
        done = next((b for b in labels(shown) if b.endswith("Done")), None)
        if done is None:
            raise RuntimeError(f"no Done on {shown}")
        tap(done)
        home = screen()
        record["home"] = {"screen": home.get("screen"), "title": home.get("title"),
                          "buttons": labels(home)} if home else None

        def confirm_panels() -> None:
            """Answer the panels a request opens as a user does, until none is left."""
            for _ in range(5):
                ev = screen(timeout=6.0)
                if ev is None:
                    return
                record["panels"].append({"screen": ev.get("screen"), "title": ev.get("title"),
                                         "labels": ev.get("labels"), "buttons": labels(ev)})
                label = to_tap(ev)
                if label is None:
                    return
                tap(label)

        for name, request, panel in questions(words, ask_sign=args.words == 12):
            began = time.monotonic()
            try:
                answer = sim.usb.query(request, before_response=confirm_panels if panel else None).decode()
                error = None
            except Exception as ex:  # noqa: BLE001 - written down as it happened
                answer, error = "", f"{type(ex).__name__}: {ex}"[:300]
            record["answers"][name] = {"request": request[:90], "answer": answer, "error": error,
                                       "milliseconds": round(1000 * (time.monotonic() - began)),
                                       **judge(name, answer, want, sign_recorded)}
    finally:
        sim.stop()
    args.out.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, a in record["answers"].items():
        print(f"{name:18s} {a['verdict']:10s} {a['answer'][:96] or a['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
