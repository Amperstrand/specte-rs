#!/usr/bin/env python3
"""Drive the wallet journeys on a device, and judge each of them from the host.

A journey is what a user does with the device, line by line over its console: the PIN is
set, the recovery phrase of the public test vector is entered, the fingerprint and the
master public key are asked of the device, a transaction is signed, a key is made on the
device. Nothing of a journey takes the device's word for itself:

- the fingerprint and the master public key of the recovered key are derived here, from the
  words, with the arithmetic of BIP-39 and BIP-32 as this file writes it (the point
  arithmetic is the `cryptography` module's);
- the signature is judged by a private node of Bitcoin Core, started for the run in a
  directory of its own and stopped after it: Core builds a transaction from the public key
  the device gave, and has to finalize what the device signed, take it to its mempool and
  mine it;
- the key made on the device is read from what the panel shows (a framebuffer dump, through
  `tesseract`), and the words have to derive to the key the device answers for and signs
  with.

A run writes what it saw to a directory: every line of the console, the pictures it took,
and one `journey.json` that says of each journey whether it passed, and what it measured.
The exit code is 0 when they all passed.

    python3 rust/board/tools/journey.py --loopback --real --out /tmp/journey
    python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted \\
        --image specte-board.bin --out evidence

`--loopback` is the device that is all console on the host, and `--real` gives it the real
wallet (`SPECTE_LOOPBACK` names a binary built beforehand: a release build is the one to
take). `--port` is the console of a board; `--booted` says its boot report is still to come
(the port was opened before the board was reset), and `--image` is the image the board is
expected to run, for `!identity` to be held against.

Needs Pillow for the pictures, `mnemonic` and `cryptography` for the derivation, `tesseract`
for the words, `bitcoind` and `bitcoin-cli` unless `--no-core` is given, and pyserial for a
board.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from console import ANSWER_OF, LoopbackPort, SerialPort, event_of, wait_for_boot  # noqa: E402
from fb import decode as decode_frame, framebuffer, to_image  # noqa: E402
from firmware import image_identity  # noqa: E402

# The public test vector of BIP-84: the words, and what its account is on testnet, m/84h/1h/0h.
TEST_WORDS = " ".join(["abandon"] * 11 + ["about"])
TEST_FINGERPRINT = "73c5da0a"
TEST_XPUB = (
    "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M"
)
PIN = "1234"
DONE = "\uf00c Done"
ACCOUNT = (84, 1, 0)  # m/84h/1h/0h
TPUB = 0x043587CF  # the version of a master public key on testnet
ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class JourneyError(Exception):
    """A journey could not be driven to its end."""


# The arithmetic of the keys, from the words to the master public key of the account.


def seed_of(words: str, passphrase: str = "") -> bytes:
    """The seed of BIP-39: 2048 rounds of PBKDF2-HMAC-SHA512 over the sentence."""
    sentence = unicodedata.normalize("NFKD", words).encode("utf-8")
    salt = ("mnemonic" + unicodedata.normalize("NFKD", passphrase)).encode("utf-8")
    return hashlib.pbkdf2_hmac("sha512", sentence, salt, 2048)


def compressed(key: int) -> bytes:
    """The public key of a private key, in its 33 bytes."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    public = ec.derive_private_key(key, ec.SECP256K1()).public_key()
    return public.public_bytes(Encoding.X962, PublicFormat.CompressedPoint)


def hash160(data: bytes) -> bytes:
    """RIPEMD-160 of SHA-256, as a Bitcoin address is made of."""
    ripemd = hashlib.new("ripemd160")
    ripemd.update(hashlib.sha256(data).digest())
    return ripemd.digest()


def child(key: int, chain: bytes, index: int) -> tuple[int, bytes]:
    """One step down of BIP-32 from a private key; hardened when the index has its top bit."""
    if index >= 0x80000000:
        data = b"\x00" + key.to_bytes(32, "big") + index.to_bytes(4, "big")
    else:
        data = compressed(key) + index.to_bytes(4, "big")
    digest = hmac.new(chain, data, "sha512").digest()
    return (int.from_bytes(digest[:32], "big") + key) % ORDER, digest[32:]


def base58(payload: bytes) -> str:
    """The payload with its checksum, in Base58: leading zero bytes are `1`s, as Bitcoin writes keys."""
    data = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    zeros = len(data) - len(data.lstrip(b"\0"))
    out = ""
    number = int.from_bytes(data, "big")
    while number:
        number, digit = divmod(number, 58)
        out = ALPHABET[digit] + out
    return "1" * zeros + out


def account_of(words: str, path: tuple[int, ...] = ACCOUNT) -> tuple[str, str]:
    """From the words to the master key's fingerprint and the account's master public key: every
    step of the path hardened, as BIP-84 has the account."""
    digest = hmac.new(b"Bitcoin seed", seed_of(words), "sha512").digest()
    key, chain = int.from_bytes(digest[:32], "big"), digest[32:]
    master = key
    for index in path:
        parent = key
        key, chain = child(key, chain, index | 0x80000000)
    return hash160(compressed(master))[:4].hex(), base58(
        TPUB.to_bytes(4, "big") + bytes([len(path)]) + hash160(compressed(parent))[:4]
        + (path[-1] | 0x80000000).to_bytes(4, "big") + chain + compressed(key)
    )


def self_check() -> None:
    """The arithmetic against the vector it claims to implement: it stops the run if it is wrong."""
    said = account_of(TEST_WORDS)
    if said != (TEST_FINGERPRINT, TEST_XPUB):
        raise JourneyError(f"the derivation of this file gives {said}, not the vector of BIP-84")


# The words on the panel.


def nearest(token: str, wordlist: list[str], wanted: int = 2) -> list[tuple[int, str]]:
    """The words of the list within `wanted` letters of the token, the nearest first."""
    if token in wordlist:
        return [(0, token)]
    found = []
    for word in wordlist:
        if abs(len(word) - len(token)) > wanted:
            continue
        distance = levenshtein(token, word)
        if distance <= wanted:
            found.append((distance, word))
    return sorted(found)


def levenshtein(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        nxt = [i]
        for j, cb in enumerate(b, 1):
            nxt.append(min(row[j] + 1, nxt[-1] + 1, row[j - 1] + (ca != cb)))
        row = nxt
    return row[-1]


NUMBERS = (0.05, 0.12)  # the column of the row numbers on the screen, as a share of the width
WORDS = (0.2, 0.85)  # the column of the words, to the right of them


def text_lines(picture: Path, columns: tuple[float, float] = NUMBERS) -> list[tuple[int, int]]:
    """Where the lines of a column are on a picture of the screen: the bands of rows that hold
    light pixels in it, top to bottom."""
    from PIL import Image

    image = Image.open(picture).convert("L")
    width, height = image.size
    column = image.crop((int(width * columns[0]), 0, int(width * columns[1]), height))
    lit = [max(column.crop((0, y, column.width, y + 1)).getdata()) > 96 for y in range(height)]
    bands, start = [], None
    for y, on in enumerate(lit + [False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            if y - start >= 8:
                bands.append((start, y))
            start = None
    return bands


def read_line(picture: Path, band: tuple[int, int], columns: tuple[float, float] = WORDS) -> str:
    """One line of the picture, read alone: a copy of its rows and column goes to `tesseract`,
    with the letters of the words as the only characters it may say."""
    from PIL import Image

    image = Image.open(picture)
    width, height = image.size
    box = (int(width * columns[0]), max(0, band[0] - 3), int(width * columns[1]), min(height, band[1] + 3))
    with tempfile.TemporaryDirectory(prefix="specte-line-") as directory:
        line = Path(directory) / "line.png"
        image.crop(box).resize(((box[2] - box[0]) * 3, (box[3] - box[1]) * 3)).save(line)
        said = subprocess.run(
            ["tesseract", str(line), "-", "--psm", "7", "-c", "tessedit_char_whitelist=abcdefghijklmnopqrstuvwxyz"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    return re.sub(r"[^a-z]", "", said.lower())


def phrase_lines(picture: Path) -> list[tuple[int, int]]:
    """The bands of a phrase's lines among the bands of a column: a run of 12, 15, 18, 21 or 24
    lines at even distances (the note over the list reaches into the column of the numbers)."""
    bands = text_lines(picture, NUMBERS)
    for count in (24, 21, 18, 15, 12):
        for first in range(len(bands) - count + 1):
            run = bands[first : first + count]
            steps = [b[0] - a[0] for a, b in zip(run, run[1:])]
            if max(steps) - min(steps) <= 2 and min(b[1] - b[0] for b in run) >= 8:
                return run
    raise JourneyError(f"{len(bands)} lines in the column of the numbers, none a phrase of BIP-39: {bands}")


def words_on(picture: Path) -> dict:
    """The recovery phrase the panel shows, read from a picture of it: the rows are found by
    the numbers beside them (a number to a word), and each line of the words' column is read
    alone. A word the reading got wrong by a letter or two is the wordlist's
    nearest, and the phrase has to carry the checksum of BIP-39: where it does not, the second
    nearest of each line is tried, one line at a time. What was read is said with the words,
    for a person to see."""
    from mnemonic import Mnemonic

    words = Mnemonic("english").wordlist
    bands = phrase_lines(picture)
    read = [read_line(picture, band) for band in bands]
    fixed = [[word for _, word in nearest(token, words)] for token in read]
    if not all(fixed):
        raise JourneyError(f"lines of the picture are not words of the list: {read}")
    for other in range(3):
        phrase = [candidates[min(other, len(candidates) - 1)] for candidates in fixed]
        if Mnemonic("english").check(" ".join(phrase)):
            return {"words": phrase, "read": read}
    raise JourneyError(f"the words read from the picture carry no checksum of BIP-39: {read}")


# Bitcoin Core, in a node of the run's own.


class Core:
    """A private node of Bitcoin Core on regtest, in a directory of its own: started for the
    run, stopped by `stop`, and gone with the process otherwise. The shared nodes of the bench
    are not touched. The `miner` wallet has coins; a wallet is made for each public key of the
    device."""

    def __init__(self, bitcoind: str):
        self.dir = Path(tempfile.mkdtemp(prefix="specte-journey-"))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.cli = ["bitcoin-cli", "-regtest", f"-datadir={self.dir}", f"-rpcport={self.port}"]
        self.node = subprocess.Popen(
            [bitcoind, "-regtest", f"-datadir={self.dir}", f"-rpcport={self.port}", "-listen=0", "-fallbackfee=0.00001"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            self._wait()
            self.call("createwallet", "miner")
            self.mine(101)
        except Exception:
            self.stop()
            raise
        self.wallets = 0

    def _wait(self, seconds: float = 60.0) -> None:
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            try:
                self.call("getblockchaininfo")
                return
            except JourneyError:
                time.sleep(0.2)
        raise JourneyError(f"the node of Core did not answer in {seconds} s")

    def call(self, *args: str, wallet: str | None = None) -> str:
        out = subprocess.run(
            self.cli + ([f"-rpcwallet={wallet}"] if wallet else []) + list(args),
            capture_output=True,
            text=True,
        )
        if out.returncode:
            raise JourneyError(f"Core refused {' '.join(args[:2])}: {out.stderr.strip()}")
        return out.stdout.strip()

    def ask(self, *args: str, wallet: str | None = None):
        return json.loads(self.call(*args, wallet=wallet))

    def mine(self, count: int) -> None:
        self.call("generatetoaddress", str(count), self.call("getnewaddress", wallet="miner"), wallet="miner")

    def fund(self, fingerprint: str, xpub: str) -> dict:
        """A wallet that watches the device's account, and a coin at its first address. Said:
        the wallet, the address and what it received."""
        self.wallets += 1
        name = f"device{self.wallets}"
        account = f"wpkh([{fingerprint}/84h/1h/0h]{xpub}"
        # a descriptor is imported with its checksum, and a checksum covers the whole
        # descriptor: the range and the single derivation have one each
        ranged = f"{account}/0/*)"
        self.call("createwallet", name, "true")
        self.call(
            "importdescriptors",
            json.dumps([{"desc": f"{ranged}#{self.ask('getdescriptorinfo', ranged)['checksum']}", "timestamp": 0}]),
            wallet=name,
        )
        first = f"{account}/0/0)"
        address = self.ask("deriveaddresses", f"{first}#{self.ask('getdescriptorinfo', first)['checksum']}")[0]
        self.call("sendtoaddress", address, "0.5", wallet="miner")
        self.mine(1)
        self.wallet = name
        return {"wallet": name, "address": address, "btc": self.call("getreceivedbyaddress", address, wallet=name)}

    def psbt(self) -> str:
        """A transaction of the device's coin: 0.4 to an address of the miner, the change to
        another (a wallet that only watches cannot make a change address of its own)."""
        coin = self.ask("listunspent", "1", wallet=self.wallet)[0]
        to = self.call("getnewaddress", wallet="miner")
        options = {"includeWatching": True, "changeAddress": self.call("getnewaddress", wallet="miner"), "subtractFeeFromOutputs": [0]}
        return self.ask(
            "walletcreatefundedpsbt",
            json.dumps([{"txid": coin["txid"], "vout": coin["vout"]}]),
            json.dumps([{to: 0.4}]),
            "0",
            json.dumps(options),
            wallet=self.wallet,
        )["psbt"]

    def judge(self, signed: str) -> dict:
        """Core on what the device signed: the PSBT finalized, the transaction taken to the
        mempool, broadcast, mined."""
        final = self.ask("finalizepsbt", signed, wallet=self.wallet)
        if not final["complete"]:
            return {"complete": False}
        accepted = self.ask("testmempoolaccept", json.dumps([final["hex"]]), wallet="miner")[0]["allowed"]
        txid = self.call("sendrawtransaction", final["hex"], wallet="miner")
        self.mine(1)
        # an output of the transaction is the miner's: the transaction is in its wallet's history
        seen = self.ask("gettransaction", txid, wallet="miner")
        return {"complete": True, "mempool": accepted, "txid": txid, "confirmations": seen["confirmations"]}

    def stop(self) -> None:
        try:
            self.call("stop")
            self.node.wait(timeout=60)
        except (JourneyError, subprocess.TimeoutExpired):
            self.node.kill()
        shutil.rmtree(self.dir, ignore_errors=True)


# The device over its console.


class Device:
    """A device over a console line: a line goes in, its events come out, and every byte of the
    exchange is written to the log of the run."""

    def __init__(self, port, out: Path, restart=None):
        self.port = port
        self.restart = restart
        self.out = out
        self.log = (out / "console.log").open("a", encoding="utf-8")
        self.pictures = 0

    def say(self, text: str) -> None:
        self.log.write(text + "\n")
        self.log.flush()

    def ask(self, line: str, timeout: float = 60.0) -> tuple[list[dict], dict | None]:
        """Send one line and return what answered: the events, and the acknowledgement (`None`
        for a control line, which answers with its event alone)."""
        self.say(f"> {line}")
        self.port.send(line)
        began = time.monotonic()
        events: list[dict] = []
        while time.monotonic() - began < timeout:
            raw = self.port.readline()
            if raw is None:
                continue
            event = event_of(raw)
            self.say(f"< {raw.decode('utf-8', errors='replace')}")
            if event is None:
                continue
            events.append(event)
            if (line in ANSWER_OF and event.get("event") == ANSWER_OF[line]) or event.get("event") == "ack":
                return events, event
        raise JourneyError(f"no answer to {line[:60]} in {timeout} s")

    def control(self, line: str) -> dict:
        """The event of a control line: `!status`, `!identity`."""
        events, _ = self.ask(line)
        return events[-1]

    def command(self, line: str, timeout: float = 60.0) -> dict:
        """A command driven to its acknowledgement; a refused one ends the journey."""
        events, ack = self.ask(line, timeout)
        assert ack is not None
        if not ack.get("ok"):
            raise JourneyError(f"{line[:80]} was refused: {ack.get('error')}")
        screens = [event for event in events if event.get("event") == "screen"]
        return screens[-1] if screens else {}

    def host(self, request: str, timeout: float = 60.0) -> str:
        """A request of the host that needs no user."""
        events, ack = self.ask(json.dumps({"cmd": "host", "request": request}), timeout)
        answers = [event for event in events if event.get("event") == "host"]
        if not answers:
            raise JourneyError(f"the device did not answer {request[:60]}: {ack}")
        return answers[-1]["result"]

    def picture(self, name: str) -> Path | None:
        """What the panel shows, as a PNG in the directory of the run; `None` when it cannot be
        read (said in the log)."""
        try:
            header, parts, _ = framebuffer(self.port)
            image = to_image(header, decode_frame(header, parts))
        except (SystemExit, KeyError, ValueError) as error:
            self.say(f"! the framebuffer could not be read: {error}")
            return None
        self.pictures += 1
        path = self.out / f"{self.pictures:02d}-{name}.png"
        image.save(path)
        return path

    def fresh(self, seconds: float = 120.0) -> float:
        """The device as it comes from a reset: its boot report and first screen read. Said:
        how long the boot took."""
        if self.restart is None:
            self.port.send("!reset")
        else:
            # the loopback ends with `!reset`, as a board would start over: a new one is started
            self.port.close()
            self.port = self.restart()
        began = time.monotonic()
        if not wait_for_boot(self.port, seconds):
            raise JourneyError(f"the device did not come up in {seconds} s")
        return time.monotonic() - began


def pin_and_enter(device: Device, way: str) -> dict:
    """A fresh device up to its key management menu, where a key is made or recovered."""
    for _ in range(2):
        device.command(json.dumps({"cmd": "pin", "value": PIN}))
    screen = device.command(json.dumps({"cmd": "click", "text": way}))
    return screen


def unlock_with(device: Device, words: str) -> dict:
    """The key management menu, the recovery screen, the words, `Done`."""
    pin_and_enter(device, "Enter recovery phrase")
    device.command(json.dumps({"cmd": "mnemonic", "value": words}))
    return device.command(json.dumps({"cmd": "click", "text": DONE}))


def key_of(device: Device) -> dict:
    """What the device says of its key."""
    return {
        "fingerprint": device.host("fingerprint"),
        "xpub": device.host(f"xpub m/84h/1h/0h"),
    }


def sign(device: Device, core: Core, evidence: dict) -> dict:
    """A transaction built by Core for the device's account, signed on the device by tapping
    `Confirm` as a user would, and judged by Core."""
    psbt = core.psbt()
    events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 120.0)
    shown = [event for event in events if event.get("event") == "screen"]
    evidence["confirmation"] = shown[-1] if shown else None
    if shown and shown[-1].get("popup"):
        evidence["confirmation_picture"] = str(device.picture("confirmation") or "")
    taps = 0
    while not any(event.get("event") == "host" for event in events):
        if taps >= 8:
            raise JourneyError("eight taps of Confirm, and the request is still waiting")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
        taps += 1
    evidence["taps"] = taps + 1
    signed = [event for event in events if event.get("event") == "host"][-1]["result"]
    if signed.startswith("error"):
        raise JourneyError(f"the device refused to sign: {signed}")
    evidence["signed_bytes"] = len(signed)
    return core.judge(signed)


# The journeys.


def journey_recover(device: Device, core: Core | None, out: Path) -> dict:
    """The test vector is recovered, and the device says of the key what the host derives."""
    record = {"name": "recover"}
    began = time.monotonic()
    fingerprint, xpub = account_of(TEST_WORDS)
    unlock_with(device, TEST_WORDS)
    said = key_of(device)
    record["checks"] = {
        "fingerprint_is_the_vectors": said["fingerprint"] == fingerprint == TEST_FINGERPRINT,
        "xpub_is_derived_here": said["xpub"] == xpub,
        "xpub_is_the_vectors": said["xpub"] == TEST_XPUB,
    }
    record["said"] = said
    if core is not None:
        record["funded"] = core.fund(fingerprint, xpub)
        record["signed"] = sign(device, core, record)
        record["checks"]["core_finalized"] = record["signed"]["complete"]
        record["checks"]["core_mempool"] = record["signed"].get("mempool", False)
        record["checks"]["core_mined"] = record["signed"].get("confirmations", 0) >= 1
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_generate(device: Device, core: Core | None, out: Path) -> dict:
    """A key made on the device, from what the panel shows to a signature Core accepts."""
    record = {"name": "generate"}
    began = time.monotonic()
    device.fresh()
    screen = pin_and_enter(device, "Generate new key")
    picture = device.picture("recovery-phrase")
    if picture is None:
        raise JourneyError("the panel with the words could not be read")
    read = words_on(picture)
    fingerprint, xpub = account_of(" ".join(read["words"]))
    device.command(json.dumps({"cmd": "click", "text": DONE}))
    said = key_of(device)
    record["words"] = read["words"]
    record["read"] = read["read"]
    record["picture"] = picture.name
    record["checks"] = {
        "fingerprint_is_derived_from_the_words": said["fingerprint"] == fingerprint,
        "xpub_is_derived_from_the_words": said["xpub"] == xpub,
    }
    record["said"] = said
    if core is not None:
        record["funded"] = core.fund(fingerprint, xpub)
        record["signed"] = sign(device, core, record)
        record["checks"]["core_finalized"] = record["signed"]["complete"]
        record["checks"]["core_mempool"] = record["signed"].get("mempool", False)
        record["checks"]["core_mined"] = record["signed"].get("confirmations", 0) >= 1
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_again(device: Device, first: str) -> dict:
    """A key made a second time is another key: the entropy is not a constant."""
    record = {"name": "again"}
    began = time.monotonic()
    device.fresh()
    pin_and_enter(device, "Generate new key")
    device.command(json.dumps({"cmd": "click", "text": DONE}))
    said = key_of(device)
    record["said"] = said
    record["checks"] = {"another_key": said["fingerprint"] != first}
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_reset(device: Device) -> dict:
    """After a reset the device is fresh: nothing of the key is kept."""
    record = {"name": "reset"}
    began = time.monotonic()
    record["boot_seconds"] = round(device.fresh(), 3)
    first = device.command(json.dumps({"cmd": "screen"}))
    locked = device.host("fingerprint")
    record["first_screen"] = first.get("screen")
    record["said"] = {"fingerprint": locked}
    record["checks"] = {
        "asks_for_a_pin": "PinScreen" in str(first.get("screen")),
        "nothing_of_a_key_is_answered": locked.startswith("error"),
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def passed(record: dict) -> bool:
    return all(record.get("checks", {"ok": False}).values())


def run(args, port) -> dict:
    """The journeys on a console that is open, each judged, all of it written to `args.out`.
    A board whose boot report is still to come (`args.booted`) is read as it boots first.
    The console is closed at the end. Said: the report."""
    restart = (lambda: LoopbackPort("regtest", more=["--wallet=real"] if args.real else None)) if args.loopback else None
    device = Device(port, args.out, restart)
    core = None
    report = {
        "began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "target": "loopback" if args.loopback else args.port,
        "journeys": [],
    }

    def done(record: dict, note: str = "") -> None:
        record["ok"] = passed(record)
        report["journeys"].append(record)
        print(f"- {record['name']}: {'PASS' if record['ok'] else 'FAIL'} in {record.get('seconds', 0)} s{note}", flush=True)

    try:
        if args.port and args.booted:
            if not wait_for_boot(device.port, 180.0):
                raise JourneyError("the board did not come up in 180 s")
        identity = device.control("!identity")
        report["identity"] = identity
        report["status_at_start"] = device.control("!status")
        checks = {name: name in identity for name in ("board", "wallet", "crypto", "entropy", "renderer")}
        if "image" in identity:
            report["image_expected"] = image_identity(args.image) if args.image else None
            checks["unit_agrees_with_the_model"] = identity.get("image_unit") == "PASS"
            if report["image_expected"] is not None:
                checks["image_is_the_file"] = (
                    identity["image"].get("bytes") == report["image_expected"]["bytes"]
                    and identity["image"].get("crc32") == report["image_expected"]["crc32"]
                )
        if args.real or args.port:
            checks["has_the_real_wallet"] = identity.get("wallet") is True and identity.get("crypto") == "specte-wallet"
        if args.port and identity.get("entropy") != "stm32-rng":
            checks["entropy_of_the_chip"] = False
        done({"name": "identity", "checks": checks, "seconds": 0, "said": identity})
        if not all(checks.values()):
            raise JourneyError("the device is not the one this run is for")
        if not args.no_core:
            core = Core(args.bitcoind)

        record = journey_recover(device, core, args.out)
        record["status_after"] = device.control("!status")
        done(record)
        if not record["ok"]:
            raise JourneyError("the recovered key is not what it should be")

        done(journey_reset(device))

        record = journey_generate(device, core, args.out)
        record["status_after"] = device.control("!status")
        done(record, f": {record['said']['fingerprint']}")
        if not record["ok"]:
            raise JourneyError("the key made on the device is not what its words say")

        done(journey_again(device, record["said"]["fingerprint"]))
    except (JourneyError, KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"!! {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        if core is not None:
            core.stop()
        device.port.close()
        device.log.close()
        report["ok"] = "error" not in report and all(j["ok"] for j in report["journeys"])
        (args.out / "journey.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"{'PASS' if report['ok'] else 'FAIL'}: journey.json and console.log are in {args.out}", flush=True)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive the wallet journeys on a device, and judge them from the host.")
    parser.add_argument("--loopback", action="store_true", help="the device that is all console on the host")
    parser.add_argument("--real", action="store_true", help="with the real wallet (needs --loopback)")
    parser.add_argument("--port", help="a board's console, as tools/console.py takes it")
    parser.add_argument("--booted", action="store_true", help="the boot report of the board is still to come")
    parser.add_argument("--image", type=Path, help="the image the board is expected to run")
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "specte-journey")
    parser.add_argument("--no-core", action="store_true", help="no signature is judged by Bitcoin Core")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    args = parser.parse_args()
    if args.loopback == bool(args.port):
        parser.error("one of --loopback or --port")
    if args.real and not args.loopback:
        parser.error("--real is for --loopback")
    try:
        self_check()
    except JourneyError as error:
        print(f"!! {error}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    more = ["--wallet=real"] if args.real else None
    port = LoopbackPort("regtest", more=more) if args.loopback else SerialPort(args.port, 115200)
    return 0 if run(args, port)["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
