#!/usr/bin/env python3
"""Ask the device for every request the host can make of it, and write down what it answers.

The legacy answers a table of requests over its hosts; the spec lists the table (`commands`
of `rust/model/spec.json`) and names the panel each request opens. This sends each request
with its arguments as the legacy takes them (`src/apps` of the legacy), over the console of a
device that holds the public test vector's key. The panel a request opens is written down and
answered as a user would (`Confirm`), until the device answers the host; a tap the device
refuses is written down and the question is cancelled, so nothing is left waiting. Each answer
is judged where the host can know it:

- the fingerprint and the master public keys against a derivation written in `journey.py`;
- the bytes of `getrandom` by their length, and by differing from the call before;
- the wallet the device is asked to add by the wallets it lists afterwards, and the label it
  is asked to set by the label it tells afterwards;
- the signature by a private node of Bitcoin Core, which has to finalize what the device
  signed, take it to its mempool and mine it;
- the signature of a message (`signmessage`) by the key it recovers to, derived here at the
  path of the request;
- the master blinding key (`slip77`) against the key SLIP-77 derives from the seed of the
  words, as a WIF;
- the `backup` request of the legacy, `bip39:` and a phrase (`src/apps/backup.py`): the panel
  has to list the words of the request, and Confirm has to be taken; the bare word `backup`,
  which the legacy answers with an error and no panel, is asked for as well;
- `showaddr` by the address derived here from the vector's account, and `verify_address` by
  the `success` of the legacy, each after the panel of the wallet that owns the address;
- on a second device, fresh, that made its own key: that the bare word is refused there too,
  with the key as it was; its `slip77` against that key's; and whether the `backup` request
  of the legacy makes the words of the request the key of the device.

Where the port refuses or has nothing, that is written as the device says it. The two entries
the legacy answers from a scan and not from a request (`import_mnemonic`, the exports of other
wallet software) are driven as the recovery screen takes a phrase, or said not to be a request.

The keys this writes down are those of the public test vector and of a key made for the run on
a device that keeps nothing: nobody's.

A run writes `commands.json`, `commands.md` (the table), the console log and the pictures of
the panels to `--out`, and resets the device at the end. The exit code is 0 when the table was
written whole, whatever it says.

    python3 rust/board/tools/commands.py --loopback --real --out /tmp/commands
    python3 rust/board/tools/commands.py --port 'rfc2217://host:port' --booted \\
        --image specte-board.bin --out evidence
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from console import LoopbackPort, SerialPort, wait_for_boot  # noqa: E402
from firmware import image_identity  # noqa: E402
from mnemonic import Mnemonic  # noqa: E402

import journey as j  # noqa: E402

HERE = Path(__file__).resolve().parent
SPEC = HERE.parents[1] / "model" / "spec.json"
MENU = "Menu"
NAME = "Mission"
WALLET = "Probed"
MESSAGE = b"hello from the host"
ASSET = "00" * 32
SIGN_MESSAGE_PATH = (84 | 1 << 31, 1 | 1 << 31, 1 << 31, 0, 0)
LEGACY_BACKUP = f"bip39: {j.TEST_WORDS}"
BARE_BACKUP = "backup"
NOT_A_REQUEST = {
    "import_mnemonic": "a phrase, scanned: driven here as the recovery screen takes it",
    "coldcard / specter / bluewallet exports": "a file of wallet software, scanned: the console has no scan",
}
MADE_KEY = "after a key made on the device"
VERDICT = {True: "ok", False: "FAILS", None: "not judged"}
ORDER = (
    "fingerprint",
    "xpub",
    "xpub-84h",
    "getrandom",
    "listwallets",
    "addwallet",
    "sign",
    "signmessage",
    "backup",
    "backup-bare",
    "slip77",
    "set_mnemonic",
    "import_mnemonic",
    "showaddr",
    "verify_address",
    "addasset",
    "dumpassets",
    "getlabel",
    "setlabel",
    "coldcard / specter / bluewallet exports",
    "backup-bare " + MADE_KEY,
    "slip77 " + MADE_KEY,
    "backup " + MADE_KEY,
)


def path_text(steps: tuple[int, ...]) -> str:
    """A derivation path as the hosts and the device write it: `h` after a hardened step
    only (`journey.py` writes account paths, where every step is hardened)."""
    return "m/" + "/".join(f"{step & ((1 << 31) - 1)}{'h' if step & (1 << 31) else ''}" for step in steps)


def requests() -> dict[str, str]:
    """The request sent for each entry of the command table of the spec."""
    spec = json.loads(SPEC.read_text())
    xpub44 = spec["test_mnemonic"]["xpub_m44h1h0h"]
    origin = f"[{j.TEST_FINGERPRINT}/{j.path_text(j.STANDARD)[2:]}]"
    return {
        "fingerprint": "fingerprint",
        "xpub": f"xpub {j.path_text(j.STANDARD)}",
        "getrandom": "getrandom 8",
        "listwallets": "listwallets",
        "addwallet": f"addwallet {WALLET}&wpkh({origin}{xpub44}/0/*)",
        "sign": "sign ",
        "signmessage": f"signmessage {path_text(SIGN_MESSAGE_PATH)} ascii:{MESSAGE.decode()}",
        "backup": LEGACY_BACKUP,
        "backup-bare": BARE_BACKUP,
        "slip77": "slip77",
        "set_mnemonic": f"set_mnemonic {j.TEST_WORDS}",
        "showaddr": f"showaddr wpkh {j.path_text(j.ACCOUNT)}/0/0",
        "verify_address": f"verify_address bitcoin:{j.TEST_ADDRESS}?index=0",
        "addasset": f"addasset {ASSET} Test asset",
        "dumpassets": "dumpassets",
        "getlabel": "getlabel",
        "setlabel": f"setlabel {NAME}",
    }


def kind_of(answer: str | None) -> str:
    """What the device made of a request, by its own words."""
    if answer is None:
        return "no answer"
    if answer == "Can't find matching app for this request":
        return "unknown to the port"
    if "not in this build" in answer:
        return "not in this build"
    if answer.startswith("error"):
        return "refused"
    return "answered"


def settle(device: j.Device) -> None:
    """The device at its main menu: a question left open is cancelled."""
    for _ in range(4):
        screen = device.command(json.dumps({"cmd": "screen"}))
        if screen.get("screen") == MENU:
            return
        device.command(json.dumps({"cmd": "cancel"}))
    raise j.JourneyError(f"the device is not back at its menu: {screen.get('screen')}")


def way_out(screen: dict, wanted: str) -> str:
    """The button a user taps to answer the panel: the one asked for, else one that closes."""
    texts = [button.get("text") or "" for button in screen.get("buttons", [])]
    for name in (wanted, "Close", "Back", "Cancel"):
        found = [text for text in texts if text.endswith(name)]
        if found:
            return found[0]
    return wanted


def ask(device: j.Device, request: str, name: str, tap: str = "Confirm", picture: bool = True) -> dict:
    """One request of the host, answered as a user would. Said: what was asked, the panel it
    opened, how many taps it took, and what the device answered. A tap the device refuses is
    written down (`refused`), and the question is cancelled for it."""
    began = time.monotonic()
    events, _ = device.ask(json.dumps({"cmd": "host", "request": request}), 120.0)
    record: dict = {"name": name, "request": request, "taps": 0}
    shown = [event for event in events if event.get("event") == "screen"]
    if shown:
        record["panel"] = {key: shown[-1].get(key) for key in ("screen", "title", "message", "popup")}
        if picture:
            record["picture"] = (device.picture(name) or Path()).name
    while not any(event.get("event") == "host" for event in events):
        if record["taps"] >= 8:
            raise j.JourneyError(f"{request[:40]}: eight taps, and the device is still waiting")
        button = way_out(device.command(json.dumps({"cmd": "screen"})), tap)
        events, ack = device.ask(json.dumps({"cmd": "click", "text": button}), 120.0)
        record["taps"] += 1
        record["tapped"] = button
        if ack is not None and not ack.get("ok"):
            record["refused"] = ack.get("error")
            events, _ = device.ask(json.dumps({"cmd": "cancel"}), 120.0)
            break
    answers = [event for event in events if event.get("event") == "host"]
    answer = answers[-1].get("result") if answers else None
    record["answer"] = answer
    record["kind"] = kind_of(answer)
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def base58_decode(text: str) -> bytes:
    """The bytes of a base58 string, without its checksum of four."""
    number = 0
    for char in text:
        number = number * 58 + j.ALPHABET.index(char)
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    return b"\x00" * (len(text) - len(text.lstrip("1"))) + raw[:-4]


def blinding_of(words: str) -> bytes:
    """The master blinding key of SLIP-77: the right half of the HMAC-SHA-512 of `0x00` and
    the label `SLIP-0077` under the left half of the HMAC-SHA-512 of the seed under
    `Symmetric key seed`."""
    root = hmac.new(b"Symmetric key seed", j.seed_of(words), hashlib.sha512).digest()
    return hmac.new(root[:32], b"\x00SLIP-0077", hashlib.sha512).digest()[32:]


def wif_key(text: str) -> bytes:
    """The 32 bytes of a key in WIF, compressed or not."""
    raw = base58_decode(text)
    return raw[1:33] if len(raw) in (33, 34) else b""


def public_key_at(path: tuple[int, ...]) -> bytes:
    """The public key at `path` under the account of the test vector, derived here."""
    key, _, chain = j.xpub_of(j.account_of(j.TEST_WORDS, path[:3])[1])
    for index in path[3:]:
        key, chain = j.public_child(key, chain, index)
    return key


def message_digest(message: bytes) -> int:
    """The hash Bitcoin signs a message with: twice SHA-256 of the magic and the message."""
    length = bytes([len(message)]) if len(message) < 0xfd else b"\xfd" + len(message).to_bytes(2, "little")
    hashed = hashlib.sha256(hashlib.sha256(b"\x18Bitcoin Signed Message:\n" + length + message).digest())
    return int.from_bytes(hashed.digest(), "big")


def recovers(signature: str, message: bytes, public: bytes) -> bool:
    """Whether a compact signature of Bitcoin (65 bytes in base64: 27, the recovery id, and 4
    for a compressed key) is a signature of `message` whose key is `public`."""
    try:
        raw = base64.b64decode(signature, validate=True)
    except ValueError:
        return False
    if len(raw) != 65 or not 31 <= raw[0] <= 34:
        return False
    recovery = raw[0] - 31
    r, s = int.from_bytes(raw[1:33], "big"), int.from_bytes(raw[33:], "big")
    x = r + (recovery // 2) * j.ORDER
    if x >= j.PRIME:
        return False
    y = pow(x**3 + 7, (j.PRIME + 1) // 4, j.PRIME)
    if (y * y - x**3 - 7) % j.PRIME:
        return False
    point = (x, j.PRIME - y if y % 2 != recovery % 2 else y)
    negated_g = (j.CURVE_G[0], j.PRIME - j.CURVE_G[1])
    twice = j.point_add(j.point_mul(s, point), j.point_mul(message_digest(message), negated_g))
    found = j.point_mul(pow(r, -1, j.ORDER), twice)
    return found is not None and bytes([2 + (found[1] & 1)]) + found[0].to_bytes(32, "big") == public


def lines_on(picture: Path) -> list[str]:
    """The lines a panel lists beside row numbers, each as `tesseract` reads it: letters only,
    so a prefix taken for a word (`bip39:`) and a thirteenth word are seen as they stand."""
    from PIL import Image

    height = Image.open(picture).size[1]
    return [j.read_box(picture, rows) for rows in j.line_rows(j.text_lines(picture, j.NUMBERS), height)]


def panel_words(picture: Path | None, fingerprint: str | None = None) -> tuple[list[str], list[str]]:
    """The words a panel that lists a phrase shows, one a line, and the lines as they were
    read. Where the fingerprint of the key is known, the phrase is read as a recovery phrase
    is read (`journey.py`), against that key; otherwise, and where that fails, each line is
    the word of the list within two letters of how it reads, or as it reads where no word is:
    a listing is compared as it stands, not repaired."""
    if picture is None:
        return [], []
    if fingerprint is not None:
        try:
            found = j.words_on(picture, fingerprint)
            return found["words"], found["read"]
        except j.JourneyError:
            pass
    wordlist = Mnemonic("english").wordlist
    read = lines_on(picture)
    words = []
    for line in read:
        near = j.nearest(line, wordlist, wanted=2)
        words.append(near[0][1] if near else line)
    return words, read


def the_rows_of_a_made_key(device: j.Device) -> list[dict]:
    """A second device, fresh: a key made on it, then three requests. The bare word `backup`,
    confirmed: what the panel lists against the words of the key, what the device answers, and
    whether the key stays. `slip77`, confirmed: the answer against that key's. Then the
    `backup` request of the legacy, confirmed: whether the words of the request become the key
    of the device. Where the words of the key cannot be read from its panel, the rows that
    need them are not judged."""
    device.fresh()
    j.pin_and_enter(device, "Generate new key")
    picture = device.picture("made-words")
    device.command(json.dumps({"cmd": "click", "text": j.DONE}))
    said = {"fingerprint": device.host("fingerprint")}
    try:
        said["words"] = j.words_on(picture, said["fingerprint"])["words"] if picture else []
    except j.JourneyError as error:
        said["words"], said["reading"] = [], f"{error}"
    words = said["words"]

    def of_the_words(holds: bool) -> bool | None:
        """A check that needs the words of the key: not judged where they could not be read."""
        return holds if words else None

    said_keys = ("request", "panel", "picture", "taps", "tapped", "refused", "answer", "kind", "seconds")
    settle(device)
    bare = ask(device, BARE_BACKUP, "backup-bare-made-key")
    shown, lines = panel_words(device.out / bare["picture"], said["fingerprint"]) if bare.get("picture") else ([], [])
    after_bare = device.host("fingerprint")
    settle(device)
    blinding = ask(device, "slip77", "slip77-made-key")
    settle(device)
    legacy = ask(device, LEGACY_BACKUP, "backup-made-key")
    after = device.host("fingerprint")
    derived = bool(words) and j.fingerprint_of(" ".join(words)) == said["fingerprint"]
    blinding_right = bool(words) and wif_key(blinding.get("answer") or "") == blinding_of(" ".join(words))
    return [
        {
            "name": "backup-bare " + MADE_KEY,
            "key": said,
            "the_words_on_the_panel": shown,
            "the_lines_as_read": lines,
            "checks": {
                "the_bare_word_is_refused": bare.get("kind") == "refused" and "panel" not in bare,
                "the_fingerprint_is_derived_from_the_words": of_the_words(derived),
                "the_key_stays": after_bare == said["fingerprint"],
            },
            **{key: bare[key] for key in said_keys if key in bare},
        },
        {
            "name": "slip77 " + MADE_KEY,
            "key": said,
            "checks": {
                "is_derived_from_the_words": of_the_words(blinding_right),
            },
            **{key: blinding[key] for key in said_keys if key in blinding},
        },
        {
            "name": "backup " + MADE_KEY,
            "key": said,
            "the_words_on_the_panel": panel_words(device.out / legacy["picture"])[0] if legacy.get("picture") else [],
            "fingerprint_after": after,
            "checks": {
                "the_words_of_the_request_are_loaded": after == j.TEST_FINGERPRINT,
                "the_tap_is_taken": "refused" not in legacy,
            },
            **{key: legacy[key] for key in said_keys if key in legacy},
        },
    ]


def the_table(device: j.Device, core: j.Core | None, out: Path) -> list[dict]:
    """Every entry of the command table, one row each, judged where the host can know it."""
    filled = requests()
    rows: list[dict] = []

    def row(record: dict) -> None:
        rows.append(record)
        failed = [key for key, value in (record.get("checks") or {}).items() if not value]
        said = (record.get("answer") or record.get("note") or "")[:70]
        print(
            f"- {record['name']}: {record.get('kind', 'said')} in {record.get('seconds', 0)} s: {said}"
            + (f" FAILS {', '.join(failed)}" if failed else ""),
            flush=True,
        )

    def listed() -> list[str]:
        return json.loads(device.host("listwallets") or "[]")

    settle(device)
    record = ask(device, filled["fingerprint"], "fingerprint", picture=False)
    record["checks"] = {"is_the_vectors": record.get("answer") == j.TEST_FINGERPRINT}
    row(record)

    for name, path, wanted in (
        ("xpub", j.STANDARD, j.account_of(j.TEST_WORDS, j.STANDARD)[1]),
        ("xpub-84h", j.ACCOUNT, j.TEST_XPUB),
    ):
        settle(device)
        record = ask(device, f"xpub {j.path_text(path)}", name, picture=False)
        record["checks"] = {"is_derived_here": record.get("answer") == wanted}
        row(record)

    settle(device)
    record = ask(device, filled["getrandom"], "getrandom", picture=False)
    again = device.host(filled["getrandom"])
    record["answer_again"] = again
    record["checks"] = {
        "is_8_bytes": len(record.get("answer") or "") == 16,
        "differs_from_the_call_before": again != record.get("answer"),
    }
    row(record)

    settle(device)
    record = ask(device, filled["listwallets"], "listwallets", picture=False)
    record["checks"] = {"lists_the_default_wallet": "Default" in json.loads(record.get("answer") or "[]")}
    row(record)

    settle(device)
    record = ask(device, filled["addwallet"], "addwallet")
    record["checks"] = {
        "the_device_says_success": record.get("answer") == "success",
        "the_device_lists_it": WALLET in listed(),
    }
    row(record)

    if core is not None:
        settle(device)
        core.fund(j.TEST_FINGERPRINT, j.TEST_XPUB)
        record = ask(device, filled["sign"] + core.psbt(), "sign")
        judged = core.judge(record.get("answer") or "")
        record["core"] = judged
        record["checks"] = {
            "core_finalized": judged.get("complete") is True,
            "core_mempool": judged.get("mempool") is True,
            "core_mined": (judged.get("confirmations") or 0) >= 1,
        }
        row(record)

    settle(device)
    record = ask(device, filled["signmessage"], "signmessage")
    record["checks"] = {
        "the_signature_recovers_the_key_at_the_path": recovers(
            record.get("answer") or "", MESSAGE, public_key_at(SIGN_MESSAGE_PATH)
        ),
    }
    row(record)

    settle(device)
    record = ask(device, filled["backup"], "backup")
    shown, read = panel_words(device.out / record["picture"]) if record.get("picture") else ([], [])
    record["the_words_on_the_panel"] = shown
    record["the_lines_as_read"] = read
    record["checks"] = {
        "the_panel_lists_the_request_s_words": shown == j.TEST_WORDS.split(),
        "the_tap_is_taken": "refused" not in record,
    }
    row(record)

    settle(device)
    record = ask(device, filled["backup-bare"], "backup-bare", tap="Cancel")
    record["checks"] = {"the_bare_word_is_refused": "panel" not in record and record["kind"] != "answered"}
    row(record)

    settle(device)
    record = ask(device, filled["slip77"], "slip77")
    record["checks"] = {"is_derived_from_the_words": wif_key(record.get("answer") or "") == blinding_of(j.TEST_WORDS)}
    row(record)

    settle(device)
    record = ask(device, filled["set_mnemonic"], "set_mnemonic")
    record["checks"] = {"the_key_is_unchanged": device.host("fingerprint") == j.TEST_FINGERPRINT}
    row(record)

    # the two that show an address: the panel of the wallet that owns it, and the line the
    # legacy answers (the address as it is derived here; `success`)
    for name, wanted in (("showaddr", j.TEST_ADDRESS), ("verify_address", "success")):
        settle(device)
        record = ask(device, filled[name], name)
        record["checks"] = {
            "the_panel_of_the_wallet_is_shown": (record.get("panel") or {}).get("screen") == "WalletScreen",
            "the_legacy_s_answer": record.get("answer") == wanted,
        }
        row(record)

    for name in ("addasset", "dumpassets"):
        settle(device)
        record = ask(device, filled[name], name)
        record["checks"] = {"not_in_this_build": record["kind"] == "not in this build"}
        row(record)

    settle(device)
    record = ask(device, filled["getlabel"], "getlabel", picture=False)
    record["checks"] = {"has_a_label": bool(record.get("answer"))}
    row(record)

    settle(device)
    record = ask(device, filled["setlabel"], "setlabel")
    record["checks"] = {"the_label_is_set": device.host("getlabel") == NAME}
    row(record)

    row(
        {
            "name": "import_mnemonic",
            "kind": "a scan",
            "note": NOT_A_REQUEST["import_mnemonic"],
            "checks": {"the_key_of_the_phrase_is_answered": device.host("fingerprint") == j.TEST_FINGERPRINT},
        }
    )
    exports = "coldcard / specter / bluewallet exports"
    row({"name": exports, "kind": "a scan", "note": NOT_A_REQUEST[exports]})

    settle(device)
    for record in the_rows_of_a_made_key(device):
        row(record)

    rows.sort(key=lambda record: ORDER.index(record["name"]) if record["name"] in ORDER else len(ORDER))
    return rows


def table(report: dict) -> str:
    """The table of a run, as Markdown."""
    lines = [
        f"The host command table on the {report['target_kind']}, {report['began']}"
        + (f", image `{report['image']['crc32']}`" if report.get("image") else "")
        + ".",
        "",
        "| request | the panel it opened | what the device answered | kind | the host's judgement |",
        "|---|---|---|---|---|",
    ]
    for record in report["requests"]:
        request = f"`{record['request'].replace('|', '\\|')[:56]}`" if record.get("request") else record.get("note", "")
        if record["name"].endswith(MADE_KEY):
            request = f"{request} to a key made on the device"
        panel = record.get("panel", {}).get("title", "").strip().replace("\n", " ").replace("|", "\\|")
        answer = (record.get("answer") or "").replace("|", "\\|")
        answer = answer if len(answer) <= 40 else answer[:37] + "…"
        checks = (record.get("checks") or {}).items()
        judgement = ", ".join(f"{key} {VERDICT.get(value, 'not judged')}" for key, value in checks)
        lines.append(f"| {request} | {panel} | `{answer}` | {record.get('kind', '')} | {judgement} |")
    made = [record for record in report["requests"] if record["name"].endswith(MADE_KEY)]
    if made:
        words = made[0]["key"]["words"]
        said = f"words `{words[0]} … {words[-1]}`" if words else f"its words not read ({made[0]['key'].get('reading')})"
        lines += ["", f"To a device that made its own key (`{made[0]['key']['fingerprint']}`, {said}):"]
        listed = made[0]["the_words_on_the_panel"]
        shown = " ".join(listed[:3]) + (" … " + listed[-1] if listed else "")
        stayed = "stayed" if made[0]["checks"]["the_key_stays"] else "changed"
        lines.append(f"- the bare word `backup` made the panel list `{shown}`; the device answered "
                     f"`{made[0].get('answer')}`, and the key {stayed};")
        lines.append(f"- a `slip77` request answered `{(made[1].get('answer') or '')[:12]}…`;")
        lines.append(f"- the `backup` request of the legacy left the device at `{made[2]['fingerprint_after']}`.")
    return "\n".join(lines) + "\n"


def run(args, port) -> dict:
    """The command table on a console that is open, written to `args.out`. A board whose boot
    report is still to come is read as it boots first. The console is closed at the end."""
    more = ["--wallet=real"] if args.real else None
    restart = (lambda: LoopbackPort("regtest", more=more)) if args.loopback else None
    device = j.Device(port, args.out, restart)
    core = None
    report = {
        "began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "target": "loopback" if args.loopback else args.port,
        "target_kind": "loopback" if args.loopback else "board",
        "identity": None,
        "image": None,
        "requests": [],
    }
    try:
        if args.port and args.booted and not wait_for_boot(device.port, 180.0):
            raise j.JourneyError("the board did not come up in 180 s")
        report["identity"] = device.control("!identity")
        report["image"] = report["identity"].get("image")
        if args.image:
            report["image_expected"] = image_identity(args.image)
            report["image_is_the_file"] = (
                report["image"].get("bytes") == report["image_expected"]["bytes"]
                and report["image"].get("crc32") == report["image_expected"]["crc32"]
            )
            if not report["image_is_the_file"]:
                raise j.JourneyError(f"the board does not run {args.image}: {report['image']}")
        if not args.no_core:
            core = j.Core(args.bitcoind)
        device.fresh()
        j.unlock_with(device, j.TEST_WORDS)
        report["requests"] = the_table(device, core, args.out)
    except (j.JourneyError, KeyError, ValueError, OSError) as error:
        print(f"!! {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        if core is not None:
            core.stop()
        try:
            device.port.send("!reset")  # the device is left as the journeys leave it: fresh
        except (OSError, SystemExit):
            pass
        device.port.close()
        device.log.close()
        report["ok"] = "error" not in report
        (args.out / "commands.json").write_text(json.dumps(report, indent=2) + "\n")
        (args.out / "commands.md").write_text(table(report))
        failed = [
            f"{record['name']}: {key}"
            for record in report["requests"]
            for key, value in (record.get("checks") or {}).items()
            if value is False
        ]
        print(f"{'DONE' if report['ok'] else 'FAIL'}: commands.json and commands.md are in {args.out}", flush=True)
        if failed:
            print(f"the host's judgement fails on {len(failed)} checks: " + "; ".join(failed), flush=True)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ask the device for every request the host can make of it, and write down what it answers."
    )
    parser.add_argument("--loopback", action="store_true", help="the device that is all console on the host")
    parser.add_argument("--real", action="store_true", help="with the real wallet (needs --loopback)")
    parser.add_argument("--port", help="a board's console, as tools/console.py takes it")
    parser.add_argument("--booted", action="store_true", help="the boot report of the board is still to come")
    parser.add_argument("--image", type=Path, help="the image the board is expected to run")
    parser.add_argument("--out", type=Path, default=Path("/tmp/specte-commands"))
    parser.add_argument("--no-core", action="store_true", help="no signature is judged by Bitcoin Core")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    args = parser.parse_args()
    if args.loopback == bool(args.port):
        parser.error("one of --loopback or --port")
    if args.real and not args.loopback:
        parser.error("--real is for --loopback")
    try:
        j.self_check()
    except j.JourneyError as error:
        print(f"!! {error}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    more = ["--wallet=real"] if args.real else None
    port = LoopbackPort("regtest", more=more) if args.loopback else SerialPort(args.port, 115200)
    return 0 if run(args, port)["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
