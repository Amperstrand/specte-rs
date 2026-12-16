#!/usr/bin/env python3
"""The journeys of a device whose key is on a Satochip smartcard, judged from the host.

The device is the loopback with a Satochip in its smartcard slot (`--smartcard=unix:<socket>`,
`rust/board/device/examples/loopback/common.rs`): the socket of a relay that holds the card
(`satochip-tool serve --reader <name> --socket <path>`, or `--sim <host:port>` for the simulator
of the applet). The card keeps the seed and the PIN; the device asks it for what it signs and
never holds more than public keys (`rust/satochip/src/key.rs`).

Nothing of a journey takes the device's word for itself:

- before the PIN the device answers nothing of the key (`fingerprint`, `xpub`, `listwallets`
  are refused);
- after it the device answers the fingerprint and the account key of the public test vector
  (BIP-84 on testnet), derived here from the words (`journey.py`);
- a transaction built by Core for the account is signed through the card and judged by Core:
  finalized, taken to the mempool, mined (`journey.Core`);
- a message is signed through the card, and the signature is recovered here against the key
  derived here (`commands.recovers`);
- `slip77` and the export of the recovery phrase are refused: the seed never leaves the card;
- `Lock device` asks the PIN again, a locked device shows no transaction, and a reset of the
  device keeps nothing of the key (`journey.journey_session`).

What is opt-in, because it changes the card or costs it a try: `--wrong-pin` (one wrong PIN: one
of the card's tries, given back by the right one), `--change-pin` (the PIN is changed and
changed back), `--wipe-device` (the device is wiped: the card keeps its seed and its PIN).
`--provision` is for a card that has a PIN and no seed: the test vector is written to it, from
the recovery screen of the device. A card that has no PIN is refused by the device with the line
that says to set it up from a host, and the run ends there.

A run writes what it saw to a directory: every line of the console, the pictures it took, and
one `satochip-journey.json` that says of each journey whether it passed, and what it measured.
The exit code is 0 when every journey passed.

On a board: `SPECTE_LOOPBACK` names a program that is the console of the board over its standard
streams (a line in, its lines out; the arguments of the loopback are its own and are not the
board's), and the journeys run as they do on the loopback. A board one reaches in turns, for a
bench that keeps it to itself between them, is run with `--only`: the journeys named, comma
apart, in as many runs as there are turns. Before them the device is unlocked where it asks for
the PIN, unless the run is of a device as it boots (`boot`, `wrong-pin`, or `provision`).

    python3 rust/board/tools/satochip_journey.py --socket /tmp/satochip.sock --pin 1234 --out /tmp/satochip-journey
    python3 rust/board/tools/satochip_journey.py --socket /tmp/satochip.sock --pin 1234 --provision --wrong-pin \\
        --change-pin 5678 --wipe-device

On a board with a Satochip in its slot (the feature `satochip` of `specte-board`), once
`hw_worker.py --no-journey` brought it up: `--port` is the console that the `--then` of the
worker got, and there is no socket, the board talks to its card itself. The board is reset over
its console before the journeys, as the loopback is started anew, so a journey that wants a
device as it boots (`boot`, `wrong-pin`, `provision`) finds one whatever the last run left;
`--booted` is for a board that was reset already and whose boot report is still to come.

    python3 rust/board/tools/satochip_journey.py --port 'rfc2217://host:port' --pin 1234 --out /tmp/satochip-journey
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import commands as c  # noqa: E402
import journey as j  # noqa: E402
from console import LoopbackPort, SerialPort, wait_for_boot  # noqa: E402

PIN_ENTRY = "Enter your PIN code"
PIN_SETUP = "Choose your PIN code"
PIN_ERROR = "PIN error"
PIN_CHANGED = "Success!"
OK = "OK"
BACK = "Back"
SMARTCARD_FLAG = "--smartcard=unix:"


def click(device: j.Device, text: str, timeout: float = 60.0) -> dict:
    return device.command(json.dumps({"cmd": "click", "text": text}), timeout)


def texts(screen: dict) -> list[str]:
    """The buttons a screen lists, without the icons of the font."""
    return [(button.get("text") or "").strip() for button in screen.get("buttons") or []]


def seen(screen: dict) -> dict:
    return {key: screen.get(key) for key in ("title", "message", "popup")} | {"buttons": texts(screen)}


def enter_pin(device: j.Device, pin: str) -> dict:
    """The PIN, as a user types it. Said: the screen that follows."""
    return device.command(json.dumps({"cmd": "pin", "value": pin}), 120.0)


def screen_now(device: j.Device) -> dict:
    return device.command(json.dumps({"cmd": "screen"}))


def unlocked(device: j.Device, pin: str) -> bool:
    """The device at its main menu, the PIN entered where it was asked for (after the warning
    of a card with tries spent, where it boots on one). Said: whether it is the menu (and not
    an alert, or the menu that asks for a key to be made)."""
    screen = screen_now(device)
    if "attempts" in str(screen.get("message")) and OK in texts(screen):
        click(device, OK)
        screen = screen_now(device)
    if screen.get("title") == PIN_ENTRY:
        screen = enter_pin(device, pin)
    return "Lock device" in texts(screen)


def back_to_main(device: j.Device) -> dict:
    """The main menu again: a tap of `Back` at a time, and of `Cancel` on a prompt that
    offers no way back. Said: the screen, when it is the menu."""
    for _ in range(8):
        screen = screen_now(device)
        if "Lock device" in texts(screen):
            return screen
        way = next((text for text in texts(screen) if text.endswith(BACK)), None) or next(
            (text for text in texts(screen) if text == "Cancel"), None)
        if way is None:
            break
        click(device, way)
    raise j.JourneyError(f"the device is not back at its main menu: {seen(screen)}")


# The journeys.


def journey_boot(device: j.Device) -> dict:
    """The device comes up on a card: it says what is in its slot, asks for the PIN of the card,
    and answers nothing of the key before it."""
    record = {"name": "boot", "checks": {}}
    began = time.monotonic()
    identity = device.control("!identity")
    record["identity"] = {key: identity.get(key) for key in ("board", "crypto", "storage", "smartcard")}
    screen = screen_now(device)
    record["screen"] = seen(screen)
    record["picture"] = (device.picture("boot") or Path()).name
    if screen.get("title") == PIN_SETUP:
        raise j.JourneyError(
            "the device asks for a PIN to be chosen: the card has none. The device does not set a "
            "card up (satochip-tool setup does), and this run is at its end"
        )
    checks = record["checks"]
    checks["says_a_satochip_is_in_the_slot"] = identity.get("smartcard") == "satochip"
    checks["the_wallet_is_the_real_one"] = identity.get("crypto") == "specte-wallet"
    checks["asks_for_the_pin_of_the_card"] = screen.get("title") == PIN_ENTRY
    answered = {request: device.host(request) for request in ("fingerprint", f"xpub {j.path_text(j.ACCOUNT)}", "listwallets")}
    record["answered_before_the_pin"] = answered
    checks.update({f"refuses_{request.split()[0]}_before_the_pin": answer.startswith("error") for request, answer in answered.items()})
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_wrong_pin(device: j.Device, pin: str) -> dict:
    """A wrong PIN: the card counts it, the device says how many tries it has left, and asks
    for the PIN again."""
    record = {"name": "wrong-pin", "checks": {}}
    began = time.monotonic()
    events, _ = device.ask(json.dumps({"cmd": "pin", "value": "0000" if pin != "0000" else "1111"}), 120.0)
    shown = [event for event in events if event.get("event") == "screen"]
    alert = seen(shown[-1]) if shown else {}
    record["alert"] = alert
    record["picture"] = (device.picture("pin-error") or Path()).name
    click(device, OK)
    screen = screen_now(device)
    record["checks"] = {
        "says_pin_error": alert.get("title") == PIN_ERROR,
        "counts_the_tries_of_the_card": "attempts left" in str(alert.get("message")),
        "asks_for_the_pin_again": screen.get("title") == PIN_ENTRY,
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_unlock(device: j.Device, pin: str, provision: bool) -> dict:
    """The PIN of the card opens either the main menu of its key, or (a card with no seed) the
    menu that asks for one; with `provision` the test vector is written to the card from the
    recovery screen."""
    record = {"name": "provision" if provision else "unlock", "checks": {}}
    began = time.monotonic()
    screen = screen_now(device)
    if screen.get("title") == PIN_ENTRY:
        screen = enter_pin(device, pin)
    record["after_the_pin"] = seen(screen)
    buttons = texts(screen)
    if "Generate new key" in buttons:
        if not provision:
            raise j.JourneyError("the card has no seed: run again with --provision to write the test vector to it")
        record["card"] = "no seed before"
        click(device, "Enter recovery phrase")
        device.command(json.dumps({"cmd": "mnemonic", "value": j.TEST_WORDS}), 120.0)
        screen = click(device, j.DONE, 180.0)
        record["after_the_words"] = seen(screen)
        buttons = texts(screen)
    record["checks"]["opens_the_main_menu"] = "Lock device" in buttons
    if "Lock device" in buttons:
        record["picture"] = (device.picture("main-menu") or Path()).name
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_key(device: j.Device) -> dict:
    """What the device says of the key of the card is what the host derives from the words."""
    record = {"name": "key", "checks": {}}
    began = time.monotonic()
    said = j.key_of(device)
    record["said"] = said
    record["wallets"] = device.host("listwallets")
    fingerprint, xpub = j.account_of(j.TEST_WORDS)
    record["derived"] = {"fingerprint": fingerprint, "xpub": xpub}
    record["checks"] = {
        "fingerprint_is_the_vectors": said["fingerprint"] == fingerprint == j.TEST_FINGERPRINT,
        "xpub_is_derived_here": said["xpub"] == xpub,
        "xpub_is_the_vectors": said["xpub"] == j.TEST_XPUB,
        "the_default_wallet_is_there": "Default" in record["wallets"],
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_sign(device: j.Device, core: j.Core) -> dict:
    """A transaction of Core for the account of the card, signed through the card by tapping
    `Confirm`, and judged by Core."""
    record = {"name": "sign", "checks": {}}
    began = time.monotonic()
    record["funded"] = core.fund(j.TEST_FINGERPRINT, j.TEST_XPUB)
    record["signed"] = j.sign(device, core, record)
    record["checks"] = {
        "core_finalized": record["signed"]["complete"],
        "core_mempool": record["signed"].get("mempool", False),
        "core_mined": record["signed"].get("confirmations", 0) >= 1,
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_message(device: j.Device) -> dict:
    """A message is signed through the card after its prompt, and the signature recovers to the
    key derived here."""
    record = {"name": "signmessage", "checks": {}}
    began = time.monotonic()
    request = f"signmessage {c.path_text(c.SIGN_MESSAGE_PATH)} ascii:{c.MESSAGE.decode()}"
    asked = c.ask(device, request, "satochip-signmessage", tap="Confirm")
    record.update(asked)
    record["name"] = "signmessage"
    record["checks"] = {
        "answered": asked["kind"] == "answered",
        "signature_recovers_to_the_key_derived_here": c.recovers(asked["answer"], c.MESSAGE, c.public_key_at(c.SIGN_MESSAGE_PATH)),
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_refusals(device: j.Device) -> dict:
    """The seed never leaves the card: `slip77` is refused after its prompt, and the way to the
    recovery phrase is refused before the PIN is asked for."""
    record = {"name": "refusals", "checks": {}}
    began = time.monotonic()
    slip = c.ask(device, "slip77", "satochip-slip77", tap="Confirm", picture=False)
    record["slip77"] = slip["answer"]
    back_to_main(device)
    click(device, "Settings")
    click(device, "Show recovery phrase")
    events, ack = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
    record["phrase"] = {"ok": (ack or {}).get("ok"), "error": (ack or {}).get("error")}
    record["picture"] = (device.picture("phrase-refused") or Path()).name
    back_to_main(device)
    record["checks"] = {
        "slip77_is_refused": (slip["answer"] or "").startswith("error"),
        "the_recovery_phrase_is_refused": bool(ack) and not ack.get("ok"),
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_session(device: j.Device, psbt: str | None, pin: str) -> dict:
    """The session: `Lock device` asks the PIN of the card again, a locked device answers
    nothing and shows no transaction, and a reset keeps nothing (`journey.journey_session`)."""
    record = j.journey_session(device, psbt)
    record["name"] = "session"
    if not unlocked(device, pin):
        raise j.JourneyError(f"after the reset the PIN of the card did not open the main menu: {seen(screen_now(device))}")
    record["after"] = j.key_of(device)
    record["checks"]["the_same_key_after_the_reset"] = record["after"] == record["said_after_the_pin"]
    return record


def change_pin(device: j.Device, old: str, new: str) -> dict:
    """Settings, Device settings, Change PIN code: the old PIN, the new one twice, the alert
    that says it changed. Said: the screens on the way."""
    back_to_main(device)
    click(device, "Settings")
    click(device, "Device settings")
    click(device, "Change PIN code")
    way = {"old": seen(enter_pin(device, old))}
    if way["old"]["title"] == PIN_ERROR:
        raise j.JourneyError(f"the old PIN was refused: {way['old']}")
    way["new"] = seen(enter_pin(device, new))
    way["again"] = seen(enter_pin(device, new))
    click(device, OK)
    back_to_main(device)
    return way


def journey_change_pin(device: j.Device, old: str, new: str) -> dict:
    """The PIN is changed on the card, and changed back. In between the device is locked, the
    old PIN is refused and the new one opens the main menu. Whatever goes wrong after the card
    took the new PIN, the card is given back the old one, or the run says it could not."""
    record = {"name": "change-pin", "checks": {}}
    began = time.monotonic()
    record["to_new"] = change_pin(device, old, new)
    record["picture"] = (device.picture("pin-changed") or Path()).name
    try:
        click(device, "Lock device")
        refused = seen(enter_pin(device, old))
        record["old_after"] = refused
        click(device, OK)
        opened = seen(enter_pin(device, new))
        record["new_after"] = opened
        record["checks"] = {
            "the_alert_says_it_changed": record["to_new"]["again"].get("title") == PIN_CHANGED,
            "the_old_pin_is_refused": refused.get("title") == PIN_ERROR,
            "the_new_pin_opens_the_menu": "Lock device" in (opened.get("buttons") or []),
        }
    finally:
        # the card has the new PIN now: back to the old one from wherever the device is
        device.fresh()
        if not unlocked(device, new):
            raise j.JourneyError(f"the new PIN did not open the main menu: {seen(screen_now(device))}")
        record["to_old"] = change_pin(device, new, old)
        device.fresh()
        record["old_opens_again"] = seen(enter_pin(device, old))
        record["checks"]["changed_back"] = record["to_old"]["again"].get("title") == PIN_CHANGED
        record["checks"]["the_old_pin_opens_again"] = "Lock device" in (record["old_opens_again"].get("buttons") or [])
        record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_wipe(device: j.Device, pin: str) -> dict:
    """The device is wiped. The card is not: its PIN opens the main menu again and the key is
    the same."""
    record = {"name": "wipe-device", "checks": {}}
    began = time.monotonic()
    if not unlocked(device, pin):
        raise j.JourneyError(f"the PIN did not open the main menu: {seen(screen_now(device))}")
    back_to_main(device)
    click(device, "Settings")
    click(device, "Device settings")
    click(device, "Wipe the device")
    click(device, "Confirm")
    screen = screen_now(device)
    record["after_the_wipe"] = seen(screen)
    record["checks"]["asks_for_the_pin_of_the_card"] = screen.get("title") == PIN_ENTRY
    record["refused_before_the_pin"] = device.host("fingerprint")
    screen = enter_pin(device, pin)
    record["after_the_pin"] = seen(screen)
    record["checks"]["the_pin_of_the_card_opens_the_menu"] = "Lock device" in texts(screen)
    record["said"] = j.key_of(device) if "Lock device" in texts(screen) else None
    # the wipe of the spec leaves the device on main, as the legacy's does: the key is the
    # same, and its account key is said in the version of main
    main_xpub = j.base58(bytes.fromhex("0488b21e") + c.base58_decode(j.TEST_XPUB)[4:])
    record["checks"]["the_key_is_the_same"] = record["said"] == {
        "fingerprint": j.TEST_FINGERPRINT, "xpub": main_xpub,
    }
    record["checks"]["nothing_is_answered_before_the_pin"] = record["refused_before_the_pin"].startswith("error")
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def passed(record: dict) -> bool:
    return bool(record.get("checks")) and all(record["checks"].values()) and not record.get("error")


def table(report: dict) -> str:
    lines = [f"{'journey':<14} {'verdict':<6} s      checks"]
    for record in report["journeys"]:
        verdict = "PASS" if passed(record) else "FAIL"
        lines.append(f"{record['name']:<14} {verdict:<6} {str(record.get('seconds', '')):<6} {len(record.get('checks') or {})}"
                     + (f"  !! {record['error']}" if record.get("error") else ""))
    for record in report["journeys"]:
        for name, ok in (record.get("checks") or {}).items():
            lines.append(f"    {'ok' if ok else 'FAILS'}  {record['name']}: {name}")
    return "\n".join(lines)


def open_console(args) -> tuple[object, object]:
    """The console the journeys run on, and what starts it again (none for a board). With
    `--port` the device is a board with its card; without it, the loopback with the card that
    the socket names, which starts again for each journey that wants a device as it boots."""
    if args.port:
        return SerialPort(args.port, 115200), None
    more = ["--wallet=real", f"{SMARTCARD_FLAG}{args.socket}"]

    def start() -> LoopbackPort:
        return LoopbackPort("regtest", more=more)

    return start(), start


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive the journeys of a device whose key is on a Satochip, and judge them from the host.")
    parser.add_argument("--socket", help="the socket of the relay that holds the card (satochip-tool serve --socket)")
    parser.add_argument("--port", help="a board with a Satochip in its slot: its console, as tools/console.py takes it")
    parser.add_argument("--booted", action="store_true",
                        help="with --port: the board was reset already and its boot report is still to come")
    parser.add_argument("--pin", default=j.PIN, help="the PIN of the card")
    parser.add_argument("--out", type=Path, default=Path("/tmp/satochip-journey"))
    parser.add_argument("--no-core", action="store_true", help="no signature is judged by Bitcoin Core")
    parser.add_argument("--provision", action="store_true",
                        help="a card with a PIN and no seed: the test vector is written to it")
    parser.add_argument("--wrong-pin", action="store_true", help="one wrong PIN is entered (one try of the card)")
    parser.add_argument("--change-pin", metavar="NEW",
                        help="the PIN is changed to NEW and changed back (the old one is tried once in between)")
    parser.add_argument("--wipe-device", action="store_true", help="the device is wiped at the end (the card keeps everything)")
    parser.add_argument("--rpc-port", type=int, default=None, help="explicit localhost RPC port for the private regtest bitcoind")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    parser.add_argument("--only", default="",
                        help="the journeys to run, by name and comma apart (default: every one the flags ask for);"
                             " before them the device is unlocked, unless boot, wrong-pin or provision is one of them")
    args = parser.parse_args()
    if not args.socket and not args.port:
        parser.error("one of --socket (the loopback) or --port (a board)")
    if args.socket and args.port:
        parser.error("one of --socket or --port, not both")
    if args.booted and not args.port:
        parser.error("--booted is for a board (--port)")
    only = set(filter(None, args.only.split(",")))
    known = {"boot", "wrong-pin", "unlock", "provision", "key", "sign", "signmessage", "refusals",
             "session", "change-pin", "wipe-device"}
    unknown = only - known
    if unknown:
        parser.error(f"no journey of that name: {', '.join(sorted(unknown))}")

    def wanted(name: str) -> bool:
        """Whether a journey is of this run: every one by default, the named ones with `--only`."""
        return not only or name in only

    args.out.mkdir(parents=True, exist_ok=True)
    report: dict = {"journeys": [], "socket": args.socket, "port": args.port, "out": str(args.out)}
    core = None
    port = None
    try:
        if not args.no_core and (wanted("sign") or wanted("session")):
            core = j.Core(args.bitcoind, args.rpc_port, datadir=args.out)
            report["core"] = {"port": core.port}
        port, restart = open_console(args)
        device = j.Device(port, args.out, restart=restart)
        if args.booted or restart is not None:
            if not wait_for_boot(port, 120.0):
                raise j.JourneyError("the device did not come up in 120 s")
        else:
            # a board is not started again: it comes up as it boots over its console, where
            # `!reset` takes it (the loopback comes up where it starts)
            device.fresh()

        def done(record: dict, note: str = "") -> None:
            record["note"] = note
            report["journeys"].append(record)
            print(f"{'PASS' if passed(record) else 'FAIL'} {record['name']}"
                  + (f" ({record['seconds']} s)" if "seconds" in record else "")
                  + (f": {record['error']}" if record.get("error") else ""), flush=True)

        def journey(name: str, run, *rest) -> dict | None:
            """One journey, however the last one ended: a failure goes on record."""
            try:
                record = run(*rest)
            except (j.JourneyError, SystemExit, OSError, ValueError, KeyError) as error:
                record = {"name": name, "checks": {}, "error": f"{type(error).__name__}: {error}"}
                traceback.print_exc(file=(args.out / "errors.log").open("a", encoding="utf-8"))
            done(record)
            return record

        opened_name = "provision" if args.provision else "unlock"
        # the journeys that are of a device as it boots keep it where it asks for the PIN
        from_boot = (wanted("boot") or wanted("wrong-pin")
                     or (args.provision and wanted("provision")))
        if wanted("boot"):
            boot = journey("boot", journey_boot, device)
            if boot.get("error"):
                return 1
        elif not from_boot and not unlocked(device, args.pin):
            raise j.JourneyError(f"the PIN of the card did not open the main menu: {seen(screen_now(device))}")
        if args.wrong_pin and wanted("wrong-pin"):
            journey("wrong-pin", journey_wrong_pin, device, args.pin)
        if wanted(opened_name):
            opened = journey(opened_name, journey_unlock, device, args.pin, args.provision)
            if opened.get("error"):
                return 1
        if wanted("key"):
            journey("key", journey_key, device)
        if core is not None:
            if wanted("sign"):
                journey("sign", journey_sign, device, core)
            # a coin of its own for the transaction the locked device is asked for
            psbt = j.a_transaction_of_the_device(core)
        else:
            psbt = None
        if wanted("signmessage"):
            journey("signmessage", journey_message, device)
        if wanted("refusals"):
            journey("refusals", journey_refusals, device)
        if wanted("session"):
            journey("session", journey_session, device, psbt, args.pin)
        if args.change_pin and wanted("change-pin"):
            journey("change-pin", journey_change_pin, device, args.pin, args.change_pin)
        if args.wipe_device and wanted("wipe-device"):
            journey("wipe-device", journey_wipe, device, args.pin)
    except j.JourneyError as error:
        print(f"!! {error}", file=sys.stderr)
        report["error"] = str(error)
    finally:
        if port is not None:
            port.close()
        if core is not None:
            core.stop()
    report["ok"] = not report.get("error") and all(passed(record) for record in report["journeys"])
    (args.out / "satochip-journey.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(table(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
