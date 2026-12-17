#!/usr/bin/env python3
"""Sparrow Desktop and the Rust device sharing one FAT card image, through the menu of the device.

  python3 rust/board/tools/sparrow_card.py --sparrow /path/to/Sparrow --out /path/to/evidence

Runs six steps in regtest with the public test mnemonic (abandon x11 + about, fingerprint 73c5da0a):
  1. Device unlocks on loopback (--wallet=real --sd=<card.img>) and saves 73c5da0a-84h-1h-0h.txt.
     With --smartcard <relay socket> the key is a Satochip's behind the relay (the test vector is
     written through the device where the card has no seed).
  2. Sparrow Desktop (under Xvfb, connected to a private regtest bitcoind) imports that file via
     File -> Import Wallet -> Specter DIY -> Import File... and derives the first receive address.
  3. Bitcoin Core funds that address (1.0 BTC); Sparrow builds a 0.5 BTC spend and saves its PSBT
     as Base64 (File -> Save PSBT -> As Base64...) onto the card image.
  4. On the device: Open SD card file -> sparrow.psbt -> review -> Confirm -> writes
     sparrow.signed.73c5da0a.psbt back to the card image.
  5. Sparrow loads sparrow.signed.73c5da0a.psbt from the card, finalizes it and broadcasts it.
  6. Bitcoin Core judges: transaction in mempool and mined, spending the funding output, exact
     byte-for-byte match with finalizepsbt on the signed file the device wrote to the card.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import card_drives  # noqa: E402
import journey  # noqa: E402
import sdcard  # noqa: E402
from console import LoopbackPort, wait_for_boot  # noqa: E402

FIRST_RECEIVING_ADDRESS = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"
RPC_USER = "sp"
RPC_PASS = "sp"
REQUIRED_TOOLS = ("bitcoind", "bitcoin-cli", "Xvfb", "xdotool", "import", "tesseract", "mkfs.vfat", "mcopy", "fsck.fat")


class StepError(RuntimeError):
    def __init__(self, step: int, message: str):
        super().__init__(f"step {step}: {message}")
        self.step = step
        self.detail = message


def sparrow_config(rpc_port: int, rpc_user: str = RPC_USER, rpc_pass: str = RPC_PASS) -> dict:
    return {
        "mode": "ONLINE",
        "serverType": "BITCOIN_CORE",
        "coreServer": f"http://127.0.0.1:{rpc_port}",
        "coreAuthType": "USERPASS",
        "coreAuth": f"{rpc_user}:{rpc_pass}",
        "useLegacyCoreWallet": False,
        "checkNewVersions": False,
        "showLoadingLog": False,
        "loadRecentWallets": False,
        "groupByAddress": True,
        "hideAmounts": False,
        "validateDerivationPaths": True,
        "bitcoinUnit": "BTC",
    }


def check_prereqs(sparrow_bin: str | None) -> list[str]:
    missing: list[str] = []
    if not sparrow_bin or not Path(sparrow_bin).is_file():
        missing.append("Sparrow (--sparrow or SPARROW_BIN)")
    for tool in REQUIRED_TOOLS:
        if shutil.which(tool) is None:
            missing.append(tool)
    return missing


def pick_free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def pick_free_display(start: int = 90, limit: int = 120) -> str:
    for num in range(start, limit):
        if not Path(f"/tmp/.X11-unix/X{num}").exists() and not Path(f"/tmp/.X{num}-lock").exists():
            return f":{num}"
    raise RuntimeError(f"no free X display in :{start}..:{limit - 1}")


def norm_ocr(text: str) -> str:
    return text.lower().translate(str.maketrans("oisl", "0151"))


def ocr_words(png_path: Path, crop: tuple[int, int, int, int] | None = None, invert: bool = False) -> list[dict]:
    from PIL import Image, ImageOps

    upscaled = png_path.with_suffix(".2x.png")
    im = Image.open(png_path)
    ox, oy = 0, 0
    if crop:
        ox, oy = crop[0], crop[1]
        im = im.crop(crop)
    if invert:
        im = ImageOps.invert(im.convert("RGB"))
    im.resize((im.width * 2, im.height * 2), Image.LANCZOS).save(upscaled)
    try:
        res = subprocess.run(["tesseract", str(upscaled), "stdout", "--psm", "6", "tsv"], capture_output=True, text=True)
    finally:
        upscaled.unlink(missing_ok=True)
    words: list[dict] = []
    for line in res.stdout.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) >= 12 and parts[11].strip():
            left = ox + int(parts[6]) // 2
            top = oy + int(parts[7]) // 2
            width = int(parts[8]) // 2
            height = int(parts[9]) // 2
            words.append({
                "text": parts[11].strip(),
                "left": left,
                "top": top,
                "width": width,
                "height": height,
                "cx": left + width // 2,
                "cy": top + height // 2,
            })
    return words


def find_phrase(
    words: list[dict],
    phrase: str,
    *,
    y_min: int = 0,
    y_max: int = 99999,
    x_min: int = 0,
    x_max: int = 99999,
    row_exclude: str | tuple[str, ...] | None = None,
) -> tuple[int, int, tuple[int, int, int, int]] | None:
    tokens = phrase.lower().split()
    filtered = [w for w in words if y_min <= w["cy"] <= y_max and x_min <= w["cx"] <= x_max]
    ex_list = [row_exclude] if isinstance(row_exclude, str) else list(row_exclude or [])
    for idx in range(len(filtered) - len(tokens) + 1):
        seg = filtered[idx : idx + len(tokens)]
        if not all(tokens[j] in seg[j]["text"].lower() for j in range(len(tokens))):
            continue
        if max(w["cy"] for w in seg) - min(w["cy"] for w in seg) > 22:
            continue
        if ex_list:
            row_y = seg[0]["cy"]
            row_txt = " ".join(w["text"].lower() for w in words if abs(w["cy"] - row_y) <= 18)
            if any(ex.lower() in row_txt for ex in ex_list):
                continue
        x1 = min(w["left"] for w in seg)
        x2 = max(w["left"] + w["width"] for w in seg)
        y1 = min(w["top"] for w in seg)
        y2 = max(w["top"] + w["height"] for w in seg)
        return ((x1 + x2) // 2, (y1 + y2) // 2, (x1, y1, x2, y2))
    return None


def find_filename(
    words: list[dict],
    filename: str,
    *,
    x_min: int = 160,
    y_min: int = 80,
    cutoff: float = 0.72,
) -> tuple[int, int, tuple[int, int, int, int]] | None:
    target = norm_ocr(filename)
    best = None
    best_score = 0.0
    for w in words:
        if w["cx"] < x_min or w["cy"] < y_min:
            continue
        cand = norm_ocr(w["text"])
        box = (w["left"], w["top"], w["left"] + w["width"], w["top"] + w["height"])
        if cand == target:
            return (w["cx"], w["cy"], box)
        score = difflib.SequenceMatcher(None, target, cand).ratio()
        if score > best_score:
            best_score = score
            best = (w["cx"], w["cy"], box)
    return best if best_score >= cutoff else None


def judge_transaction(
    *,
    raw_hex: str,
    tx_verbose: dict,
    finalized: dict,
    fund_txid: str,
    recipient_addr: str,
    expected_btc: float = 0.5,
) -> dict:
    if not finalized.get("complete"):
        raise StepError(6, "finalizepsbt reported complete=False on the device's signed PSBT")
    if raw_hex != finalized.get("hex"):
        raise StepError(6, "broadcast transaction bytes differ from finalizepsbt(signed_psbt)")
    vins = tx_verbose.get("vin") or []
    if not vins or vins[0].get("txid") != fund_txid:
        raise StepError(6, f"input txid mismatch: got {vins[0].get('txid') if vins else None}, expected {fund_txid}")
    witness = vins[0].get("txinwitness") or []
    if len(witness) != 2:
        raise StepError(6, f"expected 2 witness items (sig, pubkey), got {len(witness)}")
    vouts = tx_verbose.get("vout") or []
    paid = [
        o for o in vouts
        if (o.get("scriptPubKey") or {}).get("address") == recipient_addr
        and abs(float(o.get("value", 0.0)) - expected_btc) < 1e-8
    ]
    if not paid:
        raise StepError(6, f"recipient output {expected_btc} BTC to {recipient_addr} not found in vout")
    if int(tx_verbose.get("confirmations", 0)) < 1 or not tx_verbose.get("blockhash"):
        raise StepError(6, "transaction is not confirmed in a mined block")
    return {
        "txid": tx_verbose["txid"],
        "blockhash": tx_verbose["blockhash"],
        "confirmations": tx_verbose["confirmations"],
        "bytes": len(raw_hex) // 2,
        "exact_match_with_device_psbt": True,
        "input_txid": vins[0]["txid"],
        "input_vout": vins[0]["vout"],
        "witness_lengths": [len(bytes.fromhex(item)) for item in witness],
        "outputs": [
            {"value": o["value"], "address": (o.get("scriptPubKey") or {}).get("address")}
            for o in vouts
        ],
    }


def _kill_group(proc: subprocess.Popen | None, sig: int) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), sig)
    except ProcessLookupError:
        pass


class RegtestNode:
    def __init__(self, datadir: Path, rpc_port: int, log_path: Path):
        self.datadir = datadir
        self.rpc_port = rpc_port
        self.datadir.mkdir(parents=True, exist_ok=True)
        self.cli = [
            "bitcoin-cli",
            "-regtest",
            f"-datadir={self.datadir}",
            f"-rpcport={self.rpc_port}",
            f"-rpcuser={RPC_USER}",
            f"-rpcpassword={RPC_PASS}",
        ]
        self._log = log_path.open("w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [
                "bitcoind",
                "-regtest",
                f"-datadir={self.datadir}",
                f"-rpcport={self.rpc_port}",
                "-rpcbind=127.0.0.1",
                "-rpcallowip=127.0.0.1",
                f"-rpcuser={RPC_USER}",
                f"-rpcpassword={RPC_PASS}",
                "-txindex=1",
                "-server=1",
                "-fallbackfee=0.0002",
                "-listen=0",
                "-dnsseed=0",
            ],
            stdout=self._log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self._wait_ready()
        self.call("createwallet", "miner")
        self.miner_addr = self.call("-rpcwallet=miner", "getnewaddress")
        self.call("-rpcwallet=miner", "generatetoaddress", "110", self.miner_addr)

    def _wait_ready(self, timeout: float = 30.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            res = subprocess.run(self.cli + ["getblockchaininfo"], capture_output=True, text=True)
            if res.returncode == 0:
                return
            time.sleep(0.2)
        raise RuntimeError(f"bitcoind on 127.0.0.1:{self.rpc_port} did not become ready")

    def call(self, *args: str) -> str:
        res = subprocess.run(self.cli + list(args), capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"bitcoin-cli {' '.join(args[:2])} failed: {res.stderr.strip()}")
        return res.stdout.strip()

    def ask(self, *args: str):
        return json.loads(self.call(*args))

    def mine(self, count: int = 1) -> list[str]:
        return self.ask("-rpcwallet=miner", "generatetoaddress", str(count), self.miner_addr)

    def stop(self) -> None:
        subprocess.run(self.cli + ["stop"], capture_output=True, text=True)
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _kill_group(self.proc, signal.SIGTERM)
            time.sleep(1.0)
            _kill_group(self.proc, signal.SIGKILL)
        self._log.close()


class SparrowDesktop:
    def __init__(
        self,
        sparrow_bin: str,
        sparrow_home: Path,
        xdg_data: Path,
        card_dir: Path,
        shots_dir: Path,
        rpc_port: int,
        display: str,
        logs_dir: Path,
    ):
        self.card_dir = card_dir
        self.shots_dir = shots_dir
        self.display = display
        (sparrow_home / "regtest").mkdir(parents=True, exist_ok=True)
        xdg_data.mkdir(parents=True, exist_ok=True)
        shots_dir.mkdir(parents=True, exist_ok=True)
        (sparrow_home / "regtest" / "config").write_text(json.dumps(sparrow_config(rpc_port), indent=2), encoding="utf-8")

        self._xvfb_log = (logs_dir / "xvfb.log").open("w", encoding="utf-8")
        self.xvfb = subprocess.Popen(
            ["Xvfb", display, "-screen", "0", "1400x900x24", "-nolisten", "tcp"],
            stdout=self._xvfb_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        time.sleep(1.5)
        self.env = {**os.environ, "DISPLAY": display, "XDG_DATA_HOME": str(xdg_data)}
        self._sp_log = (logs_dir / "sparrow.log").open("w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sparrow_bin, "-n", "regtest", "-d", str(sparrow_home)],
            cwd=str(card_dir),
            env=self.env,
            stdout=self._sp_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.main_win = self._wait_connected()

    def _run(self, cmd: list[str], check: bool = False) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, check=check)

    def list_windows(self) -> list[tuple[str, str, int, int, int, int]]:
        res = self._run(["xdotool", "search", "--onlyvisible", "--name", "."])
        windows = []
        for wid in res.stdout.split():
            name = self._run(["xdotool", "getwindowname", wid]).stdout.strip()
            geom = self._run(["xdotool", "getwindowgeometry", "--shell", wid]).stdout
            vals = dict(line.split("=", 1) for line in geom.splitlines() if "=" in line)
            windows.append((
                wid,
                name,
                int(vals.get("X", 0)),
                int(vals.get("Y", 0)),
                int(vals.get("WIDTH", 0)),
                int(vals.get("HEIGHT", 0)),
            ))
        return windows

    def shot(self, name: str) -> tuple[Path, list[dict]]:
        path = self.shots_dir / f"{name}.png"
        self._run(["import", "-window", "root", str(path)], check=True)
        return path, ocr_words(path)

    def click(self, x: int, y: int, wait: float = 0.8) -> None:
        self._run(["xdotool", "mousemove", str(x), str(y), "click", "1"], check=True)
        time.sleep(wait)

    def focus(self, wid: str) -> None:
        self._run(["xdotool", "windowfocus", "--sync", wid])
        time.sleep(0.2)

    def key(self, spec: str, wait: float = 0.3) -> None:
        self._run(["xdotool", "key", spec], check=True)
        time.sleep(wait)

    def type_text(self, text: str, delay: int = 10, wait: float = 0.3) -> None:
        self._run(["xdotool", "type", "--delay", str(delay), text], check=True)
        time.sleep(wait)

    def sidebar_tab(self, png_path: Path, label: str, step: int) -> tuple[int, int, tuple[int, int, int, int]]:
        win = self.main_win
        crop = (win[2], win[3] + 55, win[2] + 200, win[3] + win[5] - 30)
        words = ocr_words(png_path, crop=crop, invert=True)
        pt = find_phrase(words, label)
        if not pt:
            raise StepError(step, f"Sparrow sidebar tab {label!r} not found")
        return pt

    def _wait_connected(self, attempts: int = 45) -> tuple[str, str, int, int, int, int]:
        for _ in range(attempts):
            wins = [w for w in self.list_windows() if w[1] == "Sparrow"]
            if wins:
                _, words = self.shot("_wait_connected")
                if find_phrase(words, "Connected to"):
                    return wins[0]
            time.sleep(0.5)
        raise StepError(2, "Sparrow did not connect to regtest Bitcoin Core")

    def pick_file(self, before_wids: set[str], filename: str, step: int, *, save_mode: bool = False) -> None:
        dlg = None
        for _ in range(30):
            new_w = [w for w in self.list_windows() if w[0] not in before_wids]
            if new_w:
                dlg = new_w[-1]
                break
            time.sleep(0.25)
        if not dlg:
            raise StepError(step, f"file dialog did not appear for {filename}")
        self.focus(dlg[0])
        _, words = self.shot(f"_dlg_step{step}_open")
        dir_label = self.card_dir.name
        pt_dir = find_phrase(words, dir_label, x_max=180)
        if save_mode:
            if pt_dir:
                self.click(pt_dir[0], pt_dir[1], 0.6)
            _, words2 = self.shot(f"_dlg_step{step}_dir")
            pt_name = find_phrase(words2, "Name", y_max=120)
            if pt_name:
                self.click(pt_name[2][2] + 80, pt_name[1], 0.3)
            else:
                self.focus(dlg[0])
            self.key("ctrl+a", 0.2)
            self.type_text(filename, delay=10, wait=0.4)
            _, words3 = self.shot(f"_dlg_step{step}_typed")
            pt_save = find_phrase(words3, "Save", y_min=700) or find_phrase(words3, "Save", y_max=80)
            if pt_save:
                self.click(pt_save[0], pt_save[1], 1.5)
            else:
                self.key("Return", 1.5)
        else:
            if not pt_dir:
                raise StepError(step, f"sidebar entry {dir_label!r} not found in file dialog")
            self.click(pt_dir[0], pt_dir[1], 0.8)
            _, words2 = self.shot(f"_dlg_step{step}_dir")
            pt_file = find_filename(words2, filename, x_min=160)
            if not pt_file:
                raise StepError(step, f"file {filename!r} not found in file dialog")
            self.click(pt_file[0], pt_file[1], 0.4)
            pt_open = find_phrase(words2, "Open", y_min=700)
            if not pt_open:
                raise StepError(step, "Open button not found in file dialog")
            self.click(pt_open[0], pt_open[1], 1.5)

    def stop(self) -> None:
        _kill_group(self.proc, signal.SIGTERM)
        _kill_group(self.xvfb, signal.SIGTERM)
        time.sleep(1.0)
        _kill_group(self.proc, signal.SIGKILL)
        _kill_group(self.xvfb, signal.SIGKILL)
        self._sp_log.close()
        self._xvfb_log.close()


def step1_device_export(dev: journey.Device, card_img: Path, card_dir: Path,
                        via_card: bool = False) -> tuple[str, bytes]:
    click = lambda text: dev.command(json.dumps({"cmd": "click", "text": text}))
    screen = lambda: dev.command(json.dumps({"cmd": "screen"}))
    if via_card:
        # The key is the card's (`--smartcard`): past its PIN the device is at its main menu
        # where the card has a seed, and at the menu that asks for one where it has none. The
        # words are written through the device then, as `satochip_journey.py --provision` does.
        card_drives.enter_the_pin(dev.command)
        if not card_drives.main_menu(screen()):
            click("Enter recovery phrase")
            dev.command(json.dumps({"cmd": "mnemonic", "value": journey.TEST_WORDS}))
            click(card_drives.DONE)
            if not card_drives.main_menu(screen()):
                raise StepError(1, "the card was not given the test vector")
    else:
        card_drives.unlocked(click, dev.command, journey.TEST_WORDS, screen)
    alert = card_drives.to_single_key_save(click, dev.command)
    dev.picture("step1-export-saved")
    card_drives.back_from_single_key(click, screen)
    export_name = f"{journey.TEST_FINGERPRINT}-84h-1h-0h.txt"
    if alert.get("title") != "Saved!" or export_name not in (alert.get("message") or ""):
        raise StepError(1, f"unexpected export alert: {alert}")
    fsck_rc, fsck_out = sdcard.fsck(card_img)
    if fsck_rc != 0:
        raise StepError(1, f"fsck.fat failed after export: {fsck_out}")
    data = sdcard.get(card_img, export_name, card_dir / export_name)
    return export_name, data


def step2_sparrow_import(ui: SparrowDesktop, export_name: str, expected_addr: str) -> Path:
    _, words = ui.shot("_step2-connected")
    pt_file = find_phrase(words, "File", y_max=90)
    if not pt_file:
        raise StepError(2, "File menu not found")
    ui.click(pt_file[0], pt_file[1], 0.6)
    _, words = ui.shot("_step2-file-menu")
    pt_imp = find_phrase(words, "Import Wallet")
    if not pt_imp:
        raise StepError(2, "Import Wallet menu item not found")
    ui.click(pt_imp[0], pt_imp[1], 1.0)

    win = ui.main_win
    cx, cy = win[2] + win[4] // 2, win[3] + win[5] // 2
    ui._run(["xdotool", "mousemove", str(cx), str(cy)])
    pt_sdiy = None
    words = []
    for _ in range(10):
        for _ in range(10):
            ui._run(["xdotool", "click", "5"])
            time.sleep(0.03)
        time.sleep(0.4)
        _, words = ui.shot("_step2-import-list")
        pt_sdiy = find_phrase(words, "Specter DIY", row_exclude="Multisig")
        if pt_sdiy:
            break
    if not pt_sdiy:
        raise StepError(2, "Specter DIY row not found in Import Wallet list")
    pt_btn = find_phrase(words, "Import File", y_min=pt_sdiy[1] - 25, y_max=pt_sdiy[1] + 45)
    if not pt_btn:
        raise StepError(2, "Import File button not found on Specter DIY row")
    before = {w[0] for w in ui.list_windows()}
    ui.click(pt_btn[0], pt_btn[1], 0.5)
    ui.pick_file(before, export_name, 2)

    _, words = ui.shot("step2-01-import-ready")
    pt_type = find_phrase(words, "Native Segwit")
    if not pt_type:
        raise StepError(2, "Native Segwit (P2WPKH) selector not shown after loading file")
    pt_do_imp = find_phrase(words, "Import", y_min=pt_type[1] - 25, y_max=pt_type[1] + 25, row_exclude="File")
    if not pt_do_imp:
        raise StepError(2, "Import confirm button not found")
    ui.click(pt_do_imp[0], pt_do_imp[1], 1.2)

    _, words = ui.shot("_step2-wallet-name")
    pt_has = find_phrase(words, "Has existing")
    if pt_has and find_phrase(words, "starting from"):
        ui.click(pt_has[2][0] - 14, pt_has[1], 0.5)
        _, words = ui.shot("_step2-wallet-name-unchecked")
    pt_create = find_phrase(words, "Create Wallet")
    if not pt_create:
        raise StepError(2, "Create Wallet button not found")
    ui.click(pt_create[0], pt_create[1], 1.2)

    _, words = ui.shot("_step2-password")
    pt_nopw = find_phrase(words, "No Password", y_min=450)
    if not pt_nopw:
        raise StepError(2, "No Password button not found")
    ui.click(pt_nopw[0], pt_nopw[1], 2.5)
    open_png, _ = ui.shot("_step2-wallet-open")

    pt_addr = ui.sidebar_tab(open_png, "Addresses", 2)
    ui.click(pt_addr[0], pt_addr[1], 1.0)
    _, w_addr = ui.shot("step2-02-addresses")
    addr_text = norm_ocr(" ".join(w["text"] for w in w_addr))
    if norm_ocr(expected_addr[4:20]) not in addr_text:
        raise StepError(2, f"expected address {expected_addr} not visible on Sparrow Addresses tab")
    return open_png


def step3_fund_and_build_psbt(
    node: RegtestNode,
    ui: SparrowDesktop,
    open_png: Path,
    recv_addr: str,
    card_dir: Path,
    card_img: Path,
    psbt_name: str = "sparrow.psbt",
) -> tuple[str, str, bytes]:
    fund_txid = node.call("-rpcwallet=miner", "sendtoaddress", recv_addr, "1.0")
    node.mine(1)

    pt_tx = ui.sidebar_tab(open_png, "Transactions", 3)
    ui.click(pt_tx[0], pt_tx[1], 1.0)
    seen = False
    for _ in range(25):
        _, w_tx = ui.shot("_wait_balance")
        txt = " ".join(w["text"] for w in w_tx)
        if "1.00000000" in txt or "1 BTC" in txt:
            seen = True
            break
        time.sleep(1.5)
    if not seen:
        raise StepError(3, "Sparrow did not show the 1.0 BTC funding balance")
    funded_png, _ = ui.shot("step3-01-funded")

    pt_send = ui.sidebar_tab(funded_png, "Send", 3)
    ui.click(pt_send[0], pt_send[1], 1.0)
    _, w_send = ui.shot("_step3-send")
    recipient_addr = node.call("-rpcwallet=miner", "getnewaddress")

    ui.focus(ui.main_win[0])
    pt_pay = find_phrase(w_send, "Pay to")
    pt_lbl = find_phrase(w_send, "Label")
    pt_amt = find_phrase(w_send, "Amount")
    if not (pt_pay and pt_lbl and pt_amt):
        raise StepError(3, "Send form fields (Pay to / Label / Amount) not found")
    ui.click(pt_pay[2][2] + 120, pt_pay[1], 0.3)
    ui.type_text(recipient_addr, delay=8)
    ui.click(pt_lbl[2][2] + 120, pt_lbl[1], 0.3)
    ui.type_text("sparrow-card-e2e", delay=8)
    ui.click(pt_amt[2][2] + 80, pt_amt[1], 0.3)
    ui.type_text("0.5", delay=12, wait=0.8)
    _, w_filled = ui.shot("_step3-send-filled")

    pt_ct = find_phrase(w_filled, "Create Transaction")
    if not pt_ct:
        raise StepError(3, "Create Transaction button not found")
    ui.click(pt_ct[0], pt_ct[1], 1.5)
    _, w_created = ui.shot("_step3-created")

    pt_fin = find_phrase(w_created, "Finalize Transaction")
    if not pt_fin:
        raise StepError(3, "Finalize Transaction button not found")
    ui.click(pt_fin[0], pt_fin[1], 1.5)
    _, w_finalized = ui.shot("_step3-ready-to-save")

    pt_file = find_phrase(w_finalized, "File", y_max=90)
    if not pt_file:
        raise StepError(3, "File menu not found on transaction view")
    ui.click(pt_file[0], pt_file[1], 0.6)
    _, w_menu = ui.shot("_step3-file-menu")
    pt_save_psbt = find_phrase(w_menu, "Save PSBT")
    if not pt_save_psbt:
        raise StepError(3, "Save PSBT menu item not found")
    ui._run(["xdotool", "mousemove", str(pt_save_psbt[0]), str(pt_save_psbt[1])])
    time.sleep(0.8)
    _, w_sub = ui.shot("step3-02-save-psbt-base64")
    pt_b64 = find_phrase(w_sub, "As Base64")
    if not pt_b64:
        raise StepError(3, "Save PSBT -> As Base64... menu item not found")

    before = {w[0] for w in ui.list_windows()}
    ui.click(pt_b64[0], pt_b64[1], 0.5)
    ui.pick_file(before, psbt_name, 3, save_mode=True)
    ui.shot("_step3-psbt-saved")

    saved = card_dir / psbt_name
    if not saved.is_file():
        raise StepError(3, f"Sparrow did not write {psbt_name} in {card_dir}")
    psbt_bytes = saved.read_bytes()
    if not psbt_bytes.startswith(b"cHNi"):
        raise StepError(3, f"expected base64 PSBT starting with cHNi, got {psbt_bytes[:12]!r}")
    sdcard.put(card_img, psbt_name, psbt_bytes)
    fsck_rc, fsck_out = sdcard.fsck(card_img)
    if fsck_rc != 0:
        raise StepError(3, f"fsck.fat failed after writing {psbt_name}: {fsck_out}")
    return fund_txid, recipient_addr, psbt_bytes


def step4_device_sign_on_card(
    dev: journey.Device,
    card_img: Path,
    card_dir: Path,
    psbt_name: str = "sparrow.psbt",
) -> tuple[str, bytes, dict]:
    click = lambda text: dev.command(json.dumps({"cmd": "click", "text": text}))
    listing = click("Open SD card file")
    dev.picture("step4-01-sd-list")
    buttons = [b.get("text") for b in listing.get("buttons") or []]
    if psbt_name not in buttons:
        raise StepError(4, f"{psbt_name} not listed under Open SD card file: {buttons}")

    review = click(psbt_name)
    dev.picture("step4-02-tx-review")
    if review.get("template") != "transaction":
        raise StepError(4, f"expected transaction review screen, got {review}")

    saved_prompt = click("Confirm")
    dev.picture("step4-03-signed-saved")
    signed_name = f"{psbt_name[:-5]}.signed.{journey.TEST_FINGERPRINT}.psbt"
    if saved_prompt.get("title") != "Success!" or signed_name not in (saved_prompt.get("message") or ""):
        raise StepError(4, f"unexpected post-sign prompt: {saved_prompt}")
    click("Cancel")

    fsck_rc, fsck_out = sdcard.fsck(card_img)
    if fsck_rc != 0:
        raise StepError(4, f"fsck.fat failed after device sign: {fsck_out}")
    signed_bytes = sdcard.get(card_img, signed_name, card_dir / signed_name)
    return signed_name, signed_bytes, {
        "list_buttons": buttons,
        "review_title": review.get("title"),
        "saved_title": saved_prompt.get("title"),
        "saved_message": saved_prompt.get("message"),
    }


def step5_sparrow_load_and_broadcast(ui: SparrowDesktop, signed_name: str) -> None:
    ui.focus(ui.main_win[0])
    _, words = ui.shot("_step5-before-load")
    pt_load = find_phrase(words, "Load Transaction")
    if not pt_load:
        raise StepError(5, "Load Transaction button not found")
    before = {w[0] for w in ui.list_windows()}
    ui.click(pt_load[0], pt_load[1], 0.5)
    ui.pick_file(before, signed_name, 5)
    time.sleep(1.5)
    _, w_loaded = ui.shot("step5-01-signed-loaded")
    pt_bcast = find_phrase(w_loaded, "Broadcast Transaction")
    if not pt_bcast:
        raise StepError(5, "Broadcast Transaction button not found after loading signed PSBT")
    ui.click(pt_bcast[0], pt_bcast[1], 2.0)
    ui.shot("step5-02-broadcast")


def step6_core_judge(
    node: RegtestNode,
    fund_txid: str,
    recipient_addr: str,
    signed_bytes: bytes,
    out_dir: Path,
    ui: SparrowDesktop | None = None,
) -> dict:
    mempool: list[str] = []
    for _ in range(25):
        mempool = node.ask("getrawmempool")
        if mempool:
            break
        time.sleep(0.5)
    if not mempool:
        raise StepError(6, "broadcast transaction did not reach Bitcoin Core mempool")
    txid = mempool[0]
    mined_blocks = node.mine(1)
    raw_hex = node.call("getrawtransaction", txid)
    tx_verbose = node.ask("getrawtransaction", txid, "true")
    finalized = node.ask("finalizepsbt", signed_bytes.decode("ascii").strip())
    verdict = judge_transaction(
        raw_hex=raw_hex,
        tx_verbose=tx_verbose,
        finalized=finalized,
        fund_txid=fund_txid,
        recipient_addr=recipient_addr,
    )

    if ui is not None:
        _, w_now = ui.shot("_post_mine")
        pt_tab = find_filename(
            [w for w in w_now if w["cy"] <= 130],
            f"{journey.TEST_FINGERPRINT}-84h-1h-0h",
            x_min=0,
            y_min=0,
        )
        if pt_tab:
            ui.click(pt_tab[0], pt_tab[1], 1.5)
            p_w, _ = ui.shot("_wallet_tab")
            try:
                pt_tx = ui.sidebar_tab(p_w, "Transactions", 6)
                ui.click(pt_tx[0], pt_tx[1], 2.0)
            except StepError:
                pass
            ui.shot("step6-01-sparrow-history")

    core_dir = out_dir / "core"
    core_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        f"fund_txid={fund_txid}",
        f"spend_txid={verdict['txid']}",
        f"blockhash={verdict['blockhash']}",
        f"mined_block={mined_blocks[0]}",
        f"confirmations={verdict['confirmations']}",
        f"raw_bytes={verdict['bytes']}",
        f"finalizepsbt_complete={finalized['complete']}",
        f"exact_byte_match={verdict['exact_match_with_device_psbt']}",
        f"input_0={verdict['input_txid']}:{verdict['input_vout']}",
        f"witness_lengths={verdict['witness_lengths']}",
        *[f"output_{i}={o['value']} {o['address']}" for i, o in enumerate(verdict["outputs"])],
        f"raw_hex={raw_hex}",
    ]
    (core_dir / "judge.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return verdict


@dataclass
class RunResult:
    ok: bool
    steps_completed: list[int] = field(default_factory=list)
    stopped_at: int | None = None
    error: str | None = None
    card_files: list[dict] = field(default_factory=list)
    step4: dict = field(default_factory=dict)
    verdict: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "steps_completed": self.steps_completed,
            "stopped_at": self.stopped_at,
            "error": self.error,
            "card_files": self.card_files,
            "step4": self.step4,
            "verdict": self.verdict,
        }


def _install_signal_handlers() -> tuple:
    prev_int = signal.getsignal(signal.SIGINT)
    prev_term = signal.getsignal(signal.SIGTERM)

    def _handle(signum, _frame):
        raise InterruptedError(f"interrupted by signal {signum}")

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    return prev_int, prev_term


def _restore_signal_handlers(prev: tuple) -> None:
    signal.signal(signal.SIGINT, prev[0])
    signal.signal(signal.SIGTERM, prev[1])


def run_e2e(
    *,
    sparrow_bin: str,
    out_dir: Path,
    rpc_port: int | None = None,
    display: str | None = None,
    keep_scratch: bool = False,
    smartcard: str | None = None,
) -> RunResult:
    missing = check_prereqs(sparrow_bin)
    if missing:
        raise RuntimeError("missing prerequisites: " + ", ".join(missing))

    out_dir.mkdir(parents=True, exist_ok=True)
    device_dir = out_dir / "device"
    sparrow_shots = out_dir / "sparrow"
    card_out = out_dir / "card"
    for d in (device_dir, sparrow_shots, card_out):
        d.mkdir(parents=True, exist_ok=True)

    scratch = Path(tempfile.mkdtemp(prefix="specte-sparrow-card-"))
    card_dir = scratch / "card-exchange"
    logs_dir = scratch / "logs"
    card_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    card_img = scratch / "card.img"
    sdcard.make(card_img, mib=4)

    result = RunResult(ok=False)
    port: LoopbackPort | None = None
    dev: journey.Device | None = None
    node: RegtestNode | None = None
    ui: SparrowDesktop | None = None
    active_step = 1
    prev_signals = _install_signal_handlers()
    try:
        active_step = 1
        more = ["--wallet=real", f"--sd={card_img}"]
        if smartcard:
            more.append(f"--smartcard={smartcard}")
        port = LoopbackPort("regtest", more=more)
        dev = journey.Device(port, device_dir)
        if not wait_for_boot(port, 30):
            raise StepError(1, "loopback device did not boot within 30 s")
        export_name, export_bytes = step1_device_export(dev, card_img, card_dir, via_card=bool(smartcard))
        (card_out / export_name).write_bytes(export_bytes)
        result.steps_completed.append(1)

        active_step = 2
        chosen_port = rpc_port if rpc_port is not None else pick_free_port()
        chosen_display = display if display is not None else pick_free_display()
        node = RegtestNode(scratch / "core", chosen_port, logs_dir / "bitcoind.log")
        ui = SparrowDesktop(
            sparrow_bin=sparrow_bin,
            sparrow_home=scratch / "sparrow-home",
            xdg_data=scratch / "xdg-data",
            card_dir=card_dir,
            shots_dir=sparrow_shots,
            rpc_port=chosen_port,
            display=chosen_display,
            logs_dir=logs_dir,
        )
        open_png = step2_sparrow_import(ui, export_name, FIRST_RECEIVING_ADDRESS)
        result.steps_completed.append(2)

        active_step = 3
        fund_txid, recipient_addr, psbt_bytes = step3_fund_and_build_psbt(
            node, ui, open_png, FIRST_RECEIVING_ADDRESS, card_dir, card_img
        )
        (card_out / "sparrow.psbt").write_bytes(psbt_bytes)
        result.steps_completed.append(3)

        active_step = 4
        signed_name, signed_bytes, step4_info = step4_device_sign_on_card(dev, card_img, card_dir)
        (card_out / signed_name).write_bytes(signed_bytes)
        result.step4 = step4_info
        result.card_files = [{"name": e.name, "size": e.size} for e in sdcard.list_(card_img)]
        result.steps_completed.append(4)

        active_step = 5
        step5_sparrow_load_and_broadcast(ui, signed_name)
        result.steps_completed.append(5)

        active_step = 6
        result.verdict = step6_core_judge(node, fund_txid, recipient_addr, signed_bytes, out_dir, ui=ui)
        result.steps_completed.append(6)
        result.ok = True
    except StepError as exc:
        result.stopped_at = exc.step
        result.error = exc.detail
        if ui is not None:
            try:
                ui.shot(f"failure-step{exc.step}")
            except Exception:
                pass
    except Exception as exc:
        result.stopped_at = active_step
        result.error = str(exc)
        if ui is not None:
            try:
                ui.shot(f"failure-step{active_step}")
            except Exception:
                pass
    finally:
        for tmp_png in sparrow_shots.glob("_*.png"):
            tmp_png.unlink(missing_ok=True)
        if dev is not None:
            try:
                dev.log.close()
            except Exception:
                pass
        if port is not None:
            try:
                port.send("quit")
            except Exception:
                pass
            try:
                port.close()
            except Exception:
                pass
        if ui is not None:
            ui.stop()
        if node is not None:
            node.stop()
        if not keep_scratch:
            shutil.rmtree(scratch, ignore_errors=True)
        _restore_signal_handlers(prev_signals)
        (out_dir / "result.json").write_text(json.dumps(result.to_dict(), indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="End-to-end Sparrow Desktop + Rust device over one FAT card image.")
    parser.add_argument("--sparrow", default=os.environ.get("SPARROW_BIN") or shutil.which("Sparrow"), help="Path to Sparrow Desktop binary")
    parser.add_argument("--out", type=Path, required=True, help="Directory for pictures, card artifacts, core/judge.txt, and result.json")
    parser.add_argument("--rpc-port", type=int, default=None, help="Loopback RPC port for private regtest bitcoind (default: free port)")
    parser.add_argument("--display", default=None, help="Xvfb display (default: first free :90..:119)")
    parser.add_argument("--smartcard", default=None,
                        help="Optional socket of a relay to a Satochip (satochip-tool serve --socket <path>): "
                             "the key of the wallet is the card's, not the device's own")
    parser.add_argument("--keep-scratch", action="store_true", help="Keep temporary Core/Sparrow/card-image scratch directory")
    args = parser.parse_args(argv)
    # the device takes the card as `--smartcard=unix:<path>`; a bare path is the same card
    smartcard = args.smartcard if (not args.smartcard or args.smartcard.startswith("unix:")) else f"unix:{args.smartcard}"

    missing = check_prereqs(args.sparrow)
    if missing:
        print("sparrow_card: missing prerequisites:", ", ".join(missing), file=sys.stderr)
        return 2

    res = run_e2e(
        sparrow_bin=args.sparrow,
        out_dir=args.out.resolve(),
        rpc_port=args.rpc_port,
        display=args.display,
        keep_scratch=args.keep_scratch,
        smartcard=smartcard,
    )
    print(json.dumps(res.to_dict(), indent=2))
    return 0 if res.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
