#!/usr/bin/env python3
"""What the Python spec model answers the host in every place of a session.

The table of the Rust model is written by a test of the wallet
(`docs/research/experiments/2026-12-10-host-session-matrix/rust-model.md`). This script
writes the same table for the Python spec model, in the same places and with the same
requests (`rust/model/tests/support/commands.rs`), so that the two columns can be read side
by side.

    .venv/bin/python tools/host_session_matrix.py --write   # writes the page
    .venv/bin/python tools/host_session_matrix.py --check   # fails when the page is stale

The page is compared by a step of the gate (`tools/gate.sh`, after the Robot run of the spec
model), and `--write` as well as `--check` first hold `requirements()`: what the model must
answer whatever the page says.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.spec import SpecError, SpecModel, load_spec  # noqa: E402

PAGE = ROOT / "docs/research/experiments/2026-12-10-host-session-matrix/python-spec-model.md"

PIN = "1234"
WORDS = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
OTHER_WORDS = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong"
FINGERPRINT = "73c5da0a"
XPUB = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"
SIGN = (
    "sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC"
    "/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9"
    "RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1"
    "KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA"
)
DESCRIPTOR = f"wpkh([{FINGERPRINT}/44h/1h/0h]{XPUB}/0/*)"
# an address of the test mnemonic at m/84h/1h/0h/0/0 on regtest, as the real wallet answers
# `showaddr` (rust-model.md): the table of the spec has no example for the request
AN_ADDRESS = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"

# the eight places of rust/model/tests/support/commands.rs
PLACES = [
    ("no PIN set", "pin.setup.choose"),
    ("PIN set, locked", "pin.enter"),
    ("PIN entered, no key", "menu.init"),
    ("unlocked", "menu.main"),
    ("locked by `Lock device`", "pin.enter"),
    ("unlocked again", "menu.main"),
    ("export of the key: PIN asked", "pin.enter"),
    ("after a wipe", "pin.setup.choose"),
]
OPEN = [2, 3, 5]  # the places where the host is heard
# the five others: the four where the legacy has its hosts off, and the PIN prompt of the export,
# where the keystore of the legacy is locked
CLOSED = [p for p in range(len(PLACES)) if p not in OPEN]
# the screens where a device is closed to its host from its start: the list of `waits_for_pin`
# in the Rust model (rust/model/src/lib.rs), by hand as the places are. Every place is reached
# from `boot`, one of the eight, so the start rule is asked screen by screen in `requirements()`
CLOSED_AT_START = frozenset({
    "boot", "pin.setup.choose", "pin.setup.confirm", "alert.pin_mismatch", "pin.enter",
    "alert.pin_error", "alert.pin_attempts_warning", "alert.critical_wipe",
})


def commands(first_address: str) -> list[tuple[str, str]]:
    """The eighteen commands of the table of the spec, one request each."""
    table = [
        ("fingerprint", "fingerprint"),
        ("xpub", "xpub m/44h/1h/0h"),
        ("listwallets", "listwallets"),
        ("addwallet", f"addwallet Imported&{DESCRIPTOR}"),
        ("sign", SIGN),
        ("showaddr", "showaddr wpkh m/84h/1h/0h/0/0"),
        ("verify_address", f"bitcoin:{first_address}?index=0"),
        ("signmessage", "signmessage m/84h/1h/0h/0/0 ascii:hello from the host"),
        ("getrandom", "getrandom 8"),
        ("getlabel", "getlabel"),
        ("setlabel", "setlabel Foo"),
        ("slip77", "slip77"),
        ("backup", f"bip39: {WORDS}"),
        ("import_mnemonic", WORDS),
        ("set_mnemonic", f"set_mnemonic {WORDS}"),
        ("addasset", "addasset 00 Liquid"),
        ("dumpassets", "dumpassets"),
        ("coldcard / specter / bluewallet exports", '{"label": "Imported wallet", "descriptor": "%s"}' % DESCRIPTOR),
    ]
    known = set(load_spec()["commands"])
    missing = sorted(known - {cmd for cmd, _ in table} - {"coldcard / specter / bluewallet exports"})
    if missing:
        raise SystemExit(f"commands the spec has and this table does not: {missing}")
    return table


def go(cmd: str) -> str:
    return "Close" if cmd in ("showaddr", "verify_address") else "Confirm"


def leave(cmd: str) -> str:
    return "Close" if cmd in ("showaddr", "verify_address") else "Cancel"


def tap(model: SpecModel, label: str) -> None:
    try:
        model.act({"do": "click", "label": label})
    except SpecError as refused:
        raise SystemExit(f"{label} is refused on {model.state}: {refused}")


def pin(model: SpecModel, value: str) -> None:
    model.act_pin(value)


def booted(pin_set: bool) -> SpecModel:
    return SpecModel(
        load_spec(),
        start="boot",
        variables={"pin_set": pin_set, "pin": PIN, "network": "regtest", "first_boot": True},
    )


def at(place: int) -> SpecModel:
    """The device brought to a place by what the user taps."""
    # the PIN is set on the way where a key is loaded, so that the device has one to ask for
    model = booted(place in (1, 2))
    if place == 2:
        pin(model, PIN)
    if place >= 3:
        pin(model, PIN)
        pin(model, PIN)
        tap(model, "Enter recovery phrase")
        model.act({"do": "mnemonic", "value": WORDS})
        tap(model, "<DONE>")
    if place == 4:
        tap(model, "Lock device")
    if place == 5:
        tap(model, "Lock device")
        pin(model, PIN)
    if place == 6:
        tap(model, "Settings")
        tap(model, "Show recovery phrase")
        tap(model, "Confirm")
    if place == 7:
        tap(model, "Settings")
        tap(model, "Device settings")
        tap(model, "Wipe the device")
        tap(model, "Confirm")
    if model.state != PLACES[place][1]:
        raise SystemExit(f"the model is on {model.state}, not on {PLACES[place][1]}")
    return model


def kind(answer: str) -> str:
    """What an answer is: the same kinds as the test of the wallet says of the Rust model."""
    line = answer.split("\n")[0]
    text = answer.rstrip()
    base64 = bool(re.fullmatch(r"[A-Za-z0-9+/=\n]+", text))
    if answer.startswith("error:"):
        return line[:72]
    if answer.startswith("cHN"):
        return "a psbt (the recorded answer: a signature is not checked here)"
    if answer[:4] in ("tpub", "xpub", "upub", "vpub"):
        return f"xpub ({len(text)} chars)"
    if len(text) == 8 and all(c in "0123456789abcdef" for c in text):
        return f"the fingerprint {text}"
    if text.startswith(("bcrt1", "bc1", "tb1")):
        return f"the address {text}"
    if base64 and 84 <= len(text) <= 96:
        return f"a signature (base64, {len(text)} chars)"
    if len(text) == 52 and base64:
        return "a wif"
    if text and len(text) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in text):
        return f"{len(text)} hex chars"
    words = text.split()
    if 12 <= len(words) <= 24 and all(w.isalpha() and w.islower() for w in words):
        return "A MNEMONIC"
    return text[:72]


def asked(model: SpecModel, request: str, label: str) -> tuple[str | None, str]:
    """The first screen the request opened, if any, and the answer of the model."""
    was, screens = model.state, len(model.trace)
    try:
        model.act({"do": "host", "request": request, "confirm": label})
    except SpecError as refused:
        return None, f"`{label}` is refused: {refused}"
    screen = next((snap["state"] for snap in model.trace[screens:] if snap["state"] != was), None)
    answer = model.host_result if model.host_result is not None else f"(no answer: the model waits on {model.state})"
    return screen, str(answer)


def cell(place: int, request: str, label: str) -> tuple[str | None, str]:
    return asked(at(place), request, label)


def short(text: str) -> str:
    if text.startswith("sign cHN"):
        return "`sign cHNidP8B…` (the example of the table)"
    if len(text) > 64:
        return "`%s…`" % text[:40]
    return f"`{text}`"


def page() -> str:
    spec = load_spec()
    first_address = AN_ADDRESS
    out = [
        "# What the host gets in every place of a session: the Python spec model\n",
        "Generated by `.venv/bin/python tools/host_session_matrix.py --write` (compared by `--check`). "
        "Do not edit. The same places and the same requests as the table of the Rust model "
        "(`rust-model.md`, written by a test of the wallet); the legacy column, with file and line, "
        "and the differences are in `../2026-12-10-host-commands-by-session-state.md`.\n",
        "The Python spec model closes the device to its host in five of these eight places, on the "
        "rows that lock the device: `Lock device`, the way to the export of the key, the way to "
        "another smartcard, a wipe (`_gate` in `python/specter_harness/spec.py`, the rows of "
        "`wallet_before` in the Rust model). Every command answers `error: Device is locked` and no "
        "screen opens. The legacy has its hosts off in four of them (`Host.enabled`, "
        "src/hosts/core.py:44); in the fifth, the PIN prompt of the export, its hosts are on and "
        "its keystore is locked.\n",
        "| command | request | " + " | ".join(name for name, _ in PLACES) + " |",
        "|---|---|" + "---|" * len(PLACES),
    ]
    rows = []
    for cmd, request in commands(first_address):
        cells = []
        for place in range(len(PLACES)):
            screen, answer = cell(place, request, go(cmd))
            said = f"`{screen}`: {kind(answer)}" if screen else kind(answer)
            cells.append(said.replace("|", "\\|"))
        out.append(f"| {cmd} | {short(request)} | " + " | ".join(cells) + " |")
        rows.append((cmd, request))
    out.append("\n### The places where the legacy has its host on, in words\n")
    out.append("What the request gets when the user takes it on, and when they back out of it.\n")
    out.append("| command | request | " + " | ".join(PLACES[p][0] for p in OPEN) + " |")
    out.append("|---|---|" + "---|" * len(OPEN))
    for cmd, request in rows:
        cells = []
        for place in OPEN:
            said = f"`{go(cmd)}`: {kind(cell(place, request, go(cmd))[1]).replace('|', '\\|')}"
            if leave(cmd) != go(cmd):
                said += f"; `{leave(cmd)}`: {kind(cell(place, request, leave(cmd))[1]).replace('|', '\\|')}"
            cells.append(said)
        out.append(f"| {cmd} | {short(request)} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


REFUSAL = "error: Device is locked"
UNLOCKED = 3  # `at(3)`: unlocked, on the main menu, a key loaded


def card_switch(model: SpecModel) -> None:
    """The way to another smartcard: the device waits on the prompt of the switch."""
    model.vars["keystore.storage_button"] = "Smartcard storage"
    tap(model, "Settings")
    tap(model, "Smartcard storage")
    tap(model, "Use a different card")


def refused(model: SpecModel, where: str) -> None:
    """Every command gets the refusal from the device `model` is on, and nothing else."""
    for cmd, request in commands(AN_ADDRESS):
        screen, answer = asked(model, request, go(cmd))
        if screen is not None or answer != REFUSAL:
            raise SystemExit(f"{cmd} {where}: screen {screen!r}, answer {answer!r}")


def requirements() -> None:
    """What the model must answer, whoever writes the page: no signature, no xpub, no
    fingerprint, no descriptor and no mnemonic leaves a device that is not unlocked. `--check`
    fails on the first that does not hold, so a rule removed with its page written again does
    not pass."""
    for place in CLOSED:
        name = PLACES[place][0]
        model = at(place)
        refused(model, f"at {name}")
        if model.state != PLACES[place][1] or model.in_host_request:
            raise SystemExit(f"a request of the host moved the device at {name}")
    for place in OPEN:
        screen, answer = asked(at(place), "getlabel", "Confirm")
        if answer == REFUSAL or screen is not None:
            raise SystemExit(f"getlabel at {PLACES[place][0]}: the device is closed there")
    # the way to another smartcard locks the keystore before it asks for the PIN
    model = at(UNLOCKED)
    card_switch(model)
    tap(model, "Confirm")
    if model.state != "pin.enter":
        raise SystemExit(f"the card switch leads to {model.state}")
    refused(model, "on the PIN pad of a card switch")
    pin(model, PIN)
    if asked(model, "getlabel", "Confirm")[1] == REFUSAL:
        raise SystemExit("the device stays closed after the PIN of the card switch")
    # a wrong old PIN in a PIN change locks nothing, as in the legacy: the device stays open
    model = at(UNLOCKED)
    tap(model, "Settings")
    tap(model, "Device settings")
    tap(model, "Change PIN code")
    pin(model, "0000")
    for screen_name in ("alert.pin_error", "pin.enter"):
        if model.state != screen_name or asked(model, "fingerprint", "Confirm")[1] == REFUSAL:
            raise SystemExit(f"a wrong old PIN closed the device on {model.state}")
        if screen_name == "alert.pin_error":
            tap(model, "OK")
    # the start rule, screen by screen: closed where the device waits for its PIN or starts
    # over, open on every other screen, as the Rust model is (`waits_for_pin`). A place above
    # that is reached from `boot` cannot tell that another of the eight left the rule
    spec = load_spec()
    for state in sorted(spec["states"]):
        closed = asked(SpecModel(spec, start=state), "getlabel", "Confirm")[1] == REFUSAL
        if closed != (state in CLOSED_AT_START):
            raise SystemExit(f"a device started on {state} is {'closed' if closed else 'open'} to its host")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--write", action="store_true", help="write the page")
    parser.add_argument("--check", action="store_true", help="fail when the page is not what the model answers")
    args = parser.parse_args()
    if not args.write and not args.check:
        parser.error("--write or --check")
    requirements()
    text = page()
    if args.write:
        PAGE.parent.mkdir(parents=True, exist_ok=True)
        PAGE.write_text(text)
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    in_tree = PAGE.read_text() if PAGE.exists() else ""
    if in_tree != text:
        mine, theirs = text.split("\n"), in_tree.split("\n")
        at = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), min(len(mine), len(theirs)))
        print(f"{PAGE.relative_to(ROOT)} is stale: first difference at line {at + 1}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
