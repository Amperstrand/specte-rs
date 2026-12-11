#!/usr/bin/env python3
"""Every QR code the port shows, decoded twice and judged: the QR evidence of phase A (#138).

A moment is a screen with a `qrcode` row and the steps that take a fresh device, loaded with the
test mnemonic, to it. The moments are data (`MOMENTS`), and each step writes what it saw to a
directory, one JSON file per step and one PNG per moment and per side:

    python3 rust/board/tools/qr_evidence.py port   --loopback <the loopback, built with the real wallet> --out DIR
    python3 rust/board/tools/qr_evidence.py oracle --out DIR [--netns ~/specte-virt/bin/netns-exec]
    python3 rust/board/tools/qr_evidence.py expect --out DIR --embit-python <a Python with the legacy's embit>
    python3 rust/board/tools/qr_evidence.py table  --out DIR
    python3 rust/board/tools/qr_evidence.py all    --loopback <binary> --out DIR [the options above]

- `port`: the Rust port on its loopback (the device of `journey.py --loopback --real`), a fresh
  device per moment. At each moment it dumps the panel (`!fb`, decoded as `fb.py` does), asks
  the screen, decodes the whole panel and the card of the code's row with two decoders of
  different lineages, and measures the module size and the quiet zone from the pixels.
- `oracle`: the legacy firmware in its simulator (`LegacySim`, its screen on an Xvfb display),
  driven by the same steps through the harness, its screen captured and decoded the same way.
  It runs in a network namespace of its own, because the simulator's ports belong to other
  projects on a shared host: `--netns` names the command that makes the namespace.
- `expect`: what each payload must be, made by `qr_expectations.py` in a Python of its own, with
  the legacy's `embit`: nothing of the port computes it, and nothing of what the port computes is
  in it. The words are the public vectors (two are the constants of `journey.py`, the third is
  the second vector of BIP-39).

No device is asked to make a key, and no phrase but the public vectors is accepted: where a
moment reads the words of a panel (`("words", vector)`), what is read must be a public vector
(`only_a_public_vector`), or the run stops before anything of it is written or printed: a side's
pictures reach the directory of the evidence only when each of its moments is done (`publish`).
- `table`: the three joined, one line per moment with its verdict on each side.

The decoders are `zbarimg` (zbar) and `zxing-cpp` (its Python package `zxingcpp`). Neither is
the port's: the port encodes its codes itself (`mod qr` of `rust/model/src/lib.rs`), so a code
read here was read by something that does not know how it was made.

The verdicts: `equal` (the code says what the expectation says), `different` (both are kept side
by side), `no code` (the screen shows no code where one was expected), `not decoded` (a UR, or a
code in several frames of which every frame was read but the whole was not put together here),
`not reachable` (a note says the side cannot get there: no card, another network), `not reached`
(the steps were tried and did not get to the screen), `no expectation`. A line also says whether
the two decoders agree.

Needs what `journey.py` needs (Pillow, `zbarimg`, `tesseract`, `bitcoind` for the moments with a
transaction), `zxing-cpp`, and for the oracle the harness, the legacy tree with its built
simulator (`SPECTER_LEGACY_ROOT`), Xvfb and ImageMagick's `import`.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import contextlib
import hashlib
import importlib.metadata
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from console import wait_for_boot  # noqa: E402

import journey  # noqa: E402

NETNS_MARK = "SPECTER_QR_NETNS"
EVIDENCE = ROOT / "docs" / "research" / "experiments" / "2026-12-10-qr-evidence"
# the templates with a `qrcode` row
QR_TEMPLATES = ("qr_alert", "wallet_address", "xpub", "qr_with_sd")
PIN, DONE, OK, LEFT = journey.PIN, journey.DONE, journey.OK, journey.LEFT
NEXT = "\uf054"
TEST12, WORDS24 = journey.TEST_WORDS, journey.WORDS_24
CARD_FILE = "test.psbt"
# a frame of the legacy's simple animation: "p3of5 <the part of the payload>"
PART = re.compile(r"^p(\d+)of(\d+) (.*)$", re.S)
# The third public vector: the second of BIP-39 (the entropy 7f, sixteen times)
VECTOR2 = "legal winner thank year wave sausage worth useful legal winner thank yellow"
# The public vectors: the only recovery phrases this tool accepts. A device is never asked to
# make a key (its entropy makes a phrase that nobody has published), and a panel is read for
# words only to be held against one of these (`only_a_public_vector`).
PUBLIC_VECTORS = {"test12": TEST12, "words24": WORDS24, "vector2": VECTOR2}
THE_ERRORS = (journey.JourneyError, AssertionError, OSError, ValueError, subprocess.SubprocessError)


class NotAPublicVector(journey.JourneyError):
    """A panel showed a recovery phrase that is not one of the public vectors. The run stops:
    nothing of that run reaches the directory of the evidence, and the phrase is neither written
    nor printed, not even in the error."""


def only_a_public_vector(phrase: str, wanted: str) -> str:
    """`only_a_public_vector`, the guard of the tool: a phrase read from a panel must be one of
    the public vectors, word for word. Said: which one. Anything else raises `NotAPublicVector`,
    whose message names the vector wanted, never a word of the phrase."""
    said = " ".join(phrase.split()).lower()
    for name, vector in PUBLIC_VECTORS.items():
        if said == vector:
            return name
    raise NotAPublicVector(f"a panel does not show a public vector ({wanted} is wanted there): the run stops here")


# --------------------------------------------------------------------- the moments
# A step is a tuple. Its first word names a line of the console (`session.rs` of the device
# crate, `console.py`) and what the harness does the same thing on the legacy:
#   ("pin", "1234") ("click", "Close") ("mnemonic", <words>) ("key", "\uf00c")
#   ("type", <text>) ("digits", "0") ("host", <request>)
# Three steps are the tool's own:
#   ("words", vector)  the panel shows a recovery phrase, and it must be the public vector named:
#                     the panel is captured and read with tesseract, and what is read is held
#                     against the public vectors (`only_a_public_vector`). Another phrase stops
#                     the run before anything of it is written or printed
#   ("sign",)         the port only: a transaction of Core is asked of the device over the console
#                     and confirmed as a user would (`sign` of journey.py)
#   ("card", "psbt")  the oracle only: the transaction is written to the card of the simulator


def recovered(words: str) -> list[tuple]:
    """A fresh device up to its main menu with the words loaded."""
    return [("pin", PIN), ("pin", PIN), ("click", "Enter recovery phrase"), ("mnemonic", words), ("click", DONE)]


TO_XPUBS = [("click", "Master public keys")]
TO_DEFAULT = [("click", "Wallets"), ("click", "Default")]
TO_BIP85 = [("click", "Deterministic derivation (BIP-85)")]
TO_MNEMONIC_EXPORT = [("click", "Settings"), ("click", "Show recovery phrase"), ("click", "Confirm"), ("pin", PIN)]
TO_MNEMONIC_QR = TO_MNEMONIC_EXPORT + [("click", "Show as QR code")]

# the xpub screens: the name, the derivation, the entry of "Select the key", whether the entry
# lies under "Show more keys", and the journey of journey.py that passes there
XPUBS = [
    ("xpub.single", "m/84h/1h/0h", "Single key", False, "export"),
    ("xpub.native", "m/84h/1h/0h", "Single Native Segwit\nm/84h/1h/0h", True, "export-more"),
    ("xpub.taproot", "m/86h/1h/0h", "Single Taproot\nm/86h/1h/0h", True, "export-more"),
    ("xpub.nested", "m/49h/1h/0h", "Single Nested Segwit\nm/49h/1h/0h", True, "export-more"),
    ("xpub.multisig", "m/48h/1h/0h/2h", "Multisig", False, None),
]
# the screens of the BIP-85 app: the name, the entry of its menu, the steps after the index pad,
# the template of the screen with the code, and what the expectation is
BIP85 = [
    ("bip85.mnemonic12", "12-word mnemonic", [("click", "Show QR code")], "qr_alert", {"kind": "bip85_mnemonic", "words": 12}),
    ("bip85.mnemonic24", "24-word mnemonic", [("click", "Show QR code")], "qr_alert", {"kind": "bip85_mnemonic", "words": 24}),
    ("bip85.mnemonic18", "18-word mnemonic", [("click", "Show QR code")], "qr_alert", {"kind": "bip85_mnemonic", "words": 18}),
    ("bip85.wif", "WIF key (single private key)", [], "qr_with_sd", {"kind": "bip85_wif"}),
    ("bip85.xprv", "Master private key (xprv)", [], "qr_with_sd", {"kind": "bip85_xprv"}),
    ("bip85.entropy32", "Raw entropy (16-64 bytes)", [], "qr_with_sd", {"kind": "bip85_entropy", "bytes": 32}),
]
MNEMONIC_FORMATS = [("plain", "Plaintext"), ("seedqr", "SeedQR (digits)"), ("compact", "Compact SeedQR (binary)")]

# why a side cannot reach a moment
NO_CARD = ("not reachable on the loopback: it has no card, so `Open SD card file` answers `Host error: No matching "
           "files found on the SD card` (the card is #172, the lane `storage`)")
LIQUID_ONLY = "not reachable on regtest: the button is on the Liquid networks only (src/apps/blindingkeys/app.py:26-29)"
NO_CONSOLE_ALERT = ("not reachable from the console: the USB host answers with the signed PSBT itself and shows no "
                    "alert (src/hosts/usb.py:87-91). The legacy shows it as a code from its card host and its camera "
                    "host (`send_data`): the three moments `sd.psbt.*`")


def typed(path: tuple[int, ...]) -> list[tuple]:
    """A derivation typed on the keypad, as `type_derivation` of journey.py types it: a wrong digit
    goes in and leaves again, then a digit and `h` for every step, then OK."""
    steps = [("key", "9"), ("key", LEFT)]
    for step in path:
        steps += [("key", digit) for digit in str(step)] + [("key", "h")]
    return steps + [("key", OK)]


def xpub_moments() -> list[dict]:
    out = []
    for name, path, entry, more, journey_name in XPUBS:
        out.append({"name": name, "screen": "xpub", "journey": journey_name,
                    "steps": recovered(TEST12) + TO_XPUBS + ([("click", "Show more keys")] if more else []) + [("click", entry)],
                    "expect": {"kind": "xpub", "path": path, "words": "test12"},
                    "what": f"Master public keys > {entry.splitlines()[0]} ({path})"})
    out.append({"name": "xpub.custom", "screen": "xpub", "journey": "derivation",
                "steps": recovered(TEST12) + TO_XPUBS + [("click", "Enter custom derivation")] + typed(journey.CUSTOM),
                "expect": {"kind": "xpub", "path": "m/84h/1h/5h/7h", "words": "test12"},
                "what": "Master public keys > Enter custom derivation, typed on the keypad (m/84h/1h/5h/7h)"})
    out.append({"name": "xpub.words24", "screen": "xpub", "journey": "words24",
                "steps": recovered(WORDS24) + TO_XPUBS + [("click", "Single key")],
                "expect": {"kind": "xpub", "path": "m/84h/1h/0h", "words": "words24"},
                "what": "a phrase of 24 words recovered, then Master public keys > Single key (m/84h/1h/0h)"})
    # the screen of the journey `generate`, with a third public vector in the place of the key a
    # device makes: the tool never asks a device for a key of its own entropy
    out.append({"name": "xpub.vector2", "screen": "xpub", "journey": "generate",
                "steps": recovered(VECTOR2) + TO_XPUBS + [("click", "Single key")],
                "expect": {"kind": "xpub", "path": "m/84h/1h/0h", "words": "vector2"},
                "what": "the second vector of BIP-39 recovered (legal winner … yellow), then Master public keys > Single key: the screen of the journey `generate`"})
    return out


def bip85_moments() -> list[dict]:
    out = []
    for name, entry, after, screen, expect in BIP85:
        # the index pad opens first: OK takes its default, 0. The entropy asks the number of bytes too: OK takes 32
        pads = [("key", OK)] * (2 if "entropy" in name else 1)
        out.append({"name": name, "screen": screen, "journey": None,
                    "steps": recovered(TEST12) + TO_BIP85 + [("click", entry)] + pads + after,
                    "expect": {**expect, "words_of": "test12", "index": 0},
                    "what": f"Deterministic derivation (BIP-85) > {entry}, index 0" + (", 32 bytes" if "entropy" in name else "")})
    return out


def moments() -> list[dict]:
    """Every screen with a `qrcode` row that the port can reach on regtest, and how to get there."""
    out = xpub_moments()
    for index in range(3):
        out.append({"name": f"address.{index}", "screen": "wallet_address", "journey": None,
                    "steps": recovered(TEST12) + TO_DEFAULT + [("click", NEXT)] * index,
                    "expect": {"kind": "address", "path": "m/84h/1h/0h", "words": "test12", "index": index},
                    "what": f"Wallets > Default, receiving address #{index}"})
    out.append({"name": "wallet.export", "screen": "qr_alert", "journey": None,
                "steps": recovered(TEST12) + TO_DEFAULT + [("click", "\uf013 Settings"), ("click", "Export wallet descriptor"),
                                                           ("click", "Show QR code")],
                "expect": {"kind": "wallet_export", "words": "test12", "label": "Default"},
                "what": "Wallets > Default > Settings > Export wallet descriptor > Show QR code"})
    for form, label in MNEMONIC_FORMATS:
        # the plaintext moment reads the panel of the export screen first: it must show the vector
        to_export = TO_MNEMONIC_EXPORT + ([("words", "test12")] if form == "plain" else []) + [("click", "Show as QR code")]
        out.append({"name": f"mnemonic.{form}", "screen": "qr_alert", "journey": None,
                    "steps": recovered(TEST12) + to_export + [("click", label)],
                    "expect": {"kind": "mnemonic", "form": form, "words": "test12"},
                    "what": f"Settings > Show recovery phrase > Show as QR code > {label} (12 words)"})
    out.append({"name": "mnemonic24.plain", "screen": "qr_alert", "journey": None,
                "steps": recovered(WORDS24) + TO_MNEMONIC_QR + [("click", "Plaintext")],
                "expect": {"kind": "mnemonic", "form": "plain", "words": "words24"},
                "what": "Settings > Show recovery phrase > Show as QR code > Plaintext (24 words)"})
    out.append({"name": "mnemonic24.seedqr", "screen": "qr_alert", "journey": None,
                "steps": recovered(WORDS24) + TO_MNEMONIC_QR + [("click", "SeedQR (digits)")],
                "expect": {"kind": "mnemonic", "form": "seedqr", "words": "words24"},
                "what": "Settings > Show recovery phrase > Show as QR code > SeedQR (digits) (24 words)"})
    out.append({"name": "mnemonic24.compact", "screen": "qr_alert", "journey": None,
                "steps": recovered(WORDS24) + TO_MNEMONIC_QR + [("click", "Compact SeedQR (binary)")],
                "expect": {"kind": "mnemonic", "form": "compact", "words": "words24"},
                "what": "Settings > Show recovery phrase > Show as QR code > Compact SeedQR (binary) (24 words)"})
    out += bip85_moments()
    out.append({"name": "tx.signed", "screen": None, "journey": "recover", "oracle": NO_CONSOLE_ALERT,
                "port_steps": recovered(TEST12) + [("sign",)], "expect": {"kind": "signed_psbt"},
                "what": "a transaction of the device's account asked over the console (`sign <psbt>`) and confirmed"})
    for form, label in (("text", "Text"), ("crypto", "Crypto-psbt"), ("bcur", "Legacy BCUR")):
        out.append({"name": f"sd.psbt.{form}", "screen": None, "journey": None, "port": NO_CARD, "frames": 10, "every": 0.25,
                    "oracle_steps": recovered(TEST12) + [("card", "psbt"), ("click", "Open SD card file"), ("click", CARD_FILE),
                                                         ("click", "Confirm"), ("click", "Confirm"), ("click", label)],
                    "expect": {"kind": "signed_psbt"},
                    "what": f"the card: Open SD card file > {CARD_FILE} > Confirm > Show as QR code? > Confirm > {label}"})
    out.append({"name": "blinding.key", "screen": "qr_alert", "journey": None, "port": LIQUID_ONLY, "oracle": LIQUID_ONLY,
                "expect": None, "what": "Standard SLIP-77 blinding key (Liquid)"})
    return out


def steps_of(m: dict, side: str) -> list[tuple] | None:
    """The steps of a moment for one side: its own where it has them, the shared ones otherwise,
    and None where a note says the side cannot get there (`m[side]`)."""
    if m.get(side) is not None:
        return None
    if side == "port":
        return m.get("port_steps", m.get("steps"))
    return m.get("oracle_steps", m.get("steps", []))


# ---------------------------------------------------------------------- decoding
def zxing_version() -> str:
    try:
        return importlib.metadata.version("zxing-cpp")
    except importlib.metadata.PackageNotFoundError:
        return "?"


def read_zbar(path: Path) -> dict:
    """`zbarimg` on a picture: one payload per symbol it reads. `--raw`: the bytes of the symbol,
    as they are, with no name of the symbol before them and no charset converted."""
    done = subprocess.run(["zbarimg", "--raw", "-q", str(path)], capture_output=True, timeout=60)
    lines = [line for line in done.stdout.split(b"\n") if line.strip()]
    # zbarimg writes one symbol a line: a payload with a newline in it would be cut in two
    error = done.stderr.decode("utf-8", "replace").strip() if done.returncode not in (0, 1) else None
    return {"decoder": "zbarimg", "version": zbar_version(), "found": [
        {"text": line.decode("utf-8", "replace"), "hex": line.hex()} for line in lines], "error": error}


def zbar_version() -> str | None:
    done = subprocess.run(["zbarimg", "--version"], capture_output=True, timeout=20)
    return done.stdout.decode("utf-8", "replace").strip() or None


def read_zxing(image, harder: bool = False) -> dict:
    """`zxing-cpp` on a picture (a PIL image): what it reads, with the version and the error
    correction level of each symbol. The text is plain (nothing escaped) and the bytes are kept.
    `harder` is another binarizer and a denoising pass: tried only when the plain search reads
    nothing."""
    import zxingcpp  # the package zxing-cpp

    options = {"formats": zxingcpp.BarcodeFormat.QRCode, "text_mode": zxingcpp.TextMode.Plain}
    if harder:
        options.update(binarizer=zxingcpp.Binarizer.GlobalHistogram, try_denoise=True)
    found = []
    for code in zxingcpp.read_barcodes(image, **options):
        raw = bytes(code.bytes) if code.bytes is not None else None
        extra = code.extra if isinstance(code.extra, dict) else {}
        corner = code.position.top_left if code.position is not None else None
        found.append({"text": code.text, "hex": raw.hex() if raw is not None else None,
                      "version": extra.get("Version"), "ec_level": extra.get("ECLevel"), "mask": extra.get("DataMask"),
                      "content_type": str(code.content_type).split(".")[-1],
                      "at": [round(float(corner.x), 1), round(float(corner.y), 1)] if corner is not None else None})
    return {"decoder": "zxing-cpp", "version": zxing_version(), "harder": harder, "found": found, "error": None}


def _key(symbol: dict) -> bytes:
    """What a symbol says, as bytes: the bytes the decoder kept, else its text."""
    return bytes.fromhex(symbol["hex"]) if symbol.get("hex") is not None else symbol["text"].encode("utf-8", "replace")


def decode(image, path: Path | None) -> dict:
    """Both decoders on one picture, and whether they agree: the same symbols, as bytes."""
    zx = read_zxing(image)
    if not zx["found"]:
        harder = read_zxing(image, harder=True)
        zx = harder if harder["found"] else {**zx, "harder_tried": True}
    zbar = read_zbar(path) if path is not None else {
        "decoder": "zbarimg", "version": None, "found": [], "error": "no file to read"}
    said = [sorted(_key(symbol) for symbol in reading["found"]) for reading in (zbar, zx)]
    agree = "both read nothing" if not any(said) else ("agree" if said[0] == said[1] else "disagree")
    return {"zbar": zbar, "zxing": zx, "agree": agree}


# --------------------------------------------------------------------- measuring
def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    """The start and the end of every run of True flags."""
    out, start = [], None
    for i, on in enumerate(flags + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append((start, i))
            start = None
    return out


def longest(flags: list[bool]) -> tuple[int, int] | None:
    runs = _runs(flags)
    return max(runs, key=lambda run: run[1] - run[0]) if runs else None


def _width(run: tuple[int, int] | None) -> int:
    return run[1] - run[0] if run else 0


def _closed(flags: list[bool], gap: int) -> list[bool]:
    """The flags with every gap of `gap` or fewer closed: a line of one or two pixels does not
    cut a run in two."""
    out, start = list(flags), None
    for i, on in enumerate(out + [True]):
        if not on and start is None:
            start = i
        elif on and start is not None:
            for j in range(start, i):
                if i - start <= gap:
                    out[j] = True
            start = None
    return out


def find_card(image) -> tuple[int, int, int, int] | None:
    """The white card of the code in a picture of the panel: the widest run of rows in which the
    card's white (every channel at 250 or more) fills 64 pixels or more, and, in those rows, the
    widest run of columns in which it fills a quarter of the rows or more. The pictures of the
    legacy's code carry lines of one black pixel (the seams of its drawing), so a gap of two
    pixels or fewer is bridged. None where no card is drawn."""
    width, height = image.size
    px = image.load()
    rows = longest(_closed([sum(1 for x in range(0, width, 2) if min(px[x, y][:3]) >= 250) >= 32 for y in range(height)], 2))
    if rows is None:
        return None
    need = max(8, (rows[1] - rows[0]) // 8)
    cols = longest(_closed([sum(1 for y in range(rows[0], rows[1], 2) if min(px[x, y][:3]) >= 250) >= need for x in range(width)], 2))
    if cols is None:
        return None
    return cols[0], rows[0], cols[1], rows[1]


def find_symbol(image, card: tuple[int, int, int, int], version: int | None = None, corner: int = 12) -> dict | None:
    """The code inside its card, from the pixels: where the symbol is, how many pixels a module
    is, and the light margin of the card on each side of it, in pixels and in modules. The card
    has rounded corners (a radius of 10 on both sides), so the search starts `corner` pixels
    inside its box. The side of the symbol in modules is the decoder's (`version`: 17 + 4 of
    them) where it read one, else what the top edge of the finder pattern (seven modules) says."""
    inner = (card[0] + corner, card[1] + corner, card[2] - corner, card[3] - corner)
    if inner[2] <= inner[0] or inner[3] <= inner[1]:
        return None
    crop = image.crop(inner)
    px = crop.load()
    width, height = crop.size
    dark = [[max(px[x, y][:3]) < 96 for x in range(width)] for y in range(height)]
    top = next((y for y in range(height) if _width(longest(dark[y])) >= 5), None)
    if top is None:
        return None
    runs = _runs(dark[top])
    left, finder_px = runs[0][0], runs[0][1] - runs[0][0]
    side = runs[-1][1] - left  # the symbol is square: from the left finder to the right one
    count = 17 + 4 * version if version else max(1, round(side / (finder_px / 7)))
    margin = {"left": corner + left, "top": corner + top, "right": corner + width - runs[-1][1],
              "bottom": corner + height - top - side}
    return {"box": [inner[0] + left, inner[1] + top, inner[0] + left + side, inner[1] + top + side],
            "modules_px": side, "modules_a_side": count, "module_px": round(side / count, 3), "finder_px": finder_px,
            "margin_px": margin, "margin_modules": {name: round(px_ / (side / count), 2) for name, px_ in margin.items()}}


def version_of(decoded: dict | None) -> int | None:
    """The version of the symbol zxing-cpp read first, as a number."""
    found = ((decoded or {}).get("zxing") or {}).get("found") or []
    try:
        return int(found[0]["version"]) if found else None
    except (KeyError, TypeError, ValueError):
        return None


def measure(image, box: tuple[int, int, int, int] | None = None, decoded: dict | None = None) -> dict:
    """What a picture of a screen with a `qrcode` row shows: no card, a card with nothing in it,
    or a code. `box` is the box the template gives the row; the card is looked for in the whole
    picture, and said to lie in that box or not."""
    card = find_card(image)
    out = {"template_box": list(box) if box else None, "card": list(card) if card else None}
    if card is None:
        return {**out, "code": False, "why": "no white card is drawn on the panel"}
    inside = box is not None and box[0] <= card[0] and box[1] <= card[1] and card[2] <= box[2] and card[3] <= box[3]
    symbol = find_symbol(image, card, version_of(decoded))
    if symbol is None:
        return {**out, "code": False, "why": "a card is drawn, with nothing dark in it"}
    return {**out, "code": True, "card_in_template_box": inside, **symbol}


def qr_box(template: str | None, screens: dict | None = None) -> tuple[int, int, int, int] | None:
    """The box of the `qrcode` row of a template of `spec/screens.json`, as the picture's
    pixels know it (left, top, right, bottom), if the template has such a row. The spec writes a
    box as `[x, y, w, h]` in the 480x800 frame."""
    if screens is None:
        screens = json.loads((ROOT / "spec" / "screens.json").read_text())["screens"]
    for widget in (screens.get(template) or {}).get("widgets", []):
        if widget.get("type") == "qrcode":
            x, y, w, h = widget["box"]
            return x, y, x + w, y + h
    return None


# -------------------------------------------------------------------- the steps
FIELDS = {"pin": "value", "click": "text", "mnemonic": "value", "key": "value", "type": "value", "digits": "value",
          "host": "request"}


def line_of(step: tuple) -> str:
    """The line of the console that does one step on the port."""
    kind, *rest = step
    if kind not in FIELDS:
        raise ValueError(f"not a line of the console: {step}")
    return json.dumps({"cmd": kind, FIELDS[kind]: rest[0]})


def harness_step(session, step: tuple) -> None:
    """The same step on the legacy, through the harness (`DeviceSession`)."""
    kind, *rest = step
    {"pin": session.enter_pin, "click": session.click, "mnemonic": session.enter_mnemonic, "key": session.press_key,
     "type": session.type_text, "digits": session.enter_digits, "host": session.host_query}[kind](*rest)


def brief(event: dict) -> dict:
    """Of a screen event: what tells the screen apart."""
    labels = [label if isinstance(label, str) else label.get("text") for label in event.get("labels", [])]
    return {"template": event.get("template"), "screen": event.get("screen"), "title": event.get("title"),
            "note": event.get("note"), "message": event.get("message"), "labels": labels[:6],
            "buttons": [button.get("text") for button in event.get("buttons", [])]}


def told(steps: list[tuple]) -> list[list]:
    """The steps as they are written down: the words of a mnemonic are not repeated."""
    return [list(step) if step[0] != "mnemonic" else ["mnemonic", f"<{len(step[1].split())} words>"] for step in steps]


def png_of(path: Path) -> dict:
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16]}


def parted(picture: Path, out: Path, at: float = 0.125, strip: float = 0.10) -> Path:
    """A copy of a picture of a recovery phrase with a strip of the background inserted between
    the column of the numbers and the column of the words. The reader of journey.py looks for the
    words from a fifth of the width on: where the legacy draws them (from an eighth), it cuts
    their first letters. Written to `out`; said: that path."""
    from PIL import Image  # noqa: PLC0415

    image = Image.open(picture).convert("RGB")
    width, height = image.size
    cut, added = int(width * at), int(width * strip)
    copy = Image.new("RGB", (width + added, height), image.getpixel((width // 2, height - 5)))
    copy.paste(image.crop((0, 0, cut, height)), (0, 0))
    copy.paste(image.crop((cut, 0, width, height)), (cut + added, 0))
    copy.save(out)
    return out


def words_on(picture: Path, out: Path, fingerprint: str | None = None) -> dict:
    """The recovery phrase a panel shows, as `words_on` of journey.py reads it from the parted
    copy of its picture. With `fingerprint`, a phrase is taken only if it derives to that key,
    which settles a word the reading got wrong; without it, the checksum of BIP-39 alone is
    what is asked (the checksum alone takes another phrase now and then: what comes out is held
    against the public vectors by the caller, `read_the_panel`)."""
    return journey.words_on(parted(picture, out), fingerprint)


def words_of(reading: dict) -> str:
    return " ".join(reading["words"])


# ------------------------------------------------------------------ the two sides
class Core:
    """Bitcoin Core in regtest, started for the steps that need a transaction and stopped with
    the moment. The transaction is `a_transaction_of_the_device` of journey.py."""

    def __init__(self, bitcoind: str | None):
        if not bitcoind:
            raise journey.JourneyError("bitcoind was not found: the moments with a transaction need Bitcoin Core")
        self.core = journey.Core(bitcoind)
        self.psbt: str | None = None

    def transaction(self) -> str:
        if self.psbt is None:
            self.psbt = journey.a_transaction_of_the_device(self.core)
        return self.psbt

    def judge(self, signed: str) -> dict:
        return self.core.judge(signed)

    def stop(self) -> None:
        self.core.stop()


def sign_on_port(device: journey.Device, psbt: str) -> dict:
    """`sign` of journey.py, keeping what the console named on the way: every screen between the
    request and its answer. Said: the signed PSBT the console answered (`answer`), for Core to
    judge and for the codes of that side to be held against."""
    events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 120.0)
    screens = [brief(event) for event in events if event.get("event") == "screen"]
    taps = 0
    while not any(event.get("event") == "host" for event in events):
        if taps >= 8:
            raise journey.JourneyError("eight taps of Confirm, and the request is still waiting")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
        taps += 1
        screens += [brief(event) for event in events if event.get("event") == "screen"]
    signed = [event for event in events if event.get("event") == "host"][-1]["result"]
    return {"request_bytes": len(psbt), "taps": taps, "screens": screens,
            "screens_of_a_qr_template": [screen["title"] for screen in screens if screen["template"] in QR_TEMPLATES],
            "answer_bytes": len(signed), "answer": signed}


def moved(picture: Path, target: Path) -> Path:
    """A picture the device wrote, kept under the name of the evidence."""
    if picture.resolve() != target.resolve():
        if target.exists():
            target.unlink()
        shutil.move(str(picture), str(target))
    return target


def opened(work: Path) -> tuple[journey.Device, journey.LoopbackPort]:
    """The port's device as it comes from a reset: the loopback started with the real wallet, its
    boot report and first screen read (`wait_for_boot`, as `Device.fresh` reads them). Its log of
    the console goes under `work`, gone with the run."""
    port = journey.LoopbackPort("regtest", more=["--wallet=real"])
    with contextlib.redirect_stdout(io.StringIO()):
        booted = wait_for_boot(port, 120.0)
    if not booted:
        port.close()
        raise journey.JourneyError("the loopback did not come up in 120 s")
    work.mkdir(parents=True, exist_ok=True)
    return journey.Device(port, work), port


def read_the_panel(picture: Path, work: Path, wanted: str) -> dict:
    """The recovery phrase a panel shows, read from its picture (`words_on` of journey.py) and
    held against the public vectors. Read once with the fingerprint of the vector wanted, which
    settles a word the eye of `tesseract` got wrong; where that reads nothing, once by the
    checksum alone. What is read must be a public vector (`only_a_public_vector`), or the run
    stops here: nothing of the panel is kept, and no word of it is written or printed, not even
    in the error. Said: the vector the panel shows."""
    try:
        said = words_of(words_on(picture, work / "parted.png", journey.fingerprint_of(PUBLIC_VECTORS[wanted])))
    except THE_ERRORS:
        try:
            said = words_of(words_on(picture, work / "parted.png"))
        except THE_ERRORS as error:
            raise NotAPublicVector("the words of the panel could not be read, so they cannot be held against a "
                                   f"public vector ({type(error).__name__}): the run stops here") from None
    return {"shown": only_a_public_vector(said, wanted)}


def against_signed(line: dict, signed: str | None, core: dict | None) -> dict:
    """What the codes of a moment say against the signed PSBT of that side: the one the port
    answered over the console, or the one the legacy wrote back to the card. The text format
    (`Base64QREncoder` of the legacy) is base64, whole where it fits in one code or in parts that
    name themselves `p<i>of<n> `: it is compared byte for byte where every part was read. A UR is
    not put together here."""
    frames = frames_of(line)
    if not frames:
        return {"format": None, "compared": False, "why": "nothing was read"}
    if frames[0]["text"].startswith("UR:"):
        return {"format": "UR", "frames": len(frames), "compared": False, "why": "a UR is not put together here"}
    rejoined = line.get("rejoined") or {}
    said = (rejoined.get("joined") or frames[0]["text"]).strip()
    whole = bool(rejoined.get("joined")) or not rejoined
    written = (signed or "").strip()
    try:  # the legacy's card holds the PSBT as the request gave it: base64, or binary
        same = said == written or base64.b64decode(said, validate=True) == written.encode("latin1")
    except (ValueError, binascii.Error):
        same = False
    return {"format": "text", "frames": len(frames), "parts": rejoined.get("parts", 1), "every_part_read": whole,
            "compared": whole and written != "", "same_bytes": whole and same,
            "core_finalizes": (core or {}).get("complete")}


class Port:
    """The port on its loopback, with the real wallet: a fresh device per moment. What it reads
    goes to `stage`, and reaches the directory of the evidence only through `publish`."""

    def __init__(self, stage: Path):
        self.stage = stage
        self.work = stage / "work"
        self.work.mkdir(parents=True, exist_ok=True)

    def moment(self, m: dict) -> dict:
        line = {"moment": m["name"], "side": "port", "reached": False}
        steps = steps_of(m, "port")
        if steps is None:
            return {**line, "attempted": False, "why": m.get("port") or "no steps for the port"}
        device, port = opened(self.work / f"{m['name']}-log")
        core = None
        try:
            line["identity"] = device.control("!identity")
            for step in steps:
                if step[0] == "words":
                    panel = self.take(device, m, "words")
                    line["panel"] = {"picture": panel.name, **read_the_panel(panel, self.work, step[1])}
                elif step[0] == "sign":
                    core = Core(shutil.which("bitcoind"))
                    line["sign"] = sign_on_port(device, core.transaction())
                else:
                    device.command(line_of(step))
            line.update(self.capture(device, m))
            line.update(reached=True, steps=told(steps))
            if "sign" in line:
                line["core"] = core.judge(line["sign"]["answer"])
                line["against"] = against_signed(line, line["sign"]["answer"], line["core"])
        except NotAPublicVector:
            raise  # the guard: the run stops, and nothing of it is published
        except THE_ERRORS + (KeyError, SystemExit) as error:
            line["why"] = f"{type(error).__name__}: {error}"
        finally:
            if core is not None:
                core.stop()
            port.close()
            device.log.close()
        return line

    def take(self, device: journey.Device, m: dict, name: str) -> Path:
        """The panel as a PNG, under the name of the evidence (in the stage)."""
        picture = device.picture(name)
        if picture is None:
            raise journey.JourneyError("the panel could not be read")
        return moved(picture, self.stage / f"port-{m['name']}-{name}.png")

    def capture(self, device: journey.Device, m: dict) -> dict:
        from PIL import Image  # noqa: PLC0415

        screen = brief(device.command('{"cmd":"screen"}'))
        picture = device.picture(m["name"])
        if picture is None:
            raise journey.JourneyError("the panel could not be read")
        target = moved(picture, self.stage / f"port-{m['name']}.png")
        image = Image.open(target).convert("RGB")
        box = qr_box(screen["template"])
        decoded = decode(image, target)
        out = {"screen": screen, "png": png_of(target), "template_has_qr_row": screen["template"] in QR_TEMPLATES,
               "decoded": decoded, "geometry": measure(image, box, decoded)}
        # the card of the row, cropped as the template gives its box, is read too where a card is
        # drawn: where none is, the crop would be a picture of the background
        if box is not None and out["geometry"]["card"]:
            crop = self.stage / f"port-{m['name']}-card.png"
            image.crop(box).save(crop)
            out.update(crop=png_of(crop), crop_decoded=decode(Image.open(crop).convert("RGB"), crop))
        return out


class Oracle:
    """The legacy firmware in its simulator, through the harness: a fresh simulator per moment.
    The logs of the simulators go to a directory of its own until `close`."""

    def __init__(self, stage: Path, legacy_root: Path, bitcoind: str | None):
        self.stage, self.legacy_root, self.bitcoind = stage, legacy_root, bitcoind
        self.workdir = Path(tempfile.mkdtemp(prefix="specte-qr-oracle-"))
        sys.path.insert(0, str(ROOT / "python"))
        from specter_harness.device import DeviceSession  # noqa: PLC0415

        self.session_class = DeviceSession

    def close(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)

    def moment(self, m: dict) -> dict:
        line = {"moment": m["name"], "side": "oracle", "reached": False}
        steps = steps_of(m, "oracle")
        if steps is None:
            return {**line, "attempted": False, "why": m.get("oracle") or "no steps for the oracle"}
        log = self.workdir / f"sim-{m['name']}.log"
        session = self.session_class(target="legacy_sim", legacy_root=self.legacy_root, network="regtest", fresh=True,
                                     screenshots=True, log_path=log, artifacts=str(self.workdir / "artifacts"))
        core = None
        try:
            line["identity"] = {key: session._backend.identity_info[key] for key in ("code", "application", "tree", "sd")}
            line["identity"]["binary"] = {key: session._backend.identity_info["binary"][key] for key in ("bytes", "sha256", "built")}
            for step in steps:
                if step[0] == "card":
                    core = Core(self.bitcoind)
                    self.card(session).mkdir(parents=True, exist_ok=True)
                    (self.card(session) / CARD_FILE).write_text(core.transaction())
                elif step[0] == "words":
                    panel = self.shot(session, "oracle", f"{m['name']}-words")
                    line["panel"] = {"picture": panel.name, **read_the_panel(panel, self.workdir, step[1])}
                else:
                    harness_step(session, step)
            line.update(self.capture(session, m, m.get("frames", 1), m.get("every", 0.0)))
            line.update(reached=True, steps=told(steps))
            if core is not None:
                line["card"] = self.judge_card(core, session)
                line["against"] = against_signed(line, line["card"].get("text"), line["card"].get("core"))
        except NotAPublicVector:
            raise  # the guard: the run stops, and nothing of it is published
        except (AssertionError, OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError, RuntimeError,
                journey.JourneyError, TimeoutError) as error:
            line["why"] = f"{type(error).__name__}: {error}"
        finally:
            if core is not None:
                core.stop()
            if log.exists():
                lines_ = log.read_text(errors="replace").splitlines()
                line["simulator_said"] = {
                    "qr_on_screen": [text[len("QR on screen: "):] for text in lines_ if text.startswith("QR on screen: ")],
                    "frames_printed": [text for text in lines_ if re.match(r"^(UR:|p\d+of\d+ )", text)],
                }
            session.close()
        return line

    def card(self, session) -> Path:
        """The directory that is the card of the simulator."""
        return Path(session._backend.cwd) / "fs" / "sd"

    def shot(self, session, side: str, name: str) -> Path:
        """The display as a PNG, under the name of the evidence (in the stage)."""
        return moved(session.capture(name), self.stage / f"{side}-{name}.png")

    def judge_card(self, core: Core, session) -> dict:
        """What the legacy wrote back to the card, and Core on it. The signed PSBT is kept in the
        line: what the code said is held against it."""
        written = sorted(path.name for path in self.card(session).iterdir())
        signed = [name for name in written if ".signed" in name]
        if not signed:
            return {"written": written, "core": None, "text": None}
        text = (self.card(session) / signed[0]).read_text()
        return {"written": written, "core": core.judge(text), "text": text}

    def capture(self, session, m: dict, frames: int, every: float) -> dict:
        from PIL import Image  # noqa: PLC0415

        screen = brief(session.current_screen(timeout=30))
        readings = []
        began = time.monotonic()
        for i in range(frames):
            shot = session.capture(f"{m['name']}-{i}")
            target = self.stage / f"oracle-{m['name']}{'-' + str(i) if frames > 1 else ''}.png"
            moved(shot, target)
            image = Image.open(target).convert("RGB")
            decoded = decode(image, target)
            # `t`: when the capture ended, in seconds from the first one
            readings.append({"png": png_of(target), "t": round(time.monotonic() - began, 2), "decoded": decoded,
                             "geometry": measure(image, decoded=decoded)})
            if every and i < frames - 1:
                time.sleep(every)
        # a picture is kept for the first frame of every different payload; the others, read and
        # written down, are not kept (an animation of ten frames around one code makes ten
        # pictures of that code)
        seen = []
        for reading in readings:
            said = [symbol["text"] for symbol in reading["decoded"]["zxing"]["found"]]
            if said in seen:
                (self.stage / reading["png"]["file"]).unlink()
                reading["png"] = None
            else:
                seen.append(said)
        out = {"screen": screen, "png": readings[0]["png"], "decoded": readings[0]["decoded"],
               "geometry": readings[0]["geometry"], "frames_taken": len(readings),
               "frames_span_seconds": round(time.monotonic() - began, 2), "frames": readings}
        parts = self.rejoin(readings)
        if parts is not None:
            out["rejoined"] = parts
        return out

    def rejoin(self, readings: list[dict]) -> dict | None:
        """The legacy's simple animation (`Base64QREncoder`): the frames that name themselves
        `p<i>of<n> <part>`, put in their order. Where every part was read, what they make is
        `joined`, for the comparison with the signed PSBT. None where no frame names itself so."""
        parts = {}
        for reading in readings:
            for symbol in reading["decoded"]["zxing"]["found"]:
                found = PART.match(symbol["text"])
                if found:
                    parts[int(found.group(1))] = found.group(3)
        if not parts:
            return None
        count = int(found.group(2))
        out = {"format": "p<i>of<n>", "parts_read": sorted(parts), "parts": count}
        if sorted(parts) == list(range(1, count + 1)):
            out["joined"] = "".join(parts[i] for i in range(1, count + 1))
        return out


# ----------------------------------------------------------------------- judging
def symbol_of(line: dict) -> dict | None:
    """What a side shows at a moment: the first symbol the decoders read, its text and its bytes.
    zxing-cpp is named where the two disagree: it gives the bytes of the symbol."""
    decoded = line.get("decoded") or {}
    return ((decoded.get("zxing") or {}).get("found") or (decoded.get("zbar") or {}).get("found") or [None])[0]


def payload_of(line: dict) -> str | None:
    return (symbol_of(line) or {}).get("text")


def frames_of(line: dict) -> list[dict]:
    """Every symbol read at a moment, in the order of the first reading: in every frame the
    oracle captured, or in the one picture the port gave."""
    out: list[dict] = []
    for reading in line.get("frames") or [line]:
        decoded = reading.get("decoded") or {}
        for symbol in (decoded.get("zxing") or {}).get("found", []) + (decoded.get("zbar") or {}).get("found", []):
            if symbol["text"] not in [seen["text"] for seen in out]:
                out.append(symbol)
    return out


def judge(line: dict | None, expectation: dict | None, side: str) -> dict:
    """The verdict of one side at one moment."""
    if line is None:
        return {"verdict": "not run", "detail": ""}
    if not line.get("reached"):
        if line.get("attempted") is False:
            return {"verdict": "not reachable", "detail": line.get("why", "")}
        return {"verdict": "not reached", "detail": line.get("why", "")}
    expectation = expectation or {}
    frames = frames_of(line)
    if not frames:
        why = (line.get("geometry") or {}).get("why") or "nothing was read"
        if (line.get("sign") or {}).get("screens"):
            why += "; after the confirmation the console named " + ", ".join(
                str(screen["template"]) for screen in line["sign"]["screens"]) + " and no screen with a code"
        return {"verdict": "no code", "detail": why}
    shown = frames[0]
    if expectation.get("kind") == "signed_psbt":
        # what the codes say is held against the signed PSBT of that side, which Core finalizes:
        # the one the port answered over the console, or the one the legacy wrote back to the card
        against = line.get("against") or {}
        if not against.get("compared"):
            if against.get("format") == "UR" or not against.get("every_part_read", True):
                return {"verdict": "not decoded", "detail": f"{len(frames)} code(s) read in the frames, {against.get('format')}: " + (
                    against.get("why") or "not every part read")}
            return {"verdict": "no expectation", "detail": "no signed PSBT of that side to compare with"}
        if against["same_bytes"] and against["core_finalizes"]:
            return {"verdict": "equal", "detail": "the code says the signed PSBT of that side, which Core finalizes"}
        return {"verdict": "different", "detail": "the code does not say the signed PSBT of that side"}
    want = expectation.get("payload")
    want_hex = expectation.get("hex")
    if want is None and want_hex is None:
        return {"verdict": "no expectation", "detail": expectation.get("from", "no expectation for this moment")}
    same = (shown["text"] == want) if want is not None else (shown.get("hex") == want_hex)
    if same:
        return {"verdict": "equal", "detail": ""}
    forms = [name for name, text in expectation.items() if isinstance(text, str) and text == shown["text"]]
    detail = shown["text"] if want is not None else "bytes " + str(shown.get("hex"))
    return {"verdict": "different", "detail": detail, "matches": forms}


def short(text: str | None, keep: int = 20) -> str:
    """A payload for a table: its head, its tail and its length."""
    if text is None:
        return "—"
    text = "".join(character if character.isprintable() else "·" for character in text)
    if len(text) <= keep + 8:
        return f"`{text}` ({len(text)})"
    return f"`{text[:keep]}…{text[-6:]}` ({len(text)})"


def shown(line: dict | None) -> str:
    """A cell of the table: what a side shows at a moment."""
    if line is None:
        return "not run"
    if not line.get("reached"):
        return "not reachable" if line.get("attempted") is False else "not reached"
    frames = frames_of(line)
    if not frames:
        return "**no code**"
    if len(frames) > 1:
        return f"{len(frames)} frames, first {short(frames[0]['text'], 12)}"
    return short(frames[0]["text"])


def agree_of(line: dict | None) -> str:
    return (line.get("decoded") or {}).get("agree", "—") if line and line.get("reached") else "—"


def table(atlas: dict) -> str:
    """The table of the note: a row per moment."""
    rows = ["| moment | the port shows | the oracle shows | the expectation | the port | the oracle | the decoders (port; oracle) |",
            "|---|---|---|---|---|---|---|"]
    for m in atlas["moments"]:
        want = m.get("expectation") or {}
        expectation = (short(want["payload"], 16) if want.get("payload") else
                       f"{len(bytes.fromhex(want['hex']))} bytes `{want['hex'][:16]}…`" if want.get("hex") else
                       (want.get("from") or "—")[:60])
        rows.append(f"| `{m['name']}` | {shown(m.get('port'))} | {shown(m.get('oracle'))} | {expectation} | "
                    f"{m['port_verdict']['verdict']} | {m['oracle_verdict']['verdict']} | "
                    f"{agree_of(m.get('port'))}; {agree_of(m.get('oracle'))} |")
    return "\n".join(rows)


# ------------------------------------------------------------------------- main
def chosen(only: str | None) -> list[dict]:
    """The moments chosen: all of them, or those whose name is one of the comma-separated
    `only`."""
    names = [name for name in (only or "").split(",") if name]
    return [m for m in moments() if not names or any(m["name"] == name or m["name"].startswith(name + ".") for name in names)]


def told_by(line: dict) -> str:
    """A line of a moment as the run reports it (once the side is published)."""
    geometry = line.get("geometry") or {}
    state = "reached" if line.get("reached") else "NOT REACHED: " + str(line.get("why"))[:400]
    frames = frames_of(line)
    first = short(frames[0]["text"]) if frames else "**no code**"
    return (f"- {line['side']} {line['moment']}: {state} | {first}{'' if len(frames) < 2 else f' (+{len(frames) - 1} more)'} | "
            f"decoders {(line.get('decoded') or {}).get('agree')} | module {geometry.get('module_px')} px, "
            f"margin {geometry.get('margin_px')}")


def collect(side: str, make_side, wanted: list[dict]) -> tuple[list[dict], list[str], Path]:
    """Every moment of a side, read into a directory of its own (the stage). Said: the lines, the
    report, and the stage, for `publish`. A guard that refuses ends this, and the stage goes with
    it: nothing of the run is left, so nothing of it can be published."""
    stage = Path(tempfile.mkdtemp(prefix=f"specte-qr-{side}-"))
    report: list[str] = []
    lines: list[dict] = []
    side_ = make_side(stage)
    try:
        for m in wanted:
            report.append(f"{side}: {m['name']} ...")
            lines.append(side_.moment(m))
            report.append(told_by(lines[-1]))
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return lines, report, stage


def publish(side: str, stage: Path, lines: list[dict], out: Path, began: str) -> None:
    """What a side read, put into the directory of the evidence once every moment is done: the
    pictures of the run take the place of the ones of the run before, then the lines are written.
    A run that stops before it (a phrase that is not of the public vectors) publishes nothing."""
    for old in out.glob(f"{side}-*.png"):
        old.unlink()
    for picture in sorted(stage.glob(f"{side}-*.png")):
        moved(picture, out / picture.name)
    (out / f"{side}.json").write_text(json.dumps({"began": began, "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                 "moments": lines}, indent=1, ensure_ascii=False) + "\n")


def run_port(args, out: Path) -> int:
    if not args.loopback or not Path(args.loopback).is_file():
        print("!! --loopback names the loopback built with the real wallet (rust/board: cargo build --target <host> "
              "-p specte-device --example loopback)", file=sys.stderr)
        return 2
    os.environ["SPECTER_LOOPBACK"] = str(Path(args.loopback).resolve())
    began = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    lines, report, stage = collect("port", Port, chosen(args.only))
    try:
        publish("port", stage, lines, out, began)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    print("\n".join(report), flush=True)
    return 0


def run_oracle(args, out: Path) -> int:
    if os.environ.get(NETNS_MARK) != "1" and args.netns:
        # again, in a namespace of the simulator's own: what the command needs goes after `env`
        kept = {name: os.environ[name] for name in ("PATH", "HOME", "PYTHONDONTWRITEBYTECODE") if name in os.environ}
        kept.update(SPECTER_LEGACY_ROOT=str(Path(args.legacy_root).resolve()), SPECTER_NETWORK="regtest",
                    SPECTER_LEGACY_CODE="frozen", SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        command = shlex.split(args.netns) + ["env", f"{NETNS_MARK}=1"] + [f"{k}={v}" for k, v in kept.items()] + [
            sys.executable, str(Path(__file__).resolve()), "oracle", "--out", str(out), "--only", args.only or "",
            "--netns", "", "--legacy-root", str(args.legacy_root)]
        return subprocess.call(command)
    began = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    made: dict = {}

    def make(stage: Path) -> Oracle:
        made["side"] = Oracle(stage, Path(args.legacy_root), shutil.which("bitcoind"))
        return made["side"]

    try:
        lines, report, stage = collect("oracle", make, chosen(args.only))
    finally:
        # the logs and the artifacts of the simulators: gone with the run, published or refused
        if "side" in made:
            made["side"].close()
    try:
        publish("oracle", stage, lines, out, began)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    print("\n".join(report), flush=True)
    return 0


def checksum_by_core(made: dict) -> None:
    """Core on the checksum of the descriptor of the export: a second implementation beside the
    `add_checksum` of embit, for the one expectation whose bytes are not a key, an address or
    words. Written under `core_checksum` of the expectations."""
    export = made["moments"].get("wallet.export") or {}
    if not export.get("payload"):
        return
    descriptor = json.loads(export["payload"])["descriptor"].rsplit("#", 1)
    made["core_checksum"] = {"descriptor": descriptor[0], "embit": descriptor[1] if len(descriptor) > 1 else None, "core": None}
    if not shutil.which("bitcoind"):
        made["core_checksum"]["why"] = "bitcoind was not found"
        return
    core = Core(shutil.which("bitcoind"))
    try:
        info = core.core.ask("getdescriptorinfo", descriptor[0])
        made["core_checksum"].update(core=info["checksum"], same=info["checksum"] == made["core_checksum"]["embit"])
    finally:
        core.stop()


def run_expect(args, out: Path) -> int:
    """The expectations, made by `qr_expectations.py` in the Python that has the legacy's embit."""
    python = args.embit_python or os.environ.get("SPECTER_QR_EMBIT_PYTHON")
    if not python:
        print("!! --embit-python names the Python of a venv with the legacy's embit importable (qr_expectations.py says how)",
              file=sys.stderr)
        return 2
    # the public vectors, and nothing else: two are the constants of journey.py, the third is BIP-39's
    words = dict(PUBLIC_VECTORS)
    request = {"moments": [{"name": m["name"], "expect": m["expect"]} for m in chosen(args.only) if m["expect"]], "words": words,
               "embit_src": args.embit_src, "legacy_root": str(Path(args.legacy_root).resolve())}
    done = subprocess.run([python, str(HERE / "qr_expectations.py")], input=json.dumps(request), capture_output=True, text=True)
    if done.returncode:
        print(done.stderr[-3000:], file=sys.stderr)
        return done.returncode
    made = json.loads(done.stdout)
    # of the lines of the two sides these were made, and Core on the one checksum among them
    made["made_from"] = {name: hashlib.sha256((out / name).read_bytes()).hexdigest()[:16]
                         for name in ("port.json", "oracle.json") if (out / name).exists()}
    checksum_by_core(made)
    (out / "expectations.json").write_text(json.dumps(made, indent=1, ensure_ascii=False) + "\n")
    print(f"expect: {len(made['moments'])} expectations -> {out / 'expectations.json'}")
    return 0


def run_table(args, out: Path) -> int:
    def read(name: str, default):
        path = out / name
        return json.loads(path.read_text()) if path.exists() else default
    expectation_file = read("expectations.json", {"moments": {}})
    expect = expectation_file["moments"]
    files = {side: read(f"{side}.json", {"moments": []}) for side in ("port", "oracle")}
    sides = {side: {line["moment"]: line for line in files[side]["moments"]} for side in files}
    atlas = {"made_by": made_by(files, expectation_file), "moments": []}
    for m in moments():
        row = {"name": m["name"], "what": m["what"], "journey": m["journey"], "expectation": expect.get(m["name"]),
               "port": sides["port"].get(m["name"]), "oracle": sides["oracle"].get(m["name"])}
        row["port_verdict"] = judge(row["port"], row["expectation"], "port")
        row["oracle_verdict"] = judge(row["oracle"], row["expectation"], "oracle")
        atlas["moments"].append(row)
    # how many moments have each pair of verdicts: "the port's / the oracle's"
    atlas["counts"] = {" / ".join(pair): count for pair, count in sorted(
        Counter((m["port_verdict"]["verdict"], m["oracle_verdict"]["verdict"]) for m in atlas["moments"]).items())}
    (out / "atlas.json").write_text(json.dumps(atlas, indent=1, ensure_ascii=False) + "\n")
    print(table(atlas))
    return 0


def made_by(files: dict, expectation_file: dict) -> dict:
    """What made the atlas: the tool, the checkout, the two devices, the decoders, the embit."""
    def first(side: str) -> dict:
        lines = [line for line in files[side]["moments"] if line.get("reached")]
        if not lines:
            return {}
        decoded = lines[0]["decoded"]
        return {"identity": lines[0].get("identity"), "began": files[side].get("began"),
                "decoders": {"zbarimg": decoded["zbar"]["version"], "zxing-cpp": decoded["zxing"]["version"]}}

    def git(*arguments: str) -> str:
        return subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, text=True).stdout.strip()

    # the files of the tool and of the checkout beside the evidence: the evidence itself is
    # written again by every run
    dirty = git("status", "--porcelain", "--untracked-files=no", "--", ".", f":!{EVIDENCE.relative_to(ROOT)}")
    return {"tool": "rust/board/tools/qr_evidence.py and qr_expectations.py",
            "checkout": {"commit": git("rev-parse", "HEAD"), "tracked_files_changed": bool(dirty)},
            "port": first("port"), "oracle": first("oracle"), "embit": expectation_file.get("embit"),
            "self_check": expectation_file.get("self_check")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["port", "oracle", "expect", "table", "all", "list"])
    parser.add_argument("--loopback", help="the loopback built with the real wallet (rust/board: cargo build --target <host> -p specte-device --example loopback)")
    parser.add_argument("--out", type=Path, default=EVIDENCE, help="where the evidence goes (default: the directory of this unit)")
    parser.add_argument("--only", help="the moments whose name is one of these, comma-separated (a name with no dot: its group); to try moments with: the files of a run are written whole, so the evidence is made by a run without it")
    parser.add_argument("--netns", default=str(ROOT / "tools" / "netns-exec"),
                        help="the command that gives the oracle a network namespace of its own (an empty string: none)")
    parser.add_argument("--legacy-root", default=os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/specter-diy"))
    parser.add_argument("--embit-python", help="the Python of a venv with the legacy's embit importable (else SPECTER_QR_EMBIT_PYTHON)")
    parser.add_argument("--embit-src", help="the directory that holds embit/ in the legacy's tree (else: the legacy root's, else SPECTER_QR_EMBIT_SRC)")
    args = parser.parse_args()
    out: Path = args.out
    if args.step == "list":
        for m in moments():
            print(f"{m['name']:20} {(m['journey'] or '-'):12} {m['what']}")
        return 0
    out.mkdir(parents=True, exist_ok=True)
    try:
        journey.self_check()
    except journey.JourneyError as error:
        print(f"!! {error}", file=sys.stderr)
        return 2
    steps = {"port": [run_port], "oracle": [run_oracle], "expect": [run_expect], "table": [run_table],
             "all": [run_port, run_oracle, run_expect, run_table]}[args.step]
    try:
        for step in steps:
            code = step(args, out)
            if code:
                return code
    except NotAPublicVector as refused:
        # the guard: nothing of the run was published or printed; this is all it says
        print(f"!! {refused}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
