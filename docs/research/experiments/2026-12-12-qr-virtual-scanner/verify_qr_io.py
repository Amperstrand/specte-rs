#!/usr/bin/env python3
"""End-to-end verification of virtual QR scanner input and animated QR export (#201).

Runs both:
1. The compiled board loopback (`--wallet=real --clock=step`) over its synchronous
   event-paced console (`!identity`: `console: sync`, `clock: step`, `wallet: true`),
   exercising all three QR formats (Text `p<i>of<n>`, Legacy BCUR `UR:BYTES/...`,
   Crypto-psbt `UR:CRYPTO-PSBT/...` fountain), mid-scan conflict/unreadable refusal,
   review scrolling and details toggle, confirmation, `!fb` frame capture across 500 ms
   `tick` steps, dual-decoder QR reading (`zbarimg` + `zxingcpp`), independent Python
   reassembly (`base64`, legacy `bcur.py`, legacy `microur.decoder.URDecoder`), and
   independent PSBT/ECDSA verification via `embit`.
2. The Slint simulator (`specte-sim` with `SPECTER_WALLET=real`, `SPECTER_CLOCK=step`)
   over its GUI TCP port, verifying `scan`, `Confirm`, `tick`, and `screenshot` decoded
   by both `zbarimg` and `zxingcpp`.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image
import zxingcpp

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
LEGACY_COMMON = Path("/root/src/specter-diy/f469-disco/libs/common")

sys.path.insert(0, str(REPO / "rust" / "board" / "tools"))
sys.path.insert(0, str(LEGACY_COMMON))
sys.path.insert(0, str(LEGACY_COMMON / "embit" / "src"))

import fb as fb_tool  # noqa: E402
import bcur  # noqa: E402
from microur.encoder import UREncoder  # noqa: E402
from microur.decoder import URDecoder  # noqa: E402
from microur.util import cbor as ur_cbor  # noqa: E402
from embit import bip32, bip39, ec, hashes, psbt, script, transaction  # noqa: E402


class _MPBytesIO(io.BytesIO):
    """MicroPython BytesIO.write(buf, n) / readinto(buf, n) shim for CPython."""

    def write(self, b, n=None):
        return super().write(b[:n] if n is not None else b)

    def readinto(self, b, n=None):
        if n is None:
            return super().readinto(b)
        data = self.read(n)
        b[: len(data)] = data
        return len(data)


bcur.BytesIO = _MPBytesIO

WORDS = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
LOOPBACK_BIN = Path("/root/.cargo-target-specte-qr-io/x86_64-unknown-linux-gnu/debug/examples/loopback")
SIM_BIN = Path("/root/.cargo-target-specte-qr-io/debug/specte-sim")


def build_regtest_psbt() -> tuple[bytes, ec.PublicKey]:
    """Build a genuine 1-input, 17-output (16 payments + 1 change) regtest P2WPKH PSBT."""
    seed = bip39.mnemonic_to_seed(WORDS)
    root = bip32.HDKey.from_seed(seed)
    fp = root.my_fingerprint

    in_path = [84 | 0x80000000, 1 | 0x80000000, 0 | 0x80000000, 0, 0]
    in_key = root.derive(in_path)
    in_pub = in_key.key.get_public_key()
    in_spk = script.p2wpkh(in_pub)

    chg_path = [84 | 0x80000000, 1 | 0x80000000, 0 | 0x80000000, 1, 5]
    chg_key = root.derive(chg_path)
    chg_pub = chg_key.key.get_public_key()
    chg_spk = script.p2wpkh(chg_pub)

    outputs = []
    for i in range(16):
        sec = ec.PrivateKey(bytes([0x11 + i]) * 32)
        outputs.append(transaction.TransactionOutput(5_000_000 + i, script.p2wpkh(sec.get_public_key())))
    outputs.append(transaction.TransactionOutput(19_900_000, chg_spk))

    tx = transaction.Transaction(
        version=2,
        vin=[transaction.TransactionInput(hashes.double_sha256(b"\x01" * 32), 0, sequence=0xFFFFFFFD)],
        vout=outputs,
        locktime=0,
    )
    p = psbt.PSBT(tx)
    p.inputs[0].witness_utxo = transaction.TransactionOutput(100_000_000, in_spk)
    p.inputs[0].bip32_derivations[in_pub] = psbt.DerivationPath(fp, in_path)
    p.outputs[16].bip32_derivations[chg_pub] = psbt.DerivationPath(fp, chg_path)
    return p.serialize(), in_pub


def verify_signed_psbt(raw: bytes, in_pub: ec.PublicKey) -> None:
    """Independently parse signed PSBT and cryptographically verify its ECDSA signature via embit."""
    assert raw.startswith(b"psbt\xff"), "missing PSBT magic"
    parsed = psbt.PSBT.parse(raw)
    assert len(parsed.inputs) == 1
    assert in_pub in parsed.inputs[0].partial_sigs, "missing partial signature for input pubkey"
    sig_bytes = parsed.inputs[0].partial_sigs[in_pub]
    sighash_type = sig_bytes[-1]
    sig = ec.Signature.parse(sig_bytes[:-1])
    utxo = parsed.inputs[0].witness_utxo
    assert utxo is not None
    # P2WPKH scriptCode is OP_DUP OP_HASH160 <20-byte-hash> OP_EQUALVERIFY OP_CHECKSIG
    script_code = script.p2pkh(in_pub)
    sighash = parsed.tx.sighash_segwit(0, script_code, utxo.value, sighash_type)
    assert in_pub.verify(sig, sighash), "ECDSA signature failed verification in embit"


def decode_qr_both(png_path: Path) -> str:
    """Decode a QR image with both zbarimg (C) and zxingcpp (C++); fail if they disagree."""
    zbar = subprocess.run(
        ["/usr/bin/zbarimg", "--raw", "-q", str(png_path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    img = Image.open(png_path)
    zx_results = zxingcpp.read_barcodes(img)
    assert len(zx_results) == 1, f"zxingcpp found {len(zx_results)} barcodes in {png_path}"
    zx = zx_results[0].text.strip()
    assert zbar == zx, f"zbarimg vs zxingcpp mismatch on {png_path}:\n  zbar={zbar!r}\n  zx  ={zx!r}"
    assert zbar, f"empty QR decode on {png_path}"
    return zbar


def encode_text_parts(raw: bytes, chunk_size: int = 140) -> list[str]:
    b64 = base64.b64encode(raw).decode("ascii")
    chunks = [b64[i : i + chunk_size] for i in range(0, len(b64), chunk_size)]
    return [f"p{i + 1}of{len(chunks)} {c}" for i, c in enumerate(chunks)]


def encode_bcur_parts(raw: bytes, chunk_size: int = 140) -> list[str]:
    encoded_b, digest_b = bcur.bcur_encode(raw)
    encoded = encoded_b.decode("ascii").upper()
    digest = digest_b.decode("ascii").upper()
    chunks = [encoded[i : i + chunk_size] for i in range(0, len(encoded), chunk_size)]
    return [f"UR:BYTES/{i + 1}OF{len(chunks)}/{digest}/{c}" for i, c in enumerate(chunks)]


def encode_ur_parts(raw: bytes, part_len: int = 120) -> list[str]:
    enc = UREncoder(UREncoder.CRYPTO_PSBT, io.BytesIO(raw), part_len)
    out = []
    for _ in range(enc.seq_len):
        part = enc.next_part()
        if isinstance(part, bytes):
            part = part.decode("ascii")
        out.append(part.upper())
    return out


def decode_text_parts(frames: list[str]) -> bytes:
    parsed: dict[int, str] = {}
    total = None
    for f in frames:
        head, body = f.split(" ", 1)
        assert head.startswith("p") and "of" in head, f"bad Text part header: {head!r}"
        m_s, n_s = head[1:].split("of", 1)
        m, n = int(m_s), int(n_s)
        total = n if total is None else total
        assert n == total
        parsed[m] = body
    assert total is not None and len(parsed) == total
    joined = "".join(parsed[i] for i in range(1, total + 1))
    return base64.b64decode(joined)


def decode_bcur_parts(frames: list[str]) -> bytes:
    parsed: dict[int, str] = {}
    total = None
    digest = None
    for f in frames:
        parts = f.split("/")
        assert parts[0].upper() == "UR:BYTES", f"bad BCUR prefix: {f!r}"
        m_s, n_s = parts[1].upper().split("OF", 1)
        m, n = int(m_s), int(n_s)
        total = n if total is None else total
        digest = parts[2].upper() if digest is None else digest
        assert n == total and parts[2].upper() == digest
        parsed[m] = parts[3]
    assert total is not None and len(parsed) == total
    joined = "".join(parsed[i] for i in range(1, total + 1))
    return bytes(bcur.bcur_decode(joined.encode("ascii"), checksum=digest.encode("ascii")))


def decode_ur_parts(frames: list[str]) -> bytes:
    dec = URDecoder()
    done = False
    for f in frames:
        done = dec.read_part(io.BytesIO(f.encode("ascii")))
        if done:
            break
    assert done, f"URDecoder did not complete after {len(frames)} frames"
    with dec.result() as stream:
        return ur_cbor.read_bytes(stream)


class LoopbackClient:
    """Synchronous event-paced client for `loopback --wallet=real --clock=step`."""

    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            [str(LOOPBACK_BIN), "--wallet=real", "--clock=step"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert self.proc.stdin is not None and self.proc.stdout is not None
        banner = self.proc.stdout.readline().strip()
        assert "loopback" in banner, f"unexpected banner: {banner!r}"
        opening = json.loads(self.proc.stdout.readline())
        assert opening["event"] == "screen"

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=5)

    def send(self, line: str) -> list[dict]:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        events = []
        while True:
            raw = self.proc.stdout.readline()
            assert raw, "loopback closed stdout unexpectedly"
            ev = json.loads(raw)
            events.append(ev)
            if ev.get("event") in ("ack", "identity", "status"):
                return events

    def capture_fb(self, out_png: Path) -> None:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write("!fb\n")
        self.proc.stdin.flush()
        header = None
        parts: dict[int, str] = {}
        while True:
            raw = self.proc.stdout.readline()
            assert raw, "loopback closed during !fb"
            ev = json.loads(raw)
            kind = ev.get("event")
            if kind == "fb":
                if "part" in ev:
                    parts[int(ev["part"])] = ev["data"]
                else:
                    header = ev
            elif kind == "ack" and ev.get("cmd") == "fb":
                assert ev["ok"], f"!fb failed: {ev}"
                break
        assert header is not None
        frame = fb_tool.decode(header, parts)
        img = fb_tool.to_image(header, frame)
        img.save(out_png)


def run_loopback_journey(unsigned_psbt: bytes, in_pub: ec.PublicKey) -> dict:
    dev = LoopbackClient()
    try:
        ident = dev.send("!identity")[0]
        assert ident["console"] == "sync", ident
        assert ident["clock"] == "step", ident
        assert ident["wallet"] is True, ident
        assert ident["renderer"] == "embedded-graphics", ident

        # Boot -> set PIN -> recover synthetic mnemonic -> main menu
        for cmd in [
            {"cmd": "pin", "value": "1234"},
            {"cmd": "pin", "value": "1234"},
            {"cmd": "click", "text": "Enter recovery phrase"},
            {"cmd": "mnemonic", "value": WORDS},
            {"cmd": "click", "text": "\uf00c Done"},
        ]:
            evs = dev.send(json.dumps(cmd))
            assert evs[-1]["ok"], f"{cmd} failed: {evs}"

        cases = [
            ("text", encode_text_parts(unsigned_psbt, 140), decode_text_parts),
            ("legacy_bcur", encode_bcur_parts(unsigned_psbt, 140), decode_bcur_parts),
            ("crypto_psbt", encode_ur_parts(unsigned_psbt, 120), decode_ur_parts),
        ]
        summary = {"identity": ident, "formats": {}}
        signed_hashes: set[str] = set()

        for fmt_name, in_frames, reassemble in cases:
            open_evs = dev.send(json.dumps({"cmd": "click", "text": "Scan QR code"}))
            assert open_evs[-1]["ok"] and open_evs[0]["title"] == "Scanning..."

            for i, frame in enumerate(in_frames):
                if i == 1:
                    conflict = dev.send(json.dumps({"cmd": "scan", "frame": "abandon abandon about"}))
                    assert len(conflict) == 1 and conflict[0]["ok"] is False and conflict[0]["refused"] == "conflict"
                    bad = dev.send(json.dumps({"cmd": "scan", "frame": "UR:CRYPTO-HDKEY/LPADAOCF"}))
                    assert len(bad) == 1 and bad[0]["ok"] is False and bad[0]["refused"] == "unreadable"
                evs = dev.send(json.dumps({"cmd": "scan", "frame": frame}))
                assert evs[-1]["ok"], f"{fmt_name} frame {i}: {evs}"
                if i == 0 and fmt_name == "text":
                    assert evs[0]["labels"] == [f"Part 1 of {len(in_frames)}."], evs[0]
                    dev.capture_fb(HERE / "loopback-scan-progress.png")
                if i + 1 == len(in_frames):
                    assert evs[0]["template"] == "transaction", evs
                    assert evs[-1]["complete"] is True, evs

            # Review: slide down summary + toggle details
            slid = dev.send(json.dumps({"cmd": "slide", "rows": 5}))
            assert slid[-1]["ok"] and slid[-1]["moved"] == 5
            toggled = dev.send(json.dumps({"cmd": "click", "text": "toggle"}))
            assert toggled[-1]["ok"] and toggled[0]["template"] == "transaction"

            # Authorize & sign
            confirmed = dev.send(json.dumps({"cmd": "click", "text": "Confirm"}))
            assert all(e.get("event") != "host" for e in confirmed)
            assert confirmed[-1]["ok"] and confirmed[0]["template"] == "qr_alert"

            # Capture animated frames with !fb + 500ms tick
            decoded_frames: list[str] = []
            png_files: list[str] = []
            frame0_png = HERE / f"loopback-{fmt_name}-frame-1.png"
            dev.capture_fb(frame0_png)
            png_files.append(frame0_png.name)
            decoded_frames.append(decode_qr_both(frame0_png))

            # Advance clock 500ms at a time until we have all parts (plus 1 extra fountain frame for UR)
            tick1 = dev.send(json.dumps({"cmd": "tick", "ms": 500}))
            assert tick1[-1]["ok"], tick1
            total = int(tick1[-1]["of"])
            assert total > 1, f"{fmt_name}: expected multi-part animated export, got total={total}"
            frame2_png = HERE / f"loopback-{fmt_name}-frame-2.png"
            dev.capture_fb(frame2_png)
            png_files.append(frame2_png.name)
            decoded_frames.append(decode_qr_both(frame2_png))

            needed = total + 4 if fmt_name == "crypto_psbt" else total
            for k in range(3, needed + 1):
                tk = dev.send(json.dumps({"cmd": "tick", "ms": 500}))
                assert tk[-1]["ok"], tk
                assert int(tk[-1]["part"]) == k
                png_k = HERE / f"loopback-{fmt_name}-frame-{k}.png"
                dev.capture_fb(png_k)
                png_files.append(png_k.name)
                decoded_frames.append(decode_qr_both(png_k))

            # Reassemble independently & verify ECDSA signature via embit
            signed_raw = reassemble(decoded_frames)
            if fmt_name == "crypto_psbt":
                # Also verify true Luby-transform fountain recovery with frame 2 dropped
                dropped = [decoded_frames[0]] + decoded_frames[2:]
                assert decode_ur_parts(dropped) == signed_raw, "fountain recovery with dropped frame failed"
            verify_signed_psbt(signed_raw, in_pub)
            digest_hex = hashlib.sha256(signed_raw).hexdigest()
            signed_hashes.add(digest_hex)

            closed = dev.send(json.dumps({"cmd": "click", "text": "Close"}))
            assert closed[-1]["ok"] and closed[0]["template"] == "menu"

            summary["formats"][fmt_name] = {
                "in_frames": len(in_frames),
                "out_total": total,
                "captured_frames": len(decoded_frames),
                "pngs": png_files,
                "signed_psbt_bytes": len(signed_raw),
                "signed_psbt_sha256": digest_hex,
                "first_qr_prefix": decoded_frames[0][:32],
                "second_qr_prefix": decoded_frames[1][:32],
            }

        assert len(signed_hashes) == 1, f"formats produced different signed PSBTs: {signed_hashes}"
        return summary
    finally:
        dev.close()


def run_sim_check(unsigned_psbt: bytes, in_pub: ec.PublicKey) -> dict:
    """Verify `specte-sim` with SPECTER_WALLET=real SPECTER_CLOCK=step over TCP."""
    gui_port = 18787
    usb_port = 18789
    env = os.environ.copy()
    env.update({
        "SPECTER_WALLET": "real",
        "SPECTER_CLOCK": "step",
        "SPECTER_GUI_PORT": str(gui_port),
        "SPECTER_USB_PORT": str(usb_port),
        "SPECTER_RENDER": "1",
    })
    proc = subprocess.Popen(
        [str(SIM_BIN)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        sock = None
        for _ in range(50):
            try:
                sock = socket.create_connection(("127.0.0.1", gui_port), timeout=5)
                break
            except OSError:
                time.sleep(0.1)
        assert sock is not None, "could not connect to specte-sim"
        rfile = sock.makefile("r", encoding="utf-8")
        wfile = sock.makefile("w", encoding="utf-8")

        def send(obj: dict) -> list[dict]:
            wfile.write(json.dumps(obj) + "\n")
            wfile.flush()
            evs = []
            while True:
                line = rfile.readline()
                assert line, "specte-sim closed connection"
                ev = json.loads(line)
                evs.append(ev)
                if ev.get("event") == "ack":
                    return evs

        # Ask for initial screen event
        opening = send({"cmd": "screen"})[0]
        assert opening["event"] == "screen"

        for cmd in [
            {"cmd": "pin", "value": "1234"},
            {"cmd": "pin", "value": "1234"},
            {"cmd": "click", "text": "Enter recovery phrase"},
            {"cmd": "mnemonic", "value": WORDS},
            {"cmd": "click", "text": "\uf00c Done"},
            {"cmd": "click", "text": "Scan QR code"},
        ]:
            evs = send(cmd)
            assert evs[-1]["ok"], f"sim {cmd}: {evs}"

        parts = encode_text_parts(unsigned_psbt, 140)
        for i, p in enumerate(parts):
            evs = send({"cmd": "scan", "frame": p})
            assert evs[-1]["ok"], f"sim scan {i}: {evs}"
        assert send({"cmd": "click", "text": "Confirm"})[-1]["ok"]

        p1 = HERE / "sim-text-frame-1.png"
        assert send({"cmd": "screenshot", "path": str(p1)})[-1]["ok"]
        q1 = decode_qr_both(p1)

        tk = send({"cmd": "tick", "ms": 500})
        assert tk[-1]["ok"] and tk[-1]["part"] == 2
        total = int(tk[-1]["of"])
        p2 = HERE / "sim-text-frame-2.png"
        assert send({"cmd": "screenshot", "path": str(p2)})[-1]["ok"]
        q2 = decode_qr_both(p2)

        frames = [q1, q2]
        for k in range(3, total + 1):
            tk = send({"cmd": "tick", "ms": 500})
            assert tk[-1]["ok"] and tk[-1]["part"] == k
            pk = HERE / f"sim-text-frame-{k}.png"
            assert send({"cmd": "screenshot", "path": str(pk)})[-1]["ok"]
            frames.append(decode_qr_both(pk))

        signed_raw = decode_text_parts(frames)
        verify_signed_psbt(signed_raw, in_pub)
        wfile.write("quit\n")
        wfile.flush()
        sock.close()
        return {
            "out_total": total,
            "signed_psbt_bytes": len(signed_raw),
            "signed_psbt_sha256": hashlib.sha256(signed_raw).hexdigest(),
            "first_qr_prefix": q1[:32],
            "second_qr_prefix": q2[:32],
        }
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


def main() -> int:
    unsigned_psbt, in_pub = build_regtest_psbt()
    loopback = run_loopback_journey(unsigned_psbt, in_pub)
    sim = run_sim_check(unsigned_psbt, in_pub)
    assert sim["signed_psbt_sha256"] == loopback["formats"]["text"]["signed_psbt_sha256"], (
        "loopback and specte-sim signed PSBTs differ!"
    )
    report = {
        "unsigned_psbt_bytes": len(unsigned_psbt),
        "loopback": loopback,
        "sim": sim,
    }
    (HERE / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
