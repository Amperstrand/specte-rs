#!/usr/bin/env python3
"""The wallet's side of the wire: what a wallet writes on it, and what it reads back (#333).

`journey.py --loopback --real --journey usb-sign` drives it. The loopback of the run has its
wire on a port of its own (`--usb=<host>:<port>`, `rust/board/README.md`, "The wire of
Specter-DIY on a port"), and the journey plays the wallet on it:

- the wallet finds the device: `fingerprint` on the wire is the fingerprint of its key;
- a PSBT that Bitcoin Core made on regtest goes in as `sign <psbt>`, in the form the client
  of the legacy writes it (`hwidevice.py`: two ends of a line, the command, an end of a
  line), in writes of 64 bytes as a serial link gives them to the device (`usb.read(64)`);
- the device answers `ACK` and opens the review on its panel: the review the console's `sign`
  opens, read from its pixels as `qr_sign.py` reads it;
- nothing comes on the wire before a user taps: the journey taps `Cancel` once (the wire
  answers the refusal of the legacy, and no PSBT), then `Confirm`, on the console as the
  other journeys tap;
- the signed PSBT is read from the wire to its end of a line. An answer that is cut short is
  not taken for one, nor is a refusal;
- Core judges it: finalized, taken to the mempool, mined, and the block is read;
- the same PSBT is signed over the console (`sign`): the two answers are one sha256.

What is judged with is `qr_sign.py`'s: the review read from the pixels, the signing over the
console, Core's verdict with the height of its block. The wire's own log (`wire.log`) keeps
every byte that went and came. The words are the test mnemonic of the stories: never a real
key. Frames are drawn for the story, of the wire and never of the panel (`NN-wire-*.png`).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import select
import socket
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import console  # noqa: E402
import qr_sign  # noqa: E402
import usb_wire  # noqa: E402

ACK = usb_wire.ACK  # b"ACK\r\n"
END = b"\r\n"
START_OVER = END * 2  # what the client of the legacy writes before its command (hwidevice.py)
READ = 64  # the bytes of a read of the legacy on its wire (usb.py:110)
PAUSE = 0.005  # seconds between two writes: a serial link gives them one after another
CONNECT_TIMEOUT = 5.0
ACK_TIMEOUT = 10.0  # the client of the legacy waits 3 s for the ACK (hwidevice.py)
STILL = 0.5  # seconds of silence of the wire after the ACK, before anyone taps
TAP_WAIT = 0.3  # seconds the answer is waited for after a tap
ANSWER_TIMEOUT = 30.0
MAX_TAPS = 8
QUIET = 0.3  # seconds of silence of the console before it is read to the end
FIRST_LINE = 10.0  # seconds the first line of the console may take after the ACK
CANCELLED = "error: User cancelled"  # what the legacy answers when the user refuses
PSBT_MAGIC = qr_sign.PSBT_MAGIC
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SHOWN = 40  # characters of a long line of the wire that a log and a frame show


class UsbSignError(Exception):
    """A host-side wire or signing journey failure."""


# The framing, as bytes.


def writes_of(command: bytes) -> list[bytes]:
    """What the wallet writes for one command: the form of the client of the legacy
    (`prepare_cmd`, hwidevice.py: two ends of a line, the command, an end of a line), in
    writes of 64 bytes."""
    return usb_wire.reads_of(START_OVER + command + END, READ)


def the_answer(data: bytes) -> bytes:
    """The answer in what came after the ACK, without its end of a line.

    An answer of the legacy ends with `\\r\\n` and holds no other. What has no end is cut
    short, and is not taken for an answer; what follows the end is not the answer's."""
    end = data.find(END)
    if end < 0:
        raise UsbSignError(f"an answer without its end of a line: {len(data)} bytes came, "
                           f"{data[:SHOWN]!r} first")
    if data[end + len(END):]:
        raise UsbSignError(f"the device wrote more after the answer: "
                           f"{data[end + len(END):end + len(END) + SHOWN]!r}")
    return data[:end]


def psbt_of(answer: bytes) -> bytes:
    """The bytes of the PSBT the wire answered. The refusal of the user is not one, and no
    line of error is; nor is what does not decode to a PSBT."""
    text = answer.decode("ascii", "replace")
    if text.startswith("error"):
        raise UsbSignError(f"the device refused on the wire: {text}")
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise UsbSignError(f"the wire answered what is not a PSBT in base64: {text[:SHOWN]!r}") from None
    if not raw.startswith(PSBT_MAGIC):
        raise UsbSignError(f"the bytes of the wire do not start with the magic of a PSBT: {raw[:8].hex()}")
    return raw


def shown(data: bytes) -> str:
    """A line of the wire as the log and a frame show it: whole when short, its head and its
    count when long."""
    text = data.decode("ascii", "replace")
    return text if len(text) <= SHOWN + 12 else f"{text[:SHOWN]}... ({len(data)} bytes)"


# The wire, from the side of the wallet.


class Request:
    """One command on one connection, as the client of the legacy makes one: written, then
    acknowledged, then answered when the user has tapped (or at once). The answer is read to
    its end of a line or not at all."""

    def __init__(self, wire: "Wire", sock: socket.socket, command: bytes):
        self.wire = wire
        self.sock = sock
        self.command = command
        self.writes = writes_of(command)
        self.came = b""
        self.ended = False  # the device ended the connection
        self.ack_after_ms: int | None = None
        self.before_the_user = b""  # what came in the silence after the ACK, before anyone tapped
        self._began = time.monotonic()
        self._open = True

    def __enter__(self) -> "Request":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def _read(self, seconds: float, done) -> bool:
        """Reads until `done` holds of what came, or `seconds` pass, or the device ends the
        connection (kept in `ended`: an answer cut short, unless `done` holds)."""
        end = time.monotonic() + seconds
        while not done(self.came):
            left = end - time.monotonic()
            if left <= 0 or self.ended:
                return False
            there, _, _ = select.select([self.sock], [], [], left)
            if not there:
                continue
            try:
                data = self.sock.recv(65536)
            except (BlockingIOError, InterruptedError):
                continue
            except OSError:
                data = b""
            if not data:
                self.ended = True
                continue
            self.wire.say(f"< +{(time.monotonic() - self._began) * 1000:7.1f} ms {shown(data)!r}")
            self.came += data
        return True

    def _send(self, needs_user: bool) -> None:
        for data in self.writes:
            self.sock.sendall(data)
            self.wire.say(f"> {data!r}")
            time.sleep(self.wire.pause)
        got = self._read(self.wire.ack_timeout,
                         lambda came: len(came) >= len(ACK) or ACK[:len(came)] != came)
        if not got or not self.came.startswith(ACK):
            raise UsbSignError(f"no ACK on the wire for {shown(self.command)}: the device wrote "
                               f"{self.came[:SHOWN]!r}"
                               + (" and ended the connection" if self.ended else ""))
        self.ack_after_ms = round((time.monotonic() - self._began) * 1000)
        if needs_user:
            # the wire confirms nothing by itself: nothing may come before a tap, not even in
            # the read that carried the ACK
            self._read(self.wire.still, lambda came: False)
            self.before_the_user = self.came[len(ACK):]

    def _whole(self, came: bytes) -> bool:
        return END in came[len(ACK):]

    def came_whole(self, seconds: float = TAP_WAIT) -> bool:
        """Whether the whole answer is here after at most `seconds`. A connection the device
        ends first is an answer cut short, and is said so."""
        self._read(seconds, self._whole)
        if not self._whole(self.came) and self.ended:
            raise UsbSignError(f"the device ended the wire after {len(self.came) - len(ACK)} bytes, "
                               f"without the end of the answer: {self.came[len(ACK):len(ACK) + SHOWN]!r}")
        return self._whole(self.came)

    def answer(self, seconds: float = ANSWER_TIMEOUT) -> dict:
        """The answer, read to its end of a line. Said: the command, its writes, when the ACK
        came, and the answer itself."""
        self.came_whole(seconds)
        body = the_answer(self.came[len(ACK):])
        return {
            "command": self.command.decode("latin-1"),
            "writes": len(self.writes),
            "bytes_written": sum(len(data) for data in self.writes),
            "ack_after_ms": self.ack_after_ms,
            "answer": body.decode("latin-1"),
            "answer_bytes": len(body),
            "ms": round((time.monotonic() - self._began) * 1000),
        }

    def close(self) -> None:
        if self._open:
            self.wire.say("--- the connection is closed")
            try:
                self.sock.close()
            except OSError:
                pass
            self._open = False


class Wire:
    """The wire from the side of the wallet: a connection per command, as the client of the
    legacy connects. Every byte that goes and comes is said to `log`, a line each."""

    def __init__(self, address: tuple[str, int], log=None, pause: float = PAUSE, still: float = STILL,
                 ack_timeout: float = ACK_TIMEOUT):
        self.address = (address[0], int(address[1]))
        self.log = log
        self.pause = pause
        self.still = still
        self.ack_timeout = ack_timeout

    def say(self, line: str) -> None:
        if self.log is not None:
            self.log(line)

    def open(self, command: bytes, needs_user: bool = True) -> Request:
        """The command on the wire: written, and acknowledged. `needs_user` says a tap is
        waited for before the answer: what comes in the silence after the ACK is kept, in
        `before_the_user`."""
        try:
            sock = socket.create_connection(self.address, timeout=CONNECT_TIMEOUT)
        except OSError as error:
            raise UsbSignError(f"nothing listens for the device on {self.address[0]}:{self.address[1]}: "
                               f"{error}") from None
        sock.setblocking(False)
        request = Request(self, sock, command)
        try:
            request._send(needs_user)
        except BaseException:
            request.close()
            raise
        return request

    def ask(self, command: bytes) -> dict:
        """A command that needs no user: written, acknowledged, answered."""
        with self.open(command, needs_user=False) as request:
            return request.answer()


def address_of(host_port: str) -> tuple[str, int]:
    """`HOST:PORT` of a flag `--usb=`, as the loopback takes it."""
    host, _, port = host_port.rpartition(":")
    if not port.isdigit():
        raise UsbSignError(f"not HOST:PORT: {host_port!r}")
    return host or "127.0.0.1", int(port)


# The console, while the wire waits.


def console_says(device, quiet: float = QUIET, first: float = FIRST_LINE) -> list[dict]:
    """What the console has to say of what the wire asked, read to its silence: the events,
    every line logged as the lines of the run are. The first line may take `first` seconds:
    the ACK goes on the wire before the device looks at the command."""
    port = device.port
    was = port.quiet_seconds
    port.quiet_seconds = quiet
    events: list[dict] = []
    began = time.monotonic()
    try:
        while True:
            raw = port.readline()
            if raw is None:
                if events or time.monotonic() - began >= first:
                    return events
                continue
            device.say(f"< {raw.decode('utf-8', errors='replace')}")
            event = console.event_of(raw)
            if event is None:
                continue
            events.append(event)
            if event.get("event") == "screen":
                device.screen = event
    finally:
        port.quiet_seconds = was


# A frame of the wire, for the story.


def draw_wire_frame(title: str, lines: list[tuple[str, bytes]], out_png: Path, width: int = 480) -> Path:
    """A frame of what went and came on the wire, drawn on the wallet's side: never the
    panel's. `lines` are (`>` what the wallet wrote, `<` what it read, `` a word of the
    frame, the bytes); a long one is shown by its head and its count."""
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(FONT, 15)
    except OSError:
        font = ImageFont.load_default()
    rows = [title]
    for way, data in lines:
        # the ends of a line are shown as what they are: a frame holds no line of its own
        text = shown(data).replace("\r", "\\r").replace("\n", "\\n")
        rows.append(f"{way} {text}".strip())
    image = Image.new("RGB", (width, max(24 + 22 * len(rows), 120)), (12, 14, 18))
    draw = ImageDraw.Draw(image)
    for at, row in enumerate(rows):
        draw.text((12, 14 + 22 * at), row, fill=(139, 148, 158) if at == 0 else (230, 237, 243), font=font)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_png)
    return out_png


def _shot(picture: Path | None) -> str:
    return picture.name if picture else ""


def _frame_of(beside: str, what: str, lines: list[tuple[str, bytes]], out_dir: Path, title: str) -> str:
    """The frame of the wire, named with the number of the picture of the device it goes with."""
    picture = out_dir / f"{beside[:2]}-wire-{what}.png"
    return picture.name if draw_wire_frame(title, lines, picture) else ""


# The journey.


def _one_signature(
    device,
    core,
    wire: Wire,
    out_dir: Path,
    files: Path,
    form: dict,
    fingerprint: str,
    xpub: str,
    *,
    ocr: bool = True,
    refuse: bool = True,
    over_the_console: bool = True,
    tap_wait: float = TAP_WAIT,
) -> dict:
    """One signature by the wire. The record (`form`) says what was shown, read and judged;
    said back: the checks."""
    checks: dict[str, bool] = form.setdefault("checks", {})  # what held so far goes on record
    files.mkdir(parents=True, exist_ok=True)
    wire.say(f"=== the wallet on the wire of the device, {wire.address[0]}:{wire.address[1]}, "
             f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")

    # 1. the wallet finds the device
    found = wire.ask(b"fingerprint")
    checks["the_wire_says_the_fingerprint_of_the_key"] = found["answer"] == fingerprint
    form["the_wallet_finds_the_device"] = {"answer": found["answer"], "ack_after_ms": found["ack_after_ms"]}

    # 2. the PSBT of Core, for the coin of the device's account
    form["funded"] = core.fund(fingerprint, xpub)
    psbt_b64 = core.psbt()
    psbt_bytes = base64.b64decode(psbt_b64)
    asked = qr_sign._describe_psbt(core, psbt_b64)
    form["unsigned_psbt_bytes"] = len(psbt_bytes)
    form["unsigned_psbt_sha256"] = hashlib.sha256(psbt_bytes).hexdigest()
    form["outputs"] = asked["outputs"]
    (files / "unsigned.psbt").write_bytes(psbt_bytes)
    request = b"sign " + psbt_b64.encode("ascii")

    def the_review() -> dict:
        """The screen the console tells of, since the wire was asked."""
        return _last_screen(console_says(device))

    # 3. the review the console's `sign` opens for the same PSBT, refused there: the wire
    #    has to open this one, not another
    events, ack = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt_b64}), 120.0)
    if not ack or not ack.get("ok"):
        raise UsbSignError(f"the device refused the sign request of the console: {ack}")
    over = _last_screen([*events, *console_says(device)])  # the review is told after the ack
    device.on_screen("Cancel")
    device.command(json.dumps({"cmd": "click", "text": "Cancel"}), 120.0)
    form["the_review_over_the_console"] = {"screen": over}

    def same_review(screen: dict) -> bool:
        """Whether a screen is the review the console opened: what it shows, not its number."""
        keys = ("template", "title", "message", "note", "popup", "buttons")
        return bool(over) and {key: screen.get(key) for key in keys} == {key: over.get(key) for key in keys}

    def is_the_review(screen: dict) -> bool:
        """The review of a transaction of the device's coin, with `Cancel` and `Confirm`."""
        return (
            screen.get("template") == "transaction"
            and [button.get("text") for button in screen.get("buttons") or []] == ["Cancel", "Confirm"]
            and str(screen.get("title") or "").startswith("Inputs:")
            and (not asked["inputs"] or asked["inputs"][0] in str(screen.get("title") or ""))
        )

    checks["the_console_opens_the_review_with_cancel_and_confirm"] = is_the_review(over)

    still_before_a_tap: list[bool] = []

    # 4. the request on the wire, refused by the user: the same review, and the wire answers
    #    the refusal of the legacy, and no PSBT
    def said_on_the_wire() -> None:
        device.say(f"> wire: sign ({len(request)} bytes, {len(writes_of(request))} writes)")

    def asked_the_wire() -> Request:
        """The request on the wire, acknowledged; said at once when the device wrote before
        anyone tapped: nothing more is asked of a device that signs unasked."""
        said_on_the_wire()
        waiting = wire.open(request)
        still_before_a_tap.append(waiting.before_the_user == b"")
        checks["nothing_comes_on_the_wire_before_the_user_taps"] = bool(still_before_a_tap) and all(still_before_a_tap)
        if waiting.before_the_user:
            waiting.close()
            raise UsbSignError(f"the device wrote {len(waiting.before_the_user)} bytes before anyone tapped: "
                               f"{waiting.before_the_user[:SHOWN]!r}")
        return waiting

    if refuse:
        with asked_the_wire() as waiting:
            screen = the_review()
            panel = _shot(device.picture("usb-sign-refused"))
            device.on_screen("Cancel")
            back = device.command(json.dumps({"cmd": "click", "text": "Cancel"}), 120.0)
            refused = waiting.answer()
        checks["the_wire_opens_for_a_refused_request_the_review_the_console_opens"] = (
            same_review(screen) and is_the_review(screen)
        )
        checks["a_request_the_user_refuses_answers_the_refusal_of_the_legacy"] = (
            refused["answer"] == CANCELLED
        )
        try:
            psbt_of(refused["answer"].encode("latin-1"))
            checks["no_psbt_comes_back_for_a_request_the_user_refuses"] = False
        except UsbSignError:
            checks["no_psbt_comes_back_for_a_request_the_user_refuses"] = True
        form["the_refusal"] = {
            "screen": screen,
            "picture": panel,
            "the_wire": {
                "screen": back,
                "picture": _frame_of(panel, "refusal",
                                     [("", f"{len(waiting.writes)} writes of the wallet".encode()),
                                      (">", START_OVER), (">", request + END), ("<", ACK),
                                      ("", b"the user taps Cancel"),
                                      ("<", refused["answer"].encode("latin-1") + END)],
                                     out_dir, "the wire: the wallet asks, the user refuses"),
                "answer": refused["answer"],
                "ack_after_ms": refused["ack_after_ms"],
            },
        }
        (files / "refused.txt").write_text(refused["answer"] + "\n", encoding="utf-8")

    # 5. the request on the wire: the ACK, then the review on the panel
    with asked_the_wire() as waiting:
        screen = the_review()
        picture = _shot(device.picture("usb-sign-review"))
        review_shot = out_dir / picture if picture else None
        form["the_review"] = {"screen": screen, "picture": picture}
        form["the_request"] = {
            "screen": screen,
            "picture": _frame_of(picture, "request",
                                 [("", f"{len(waiting.writes)} writes of the wallet".encode()),
                                  (">", START_OVER), (">", request + END), ("<", ACK)],
                                 out_dir, "the wire: the wallet writes a PSBT, the device acknowledges"),
            "writes": len(waiting.writes),
            "bytes": len(request),
            "ack_after_ms": waiting.ack_after_ms,
        }
        checks["the_wire_opens_the_review_the_console_opens"] = same_review(screen) and is_the_review(screen)
        if ocr and review_shot is not None:
            seen = qr_sign.read_review_panel(review_shot, [output["address"] for output in asked["outputs"]])
            form["the_review_read_from_the_pixels"] = seen
            checks["the_review_shows_the_amounts_of_the_outputs"] = (
                bool(seen["amounts"])
                and sorted(seen["amounts"]) == sorted(output["amount"] for output in asked["outputs"])
            )
            checks["the_review_shows_the_addresses_of_the_outputs"] = bool(seen["address_matches"]) and all(
                match["matched"] for match in seen["address_matches"]
            )

        # 6. the user confirms on the console, tap after tap, until the wire has the answer
        taps = 0
        after: dict = {}
        while not waiting.came_whole(tap_wait):
            if taps >= MAX_TAPS:
                raise UsbSignError(f"{MAX_TAPS} taps of Confirm, and the wire is still waiting")
            device.on_screen("Confirm")
            after = device.command(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
            taps += 1
        answered = waiting.answer()
    device.say(f"! the wire answered {answered['answer_bytes']} bytes, {answered['ms']} ms after the first write")
    form["taps"] = taps
    form["the_answer"] = {
        "screen": after,
        "picture": _frame_of(picture, "answer",
                             [("", f"the user taps Confirm, {taps} time{'s' if taps != 1 else ''}".encode()),
                              ("<", ACK), ("<", answered["answer"].encode("latin-1") + END)],
                             out_dir, "the wire: the wallet reads the signed transaction"),
        "bytes": answered["answer_bytes"],
        "ms": answered["ms"],
    }
    signed_bytes = psbt_of(answered["answer"].encode("latin-1"))
    signed_b64 = base64.b64encode(signed_bytes).decode("ascii")
    checks["the_signed_transaction_is_the_one_that_was_sent"] = (
        core.ask("decodepsbt", signed_b64).get("tx", {}).get("txid") == asked["txid"]
    )
    form["signed_psbt_bytes"] = len(signed_bytes)
    form["signed_psbt_sha256"] = hashlib.sha256(signed_bytes).hexdigest()
    (files / "signed-from-the-wire.psbt").write_bytes(signed_bytes)

    # 7. the same PSBT over the console: one sha256
    if over_the_console:
        console_bytes = base64.b64decode(qr_sign._sign_over_console(device, psbt_b64))
        (files / "signed-from-console.psbt").write_bytes(console_bytes)
        form["signed_over_the_console_sha256"] = hashlib.sha256(console_bytes).hexdigest()
        checks["the_same_bytes_as_over_the_console"] = console_bytes == signed_bytes

    # 8. Core judges: finalized, taken to its mempool, mined
    judged = qr_sign._judge_with_height(core, signed_b64)
    form["judged"] = judged
    checks["core_finalizes_it"] = judged.get("complete") is True
    checks["core_takes_it_to_its_mempool"] = judged.get("mempool") is True
    checks["core_mines_it"] = judged.get("confirmations", 0) >= 1 and judged.get("blockheight") is not None
    return checks


def _last_screen(events: list[dict]) -> dict:
    screens = [event for event in events if event.get("event") == "screen"]
    return screens[-1] if screens else {}


def run_journey(
    device,
    core,
    out_dir: Path,
    address: tuple[str, int],
    fingerprint: str,
    xpub: str,
    *,
    ocr: bool = True,
    refuse: bool = True,
    over_the_console: bool = True,
    still: float = STILL,
    tap_wait: float = TAP_WAIT,
) -> dict:
    """The journey `usb-sign`: a PSBT in by the wire, refused once by the user, confirmed on
    the panel, read back signed from the wire, mined by Core, and the same bytes as the
    console's `sign`. The record says what was shown, read and judged, and where the journey
    stopped when it did."""
    began = time.monotonic()
    files = out_dir / "usb-sign"
    files.mkdir(parents=True, exist_ok=True)
    record: dict = {"name": "usb-sign", "checks": {}, "the_port_listens_on": [address[0], address[1]]}
    if core is None:
        record["error"] = "the signature by the wire is judged by Bitcoin Core: the journey needs it"
        return record
    with (files / "wire.log").open("a", encoding="utf-8") as log:
        wire = Wire(address, log=lambda line: _say(log, line), still=still)
        try:
            record["checks"] = _one_signature(
                device, core, wire, out_dir, files, record, fingerprint, xpub,
                ocr=ocr, refuse=refuse, over_the_console=over_the_console, tap_wait=tap_wait,
            )
        except Exception as error:  # it goes on record whatever the device did
            record["error"] = f"{type(error).__name__}: {error}"
            frame = traceback.extract_tb(error.__traceback__)[-1]
            record["where"] = f"{Path(frame.filename).name}:{frame.lineno} {frame.name}"
    record["seconds"] = round(time.monotonic() - began, 3)
    record["ok"] = "error" not in record and bool(record["checks"]) and all(record["checks"].values())
    (files / "usb-sign.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def _say(log, line: str) -> None:
    log.write(line[:400] + "\n")
    log.flush()
