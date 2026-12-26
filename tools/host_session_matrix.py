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
answer whatever the page says. Among it, at `PIN entered, no key`, what the Rust model answers
there: the two columns must agree on every command that needs a key (`keyless`); a request
too short for what a screen would read of it is answered, never raised on (`too_short`), where
the device is unlocked to its host and, for the commands the Rust model reads before it asks for
the key, where it holds none; where the device is unlocked to its host, the screen a request
opens is the one the Rust model opens (`screens_opened`). A requirement reads the answer whole:
a cell of a page is cut at 72 characters (`kind`), and a line the page of the Rust model cuts is
held by the whole of it (`WHOLE_LINES`). A tap the model refuses is a fault of the model there
(`asked`, `strict`), where the page writes the refusal in words.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.spec import NO_KEY_REFUSED, SpecError, SpecModel, load_spec  # noqa: E402

PAGE = ROOT / "docs/research/experiments/2026-12-10-host-session-matrix/python-spec-model.md"
# the table of the Rust model, written by `cargo test -p specte-crypto --test session_authz`: the
# record of what the port answers, that the column here is held to where the two must agree
RUST_PAGE = ROOT / "docs/research/experiments/2026-12-10-host-session-matrix/rust-model.md"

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
    """What an answer is: the same kinds as the test of the wallet says of the Rust model. A line
    is cut at 72 characters, as a cell of a page is; a requirement holds an answer by the answer
    itself (`asked`), whole."""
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


def asked(model: SpecModel, request: str, label: str, strict: bool = False) -> tuple[str | None, str]:
    """The first screen the request opened, if any, and the answer of the model, whole. `strict`:
    a tap the model refuses is a fault of the model, said and fatal, where a requirement asks;
    the page writes the refusal in words."""
    was, screens = model.state, len(model.trace)
    try:
        model.act({"do": "host", "request": request, "confirm": label})
    except SpecError as refused:
        if strict:
            raise SystemExit(f"{request!r} on {model.state}: the model refuses `{label}`: {refused}")
        return None, f"`{label}` is refused: {refused}"
    screen = next((snap["state"] for snap in model.trace[screens:] if snap["state"] != was), None)
    answer = model.host_result if model.host_result is not None else f"(no answer: the model waits on {model.state})"
    return screen, str(answer)


def cell(place: int, request: str, label: str, strict: bool = False) -> tuple[str | None, str]:
    return asked(at(place), request, label, strict)


def short(text: str) -> str:
    if text.startswith("sign cHN"):
        return "`sign cHNidP8B…` (the example of the table)"
    if len(text) > 64:
        return "`%s…`" % text[:40]
    return f"`{text}`"


def said_at(place: int, cmd: str, request: str, strict: bool = False) -> str:
    """The cell of the table of every place: the screen the request opened, if any, and the answer."""
    screen, answer = cell(place, request, go(cmd), strict)
    said = f"`{screen}`: {kind(answer)}" if screen else kind(answer)
    return said.replace("|", "\\|")


def said_in_words(place: int, cmd: str, request: str, strict: bool = False) -> str:
    """The cell of the open places: what the request gets when the user takes it on, and when
    they back out of it."""
    said = f"`{go(cmd)}`: {kind(cell(place, request, go(cmd), strict)[1]).replace('|', '\\|')}"
    if leave(cmd) != go(cmd):
        said += f"; `{leave(cmd)}`: {kind(cell(place, request, leave(cmd), strict)[1]).replace('|', '\\|')}"
    return said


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
        cells = [said_at(place, cmd, request) for place in range(len(PLACES))]
        out.append(f"| {cmd} | {short(request)} | " + " | ".join(cells) + " |")
        rows.append((cmd, request))
    out.append("\n### The places where the legacy has its host on, in words\n")
    out.append("What the request gets when the user takes it on, and when they back out of it.\n")
    out.append("| command | request | " + " | ".join(PLACES[p][0] for p in OPEN) + " |")
    out.append("|---|---|" + "---|" * len(OPEN))
    for cmd, request in rows:
        cells = [said_in_words(place, cmd, request) for place in OPEN]
        out.append(f"| {cmd} | {short(request)} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


REFUSAL = "error: Device is locked"
UNLOCKED = 3  # `at(3)`: unlocked, on the main menu, a key loaded
NO_KEY = 2  # `at(2)`: the PIN entered, no key in RAM (the init menu)
UNLOCKED_AGAIN = 5  # `at(5)`: unlocked again after `Lock device`
# the lines the page of the Rust model cuts at 72 characters, whole as its code answers them: a
# requirement holds them by the whole of the answer, a cut cell saying nothing of its end
WHOLE_LINES = {
    # `verified_address`, rust/crypto/src/lib.rs:662-664, for the address of the request
    ("verify_address", NO_KEY): "error: Can't find wallet owning address " + AN_ADDRESS,
}


def cut(said: str) -> bool:
    """Whether a part of a cell of a page ends in a line cut at 72 characters (`kind`): the cell
    of the table of every place, or each of the taps of a cell of the open places."""
    parts = said.split("; ") if said.startswith("`") else [said]
    return any(len(part.split(": ", 1)[-1] if part.startswith("`") else part) >= 72 for part in parts)


def held_whole(cmd: str, place: int, request: str, there: tuple[str, ...]) -> None:
    """Where a cell of the Rust model is cut, the answer of this model is held to the whole of
    the line, from `WHOLE_LINES`; a cut cell without a whole line is not compared at all."""
    for said in there:
        if not cut(said):
            continue
        if (cmd, place) not in WHOLE_LINES:
            raise SystemExit(f"{cmd} at {PLACES[place][0]}: the page of the Rust model cuts {said!r}, "
                             "and no whole line is held")
        screen, answer = asked(at(place), request, go(cmd), True)
        if screen is not None or answer != WHOLE_LINES[cmd, place]:
            raise SystemExit(f"{cmd} at {PLACES[place][0]}: the Python spec model answers {answer!r}, whole; "
                             f"the Rust model answers {WHOLE_LINES[cmd, place]!r}")


def card_switch(model: SpecModel) -> None:
    """The way to another smartcard: the device waits on the prompt of the switch."""
    model.vars["keystore.storage_button"] = "Smartcard storage"
    tap(model, "Settings")
    tap(model, "Smartcard storage")
    tap(model, "Use a different card")


def refused(model: SpecModel, where: str) -> None:
    """Every command gets the refusal from the device `model` is on, and nothing else."""
    for cmd, request in commands(AN_ADDRESS):
        screen, answer = asked(model, request, go(cmd), True)
        if screen is not None or answer != REFUSAL:
            raise SystemExit(f"{cmd} {where}: screen {screen!r}, answer {answer!r}")


def column(text: str, place: int) -> dict[str, tuple[str, ...]]:
    """`{command: the cells it has at a place}` as a page of the matrix writes them, in the order
    of its tables: one in the table of every place, one in the open places, in words. The page of
    the Rust model has its tables twice, once for each of two wallets: the first, the real wallet,
    is the one read."""
    out: dict[str, list[str]] = {}
    table: list[list[str]] = []

    def take(rows: list[list[str]]) -> None:
        if len(rows) > 2 and PLACES[place][0] in rows[0]:
            at = rows[0].index(PLACES[place][0])
            for row in rows[2:]:
                out.setdefault(row[0], []).append(row[at])

    sections = text.split("\n## ")
    for line in (sections[1] if len(sections) > 1 else text).splitlines():
        if line.startswith("|"):
            table.append([c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]])
            continue
        take(table)
        table = []
    take(table)
    return {cmd: tuple(cells) for cmd, cells in out.items()}


def keyless() -> None:
    """At `PIN entered, no key` a device that holds no key gives nothing that needs one: every
    command the Rust model answers `error: Device is locked` there is one `NO_KEY_REFUSED` names,
    the row of the command table states the line (`errors`, `no key`), and this model answers as
    the Rust model does, the screen included: none, or the prompt of `signmessage` for a path that
    begins with `m`, which the refusal answers on Confirm; a path behind a fingerprint gets no
    prompt (#507, #553)."""
    where = PLACES[NO_KEY][0]
    rust = column(RUST_PAGE.read_text(), NO_KEY)
    spec = load_spec()
    requests = dict(commands(AN_ADDRESS))
    for cmd in sorted(set(NO_KEY_REFUSED) | set(rust)):
        there = REFUSAL in rust.get(cmd, ("",))[0]
        named = cmd in NO_KEY_REFUSED
        if not there and not named:
            continue
        if cmd not in requests:
            raise SystemExit(f"{cmd} is in the page of the Rust model and not in the table of commands here")
        stated = spec["commands"][cmd].get("errors", {}).get("no key")
        if named and stated != REFUSAL:
            raise SystemExit(
                f"{cmd} at {where}: NO_KEY_REFUSED names it, and its row of the command table states "
                f"{stated!r}, not {REFUSAL}")
        mine = (said_at(NO_KEY, cmd, requests[cmd], True), said_in_words(NO_KEY, cmd, requests[cmd], True))
        if named != there or mine != rust.get(cmd):
            raise SystemExit(
                f"{cmd} at {where}: NO_KEY_REFUSED names it: {named}; the Python spec model answers "
                f"{mine}; the Rust model answers {rust.get(cmd)}")
        held_whole(cmd, NO_KEY, requests[cmd], rust[cmd])
    # what the table does not carry: `signmessage` for a path behind a fingerprint is known by
    # the fingerprint of the device, and refused before any screen where it holds no key
    # (`message::read`, rust/crypto); the prompt is for a path that begins with `m`
    screen, answer = asked(at(NO_KEY), f"signmessage {FINGERPRINT}/0/1 ascii:x", "Confirm", True)
    if screen is not None or answer != REFUSAL:
        raise SystemExit(f"signmessage for a path behind a fingerprint at {where}: screen {screen!r}, answer {answer!r}")


def too_short() -> None:
    """A request too short for what a screen would read of it is answered, never raised on
    (#559): every command of the table by its word alone, on the unlocked device, and the forms
    the Rust model answers with a line of its own answered with that line, read from its code,
    which each line names; at `PIN entered, no key` the same for the commands the Rust model
    reads before it asks for the key, which answer that line there as well. `verify_address` by
    its word alone is not among the lines: the legacy has no app of that name
    (`door-routing-by-word`, #506), and the two models differ there already; `getrandom` alone
    is answered `success` where the Rust model answers entropy. A refusal of the model is a
    fault, not an answer (`asked`, `strict`)."""
    spec = load_spec()
    words = sorted(cid for cid, c in spec["commands"].items()
                   if c.get("prefix") and not str(c["prefix"]).startswith("(")
                   and "cross-app only" not in str(c.get("app", "")))
    if len(words) < 12:
        raise SystemExit(f"the table gives a prefix to {len(words)} commands only")
    lines = {
        "signmessage": "error: Invalid data encoding",  # `message::read`, rust/crypto/src/message.rs:123
        "xpub": 'error: Invalid path: ""',  # `xpub`, rust/crypto/src/lib.rs:506
        "addwallet": "error: Can't parse descriptor",  # `checked`, rust/crypto/src/lib.rs:713
        "showaddr": "error: Too many arguments",  # `derived_address`, rust/crypto/src/lib.rs:600
        "sign": "error: Invalid PSBT magic!",  # `psbt_bytes`, rust/crypto/src/sign.rs:153
    }
    # at `PIN entered, no key` too, for the commands the Rust model reads before it asks for the
    # key: `check_wallet` parses the descriptor before `owns` asks for it
    # (rust/crypto/src/seam.rs:75-79), `derived_address` counts the parts before :624 asks for it
    # (rust/crypto/src/lib.rs:596-601), and `message::read` reads before the fingerprint. `xpub`
    # and `sign` answer `Device is locked` there, the key being asked for first (`keyless`)
    reads_first = [word for word in lines if word not in ("sign", "xpub")]
    for place, asked_words in ((UNLOCKED, words), (NO_KEY, reads_first)):
        where = PLACES[place][0]
        for word in asked_words:
            try:
                screen, answer = asked(at(place), word, "Confirm", True)
            except Exception as exc:  # a request of a host is answered, whatever its length
                raise SystemExit(f"{word}, its word alone, at {where}: {type(exc).__name__}: {exc}")
            if screen is None and not answer or answer.startswith("(no answer"):
                raise SystemExit(f"{word}, its word alone, at {where}: no screen, no answer")
            if word in lines and (screen is not None or answer != lines[word]):
                raise SystemExit(f"{word}, its word alone, at {where}: screen {screen!r}, answer {answer!r}, "
                                 f"where the Rust model answers {lines[word]!r} without a screen")
    # a token that is neither a path from `m` nor eight hex digits: an exception the device does
    # not know, before a key is asked for and before the fingerprint is compared (`message::read`,
    # rust/crypto/src/message.rs:334), on a device that holds a key and on one that holds none
    for place in (NO_KEY, UNLOCKED):
        for token in ("zzz/84h/1h/0h/0/0", "73c5da0/84h/1h/0h/0/0", "M/84h/1h/0h/0/0"):
            screen, answer = asked(at(place), f"signmessage {token} ascii:x", "Confirm", True)
            if screen is not None or answer != "error: Unknown error":
                raise SystemExit(f"signmessage {token} ascii:x at {PLACES[place][0]}: screen {screen!r}, answer {answer!r}")


def screens_opened() -> None:
    """Where the device is unlocked to its host, a request that shows a screen shows the screen
    the Rust model shows (#559): the address of a wallet for `showaddr` and `verify_address`,
    the prompt of the blinding key for `slip77`. The cells of the page of the Rust model are
    held whole where this model answers what it answers (`verify_address`, `slip77`), and by the
    screen they name for `showaddr`, whose address this model does not hold. At `PIN entered,
    no key`, `verify_address` is held to the page whole as well: no wallet there, no screen. A
    line the page of the Rust model cuts is held whole by its own (`held_whole`)."""
    requests = dict(commands(AN_ADDRESS))
    rust = column(RUST_PAGE.read_text(), NO_KEY)
    mine = said_at(NO_KEY, "verify_address", requests["verify_address"], True)
    there = rust.get("verify_address", ("",))[0]
    if mine != there or "`" in mine:
        raise SystemExit(f"verify_address at {PLACES[NO_KEY][0]}: the Python spec model answers {mine!r}; "
                         f"the Rust model answers {there!r}")
    held_whole("verify_address", NO_KEY, requests["verify_address"], (there,))
    for place in (UNLOCKED, UNLOCKED_AGAIN):
        rust = column(RUST_PAGE.read_text(), place)
        for cmd in ("showaddr", "verify_address", "slip77"):
            mine = (said_at(place, cmd, requests[cmd], True), said_in_words(place, cmd, requests[cmd], True))
            there = rust.get(cmd)
            if not there or len(there) != 2:
                raise SystemExit(f"{cmd} at {PLACES[place][0]}: the page of the Rust model has {there!r}")
            held_whole(cmd, place, requests[cmd], there)
            if cmd == "showaddr":
                mine = tuple(cell.split(":", 1)[0] for cell in mine)
                there = tuple(cell.split(":", 1)[0] for cell in there)
            if mine != there:
                raise SystemExit(f"{cmd} at {PLACES[place][0]}: the Python spec model answers {mine}; "
                                 f"the Rust model answers {there}")


def requirements() -> None:
    """What the model must answer, whoever writes the page: no signature, no xpub, no
    fingerprint, no descriptor and no mnemonic leaves a device that is not unlocked, and nothing
    that needs a key is answered by a device that holds none. `--check` fails on the first that
    does not hold, so a rule removed with its page written again does not pass."""
    for place in CLOSED:
        name = PLACES[place][0]
        model = at(place)
        refused(model, f"at {name}")
        if model.state != PLACES[place][1] or model.in_host_request:
            raise SystemExit(f"a request of the host moved the device at {name}")
    for place in OPEN:
        screen, answer = asked(at(place), "getlabel", "Confirm", True)
        if answer == REFUSAL or screen is not None:
            raise SystemExit(f"getlabel at {PLACES[place][0]}: the device is closed there")
    # the PIN entered and no key in RAM: what the Rust model answers there, nothing that needs a key
    keyless()
    # a request too short to be read faults nobody, and a screen a request opens is the one the
    # Rust model opens (#559)
    too_short()
    screens_opened()
    # the way to another smartcard locks the keystore before it asks for the PIN
    model = at(UNLOCKED)
    card_switch(model)
    tap(model, "Confirm")
    if model.state != "pin.enter":
        raise SystemExit(f"the card switch leads to {model.state}")
    refused(model, "on the PIN pad of a card switch")
    pin(model, PIN)
    if asked(model, "getlabel", "Confirm", True)[1] == REFUSAL:
        raise SystemExit("the device stays closed after the PIN of the card switch")
    # a wrong old PIN in a PIN change locks nothing, as in the legacy: the device stays open
    model = at(UNLOCKED)
    tap(model, "Settings")
    tap(model, "Device settings")
    tap(model, "Change PIN code")
    pin(model, "0000")
    for screen_name in ("alert.pin_error", "pin.enter"):
        if model.state != screen_name or asked(model, "fingerprint", "Confirm", True)[1] == REFUSAL:
            raise SystemExit(f"a wrong old PIN closed the device on {model.state}")
        if screen_name == "alert.pin_error":
            tap(model, "OK")
    # the start rule, screen by screen: closed where the device waits for its PIN or starts
    # over, open on every other screen, as the Rust model is (`waits_for_pin`). A place above
    # that is reached from `boot` cannot tell that another of the eight left the rule
    spec = load_spec()
    for state in sorted(spec["states"]):
        closed = asked(SpecModel(spec, start=state), "getlabel", "Confirm", True)[1] == REFUSAL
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
