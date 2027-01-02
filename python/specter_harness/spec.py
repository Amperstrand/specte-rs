"""Spec loader and model interpreter for the specter-diy user experience.

The spec (spec/*.json) is the source of truth for the Rust rewrite. This module
turns it into something executable:

  - `load_spec()` merges screens, menus, flows and stories.
  - `SpecModel` is a pure-Python interpreter of the flow state machine: feed it
    the same user actions as a real device (click, pin, text, host request) and
    it yields screen snapshots in the wire format of
    tools/legacy_sim/trace_sim.py. That lets the Robot suites run against the
    spec itself (target=spec) before any implementation exists, and against the
    legacy simulator or the Rust build afterwards with no change.

Nothing here knows LVGL or the legacy code, beyond what a label looks like on the
screen: a glyph of the private-use area is a symbol, and a `#` with six hex digits behind
it recolours what follows (`plain`), as the Rust model has it. The rest is the JSON.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

SPEC_ROOT = Path(__file__).resolve().parents[2] / "spec"

_BIP39 = None


def _legacy_bip39():
    """The bip39 of the legacy's tree: embit, whose form in the firmware is its user module
    uebmit. Reached as keywords.py reaches embit for the signatures of a PSBT."""
    global _BIP39
    if _BIP39 is None:
        import os
        import sys

        root = Path(os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/specter-diy"))
        src = root / "f469-disco" / "libs" / "common" / "embit" / "src"
        if not src.is_dir():
            raise RuntimeError(f"the legacy's tree is not at {root}: its bip39 judges a request no app knows")
        sys.path.append(str(src))
        from embit import bip39  # type: ignore

        _BIP39 = bip39
    return _BIP39


def host_request_is_mnemonic(request: str) -> bool:
    """Whether a request no app takes is a mnemonic, as `maybe_import_mnemonic` of the legacy
    (src/specter.py) judges its text form: the first line of the request must be a mnemonic
    the firmware's bip39 accepts. The digital and binary forms of that function are not read."""
    first = request.split("\r")[0].split("\n")[0]
    return bool(_legacy_bip39().mnemonic_is_valid(first))

TEMPLATE_TO_LEGACY_CLASS = {
    "menu": "Menu", "alert": "Alert", "prompt": "Prompt", "qr_alert": "QRAlert",
    "progress": "Progress", "host_settings": "HostSettings", "input": "InputScreen",
    "pin": "PinScreen", "derivation_input": "DerivationScreen", "numeric_input": "NumericScreen",
    "mnemonic": "MnemonicScreen", "mnemonic_new": "NewMnemonicScreen",
    "mnemonic_recover": "RecoverMnemonicScreen", "mnemonic_export": "ExportMnemonicScreen",
    "mnemonic_prompt": "MnemonicPrompt", "transaction": "TransactionScreen",
    "wallet_address": "WalletScreen", "xpub": "XPubScreen", "wallet_confirm": "ConfirmWalletScreen",
    "wallet_info": "WalletInfoScreen", "bip85_mnemonic": "Bip85MnemonicScreen",
    "qr_with_sd": "QRWithSD", "exit_dialog": "mbox",
}
LEGACY_CLASS_TO_TEMPLATE = {v: k for k, v in TEMPLATE_TO_LEGACY_CLASS.items()}

SYMBOL_ALIASES = {
    "<BACK>": "\uf053 Back", "<DONE>": "\uf00c Done", "<CANCEL>": "\uf053 Cancel",
    "<NEXT>": "Next \uf054", "<SETTINGS>": "\uf013 Settings", "<SAVE>": "\uf0c7 Save to SD",
    "<PLUS>": "\uf067 Create wallet", "<EDIT>": "\uf040 Change the name",
    "<TRASH>": "\uf014 Delete wallet", "<LEFT>": "\uf053", "<RIGHT>": "\uf054",
    "<OK>": "\uf00c",
}

# The screens where a model that starts there is closed to its host: the device waits for its
# PIN, or starts over. The hosts of the legacy are off there: nothing is enabled before the PIN
# is set or entered (`Host.enabled`, src/hosts/core.py:44; the menus enable the hosts after
# `unlock`, src/specter.py:243-247, :334-338), and `lock` disables every host
# (src/specter.py:629-635) until the PIN comes again. From there on the gate follows the rows
# that lock and unlock the device (`_gate`), as the Rust model does (`wallet_before` and the
# transition to `boot`, rust/model/src/lib.rs): a device that comes to `alert.pin_error` or to
# `pin.enter` from a PIN change is unlocked and stays open, the legacy locking nothing for one
# (src/keystore/ram.py:351-365).
HOST_CLOSED_STATES = frozenset({
    "boot", "pin.setup.choose", "pin.setup.confirm", "alert.pin_mismatch", "pin.enter",
    "alert.pin_error", "alert.pin_attempts_warning", "alert.critical_wipe",
})

DEFAULT_VARS = {
    "pin_set": False, "first_boot": True, "attempts_left": 10, "attempts_max": 10,
    "pin": None, "pin_tmp": None, "pin_flow": "setup",
    "network": "main", "account": 0, "account_input": "", "wallets": [], "wallet.name": "",
    "mnemonic_loaded": False, "key_saved": False, "has_lock": True, "has_show_mnemonic": True,
    "has_storage_button": True, "sd_present": False, "index": 0, "branch": "Receiving",
    "host.usb.enabled": False, "host.qr.enabled": True, "host.sd.enabled": True,
    "usb_changed": False, "usb_pre_enabled": False, "recover_text": "", "recover_valid": False,
    "rename_text": "", "label": "Specter-DIY", "passphrase": "",
    "keystore.name": "internal storage", "keystore.color": "FF9A00",
    "keystore.storage_button": "Flash & SD card storage", "keystore.load_button": "Load key",
    "firmware_note": "Firmware version 1.10.5", "card_inserted": False, "card_data": False,
    "words": 12, "bip85.item": None, "n": 12, "bytes": 32, "file": "", "new_wallet_name": "", "about_depth": 1,
    "first word": "abandon", "label": "Specter-DIY",
}

WALLET_VARS = ("wallet.name", "index", "branch", "address", "policy")
# requests the Rust model answers with what the wallet signed or computed (`answer_signed`,
# rust/model/src/host.rs:338-343, rust/model/src/lib.rs:2717), which this model does not hold
SIGNED_ANSWERS = ("sign", "showaddr", "verify_address")
# requests a device that holds no key refuses, each with the line its row of the command table
# states (`errors`, `no key`), the PIN entered and no key in RAM (`mnemonic_loaded` false): the
# wallet of the Rust model is asked for the key first, and answers `Device is locked`
# (`RealCrypto::active_fingerprint`, `RealCrypto::review`, `RealCrypto::derived_address`,
# `RealCrypto::slip77`, rust/crypto; #507, #553). All before any screen but `signmessage`, whose
# prompt opens for a path that begins with `m` and answers the refusal on Confirm (`_host`)
NO_KEY_REFUSED = (
    "fingerprint", "xpub", "addwallet", "sign", "showaddr", "signmessage", "slip77",
)
# of those, the ones the Rust model reads before it asks for the key, so that a request it
# cannot read is refused with its line on a device that holds no key as well: `message::read`
# (rust/crypto/src/message.rs:118-151), `check_wallet`, which parses the descriptor before
# `owns` asks for the key (rust/crypto/src/seam.rs:75-79), and `derived_address`, which counts
# the parts and reads the path before :624 asks for it (rust/crypto/src/lib.rs:595-624)
READ_BEFORE_KEY = ("signmessage", "addwallet", "showaddr")
CARD_EXTENSIONS = (".psbt", ".txt", ".json")
CARD_MOUNT = "/sd"
CARD_HAS_FILE = "the SD card has a file with an allowed extension"
CARD_SAVE_ALERTS = frozenset({
    "alert.wallet_exported",
    "alert.xpub_saved",
    "alert.xpub_saved_single",
    "alert.xpubs_saved_all",
    "alert.xpubs_saved_all_cc",
    "alert.bip85_saved",
    "alert.mnemonic_saved",
})
CARD_SAVE_LIMIT = 1024
_ABSENT = object()

NETWORK_SHORT_NAMES = {  # embit NETWORKS[net]["name"]: the "Switch network (...)" label
    "main": "Mainnet", "test": "Testnet", "signet": "Signet", "regtest": "Regtest",
    "liquidv1": "Liquid", "liquidtestnet": "Liquid Testnet", "elementsregtest": "Liquid Regtest",
}
NETWORK_NAMES = {
    "main": "Bitcoin Mainnet", "test": "Testnet", "regtest": "Regtest", "signet": "Signet",
    "liquidv1": "Liquid Mainnet", "liquidtestnet": "Liquid Testnet", "elementsregtest": "Liquid Regtest",
}
BIP32_COIN = {"main": "0", "test": "1", "regtest": "1", "signet": "1", "liquidv1": "0",
              "liquidtestnet": "1", "elementsregtest": "1"}


def _load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def load_spec(root: Path | str = SPEC_ROOT) -> dict:
    """Merge every spec file into one dict (screens, menus, flows, theme, stories, host)."""
    root = Path(root)
    spec = {
        "theme": _load(root / "theme.json"),
        "screens": _load(root / "screens.json"),
        "menus": _load(root / "menus.json"),
    }
    states: dict[str, dict] = {}
    transitions: list[dict] = []
    pipelines: dict[str, dict] = {}
    for f in sorted((root / "flows").glob("*.json")):
        part = _load(f)
        for sid, st in part.get("states", {}).items():
            if sid in states:
                raise ValueError(f"duplicate state {sid!r} in {f.name}")
            st = dict(st)
            st["file"] = f.name
            states[sid] = st
        for tr in part.get("transitions", []):
            tr = dict(tr)
            tr.setdefault("file", f.name)
            transitions.append(tr)
        pipelines.update(part.get("pipeline", {}))
    spec["states"] = states
    spec["transitions"] = transitions
    spec["pipelines"] = pipelines
    spec["commands"] = {}
    for f in sorted((root / "flows").glob("*.json")):
        for cmd in _load(f).get("commands", []):
            spec["commands"][cmd["id"]] = cmd
    stories: list[dict] = []
    meta: dict[str, Any] = {}
    for f in sorted((root / "stories").glob("*.json")):
        part = _load(f)
        for k, v in part.items():
            if k != "stories":
                meta[k] = v
        for s in part.get("stories", []):
            s = dict(s)
            s["file"] = f.name
            stories.append(s)
    spec["stories"] = stories
    spec["story_meta"] = meta
    return spec


class SpecError(Exception):
    pass


# --------------------------------------------------------------------- helpers
def alias(label: str) -> str:
    return SYMBOL_ALIASES.get(label, label)


# A run of whitespace as the Rust model counts it (`char::is_whitespace`): the whitespace of
# Unicode, without the four separators U+001C to U+001F, which Python counts as whitespace.
_WS_RUN = r"(?:(?![\x1c-\x1f])\s)+"


def normalize_label(label: str | None) -> str:
    """Comparable form of a button label: LVGL symbols and whitespace removed.

    Two labels that differ in whitespace alone are the same label, as in the Rust model
    (`normalize_label`, rust/model/src/lib.rs). A label that consists only of symbols (the
    bare arrow buttons of the address browser) is kept verbatim so left and right stay
    distinguishable."""
    if label is None:
        return ""
    stripped = re.sub(r"[\uf000-\uf0ff]+|" + _WS_RUN, "", label)
    return stripped if stripped else label


def is_symbol(ch: str) -> bool:
    """An LVGL symbol (one character): a private-use glyph that has no font outside LVGL."""
    return len(ch) == 1 and "\uf000" <= ch <= "\uf0ff"


def plain(text: str) -> str:
    """Display text, as the Rust model has it (`plain` in rust/model/src/lib.rs): the LVGL
    symbols have no font outside LVGL, and a recolour mark ("#708092 " before a label, a
    closing "#") is a directive to the theme, not text. Every `#` goes, with the six
    characters behind it when they are hex digits. The whitespace is collapsed."""
    stripped = "".join(ch for ch in text if not is_symbol(ch))
    return " ".join(part for part in re.split(_WS_RUN, re.sub(r"#[0-9a-fA-F]{6}|#", "", stripped)) if part)


def template(text: Any, variables: dict) -> Any:
    """Fill {{name}} placeholders; unresolved placeholders stay visible."""
    if not isinstance(text, str):
        return text

    def sub(m):
        key = m.group(1).strip()
        if key == "network_name":
            return NETWORK_NAMES.get(variables.get("network", "main"), str(variables.get("network")))
        if key == "network_short":
            return NETWORK_SHORT_NAMES.get(variables.get("network", "main"), str(variables.get("network")))
        if key == "coin":
            return BIP32_COIN.get(variables.get("network", "main"), "0")
        if key in variables and not isinstance(variables[key], (list, dict)) and variables[key] is not None:
            return str(variables[key])
        return m.group(0)

    return re.sub(r"\{\{\s*([^}]+?)\s*\}\}", sub, text)


def recommended_type(derivation: Any) -> str | None:
    """The wallet type the legacy application recommends for a derivation (create_wallet of
    src/apps/xpubs/xpubs.py): Nested Segwit (ypub) for a path that starts with 49h, Native Segwit
    (zpub) for one that starts with 84h (what bip32.detect_version tells from its first element),
    else Taproot when the path holds /86h/, Legacy when it holds /44h/; None for any other path
    (multisig), for which the application lists no recommended type."""
    path = str(derivation or "").rstrip("/")
    elements = path.split("/")[1:] if path.startswith("m/") else path.split("/")
    first = elements[0] if elements else ""
    purpose = first[:-1] if first[-1:] in ("h", "H", "'") else ""
    if purpose == "49":
        return "ypub"
    if purpose == "84":
        return "zpub"
    if "/86h/" in path:
        return "taproot"
    if "/44h/" in path:
        return "legacy"
    return None


def typed_path(keys: Any) -> str:
    """The derivation the custom derivation screen of the legacy application builds from the keys
    typed on its keyboard (DerivationScreen.cb): a key is added, except that "h" after a digit
    adds "h/", and "/" is added only after a digit or an "h". The path starts with "m/"."""
    text = ""
    for c in str(keys or ""):
        last = text[-1] if text else "/"
        if c == "h":
            if last.isdigit():
                text += "h/"
        elif c == "/":
            if last.isdigit() or last == "h":
                text += "/"
        else:
            text += c
    return "m/" + text


def wallet_name_of(payload: str) -> str:
    """The name of the wallet a host adds with `addwallet`: everything before the last `&` of
    the payload, `Untitled` without one, as `Wallet.parse` of the device gives it
    (src/apps/wallets/wallet.py:298-306). The port trims the name and gives `Untitled` to an
    empty one, where the device keeps both: two documented divergences (#470, #489), and the
    model follows the port."""
    name = payload.rsplit("&", 1)[0].strip() if "&" in payload else "Untitled"
    return name or "Untitled"


# the blanks a request is stripped of before the device reads it: those of ASCII alone, a
# vertical tab and a form feed included (`stripped`, rust/crypto/src/lib.rs:74-79)
ASCII_BLANKS = " \t\n\r\x0b\x0c"


def read_derivation(text: str) -> list[int]:
    """The steps of a derivation path as the Rust wallet reads it for the lines of the legacy
    (`path::parse`, rust/wallet/src/path.rs:51-77; `parse_path` of its embit): `m`, `m/84h/0'/1`,
    `84H/0`, a trailing `/` ignored; a step is read in decimal, with a sign, and a hardened one
    ends in `h`, `H` or `'`. Raises ValueError for a step that is empty or no number, and
    OverflowError for one beyond the range of an index, a negative one too. The legacy reads
    such a step and fails later, where the key is derived, as the device does not know the
    exception (`xpub m/4294967296`, measured on the oracle, fa39eb7, 2026-12-26: `error: Unknown
    error`; `xpub m/-1`: a key, by the ledger of the port): a divergence that ledger accepts
    (entry 14, rust/wallet/README.md; D16, docs/playbook/reasoning.md). The Rust model refuses
    both with the line of the command, and so does this model (`_host`)."""
    steps = text.rstrip("/").split("/")
    out = []
    for step in steps[1:] if steps[0] == "m" else steps:
        hardened = step[-1:] in ("h", "H", "'")
        body = (step[:-1] if hardened else step).strip(ASCII_BLANKS)
        digits = body[1:] if body[:1] in ("+", "-") else body
        if not (digits.isascii() and digits.isdigit()):
            raise ValueError(step)
        value = int(digits) * (-1 if body[:1] == "-" else 1) + (0x80000000 if hardened else 0)
        if not 0 <= value < 1 << 32:
            raise OverflowError(step)
        out.append(value)
    return out


def python_int(text: str) -> int:
    """`int()` of MicroPython as the Rust model reads it (`python_int`,
    rust/model/src/crypto.rs:233-255): the blanks of ASCII, a sign, digits, the blanks again;
    no underscores and no prefix of a base. Raises ValueError where the device answers a line
    for an exception it does not know."""
    body = text.lstrip(ASCII_BLANKS)
    digits = (body[1:] if body[:1] in ("+", "-") else body).rstrip(ASCII_BLANKS)
    if not digits or not (digits.isascii() and digits.isdigit()):
        raise ValueError(text)
    return int(digits) * (-1 if body[:1] == "-" else 1)


def read_verify_address(request: str) -> tuple[str, int | None]:
    """The address and the index a request to verify an address carries, as the Rust model reads
    them before a wallet is looked for (`read_verify_address`, rust/model/src/crypto.rs:156-180;
    the legacy: src/apps/wallets/manager.py:259-271): the scheme stepped over, then every
    `bitcoin:` dropped; no `index=` or no `?` names no index. Raises LookupError where the
    device answers that it cannot verify an address of an unknown index, and ValueError where
    the query does not split in two or the index is no number."""
    data = request[8:] if request[:8] in ("bitcoin:", "BITCOIN:") else request
    data = data.replace("bitcoin:", "")
    if "index=" not in data or "?" not in data:
        raise LookupError("no index")
    parts = data.split("?")
    if len(parts) != 2:
        raise ValueError(data)
    for arg in parts[1].split("&"):
        if arg.startswith("index="):
            return parts[0], python_int(arg[6:])
    return parts[0], None


def _truncate_card_name(name: str) -> str:
    if len(name) <= 33:
        return name
    return name[:18] + "..." + name[-12:]


def _card_files(variables: dict) -> list[str]:
    saved = variables.get("card files")
    if not isinstance(saved, list):
        return []
    return sorted(
        name for name in saved
        if isinstance(name, str) and name.lower().endswith(CARD_EXTENSIONS)
    )


def menu_items(menu: dict, variables: dict) -> list[dict]:
    """Expand a menu definition into the ordered list of visible entries."""
    items: list[dict] = []
    src = list(menu.get("items", [])) + list(menu.get("then", []))
    for it in src:
        # a repeated entry is shown where its `when` says, as any other entry
        if it.get("when") and not eval_expr(it["when"], variables, {}):
            continue
        if "repeat" in it:
            if it["repeat"].startswith("saved key files"):
                # the files the keystore saved on the flash, as load_files of the legacy lists them:
                # by name, in the order of its sort, or a line that says there is none
                # (src/keystore/flash.py:277-292)
                saved = variables.get("key files")
                files = sorted(saved) if isinstance(saved, list) else []
                items.extend({"label": name, "value": "file:reckless." + name} for name in files)
                if not files:
                    items.append({"section": it["empty_section"]})
                continue
            if it["repeat"] == "files on the card":
                # the files of the card of one kind, under the section of the entry: the legacy
                # shows the title where the kind has a file, and the line of the entry alone
                # where it has none (select_file, src/hosts/sd.py:88-95)
                section = it.get("section") or ""
                ext = section[:-6] if section.endswith(" files") else ""
                files = [name for name in _card_files(variables) if ext and name.lower().endswith(ext)]
                if files:
                    items.append({"section": section})
                    items.extend({"label": _truncate_card_name(name), "value": f"{CARD_MOUNT}/{name}"} for name in files)
                else:
                    items.append({"section": it.get("empty_section") or f"{section} - No files"})
                continue
            if it["repeat"].startswith("specterdiy"):
                # the keys the keystore of the SD card keeps: the model keeps no list of them, so
                # only the line of an empty section is shown (select_file, src/keystore/sdcard.py:131-141)
                if it.get("empty_section"):
                    items.append({"section": it["empty_section"]})
                continue
            if it["repeat"].startswith("wallets where watchonly"):
                for w in variables.get("wallets", []):
                    if isinstance(w, dict) and w.get("watchonly"):
                        items.append({"label": w["name"], "value": "wallet:" + w["name"]})
            else:
                for w in variables.get("wallets", []):
                    name = w["name"] if isinstance(w, dict) else w
                    items.append({"label": name, "value": "wallet:" + name})
            continue
        items.append(it)
    return items


def menu_buttons(menu: dict, variables: dict) -> list[dict]:
    out = []
    for it in menu_items(menu, variables):
        if "section" in it:
            continue
        enabled = True
        if it.get("enabled_when"):
            enabled = bool(eval_expr(it["enabled_when"], variables, {}))
        out.append({"text": template(it["label"], variables), "value": it.get("value"),
                    "has_value": True, "enabled": enabled})
    back = menu.get("back")
    if back is not None:
        out.append({"text": "\uf053 Back" if back.get("label") in (None, "Back") else back["label"],
                    "value": back.get("value"), "has_value": True, "enabled": True})
    return out


_TOKEN = re.compile(r"\s*(>=|<=|==|!=|>|<|\(|\)|!|and\b|or\b|not\b|\"[^\"]*\"|'[^']*'|[A-Za-z_][\w.]*|-?\d+)")


def eval_expr(expr: str | None, variables: dict, flags: dict) -> bool:
    """Tiny boolean evaluator over the model variables and action flags.

    Supports comparisons, and/or/not, parentheses, dotted variable names,
    string/number literals. Prose guards ("payload is a signing request") are
    looked up in `flags`; unknown prose is False so unmodelled paths never fire.
    """
    if not expr:
        return True
    # a guard made of plain words ("host request", "payload is addwallet") names an action flag
    if not re.search(r">=|<=|==|!=|>|<|\(|\)|\band\b|\bor\b|\bnot\b|!", expr) and " " in expr.strip():
        return bool(flags.get(expr.strip(), False))
    text = expr
    tokens = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            # prose: the rest of the expression is a flag name
            rest = text[pos:].strip()
            if rest.endswith(")"):
                rest = rest[:-1]
            tokens.append(("prose", rest))
            break
        tokens.append(("tok", m.group(1)))
        pos = m.end()

    def value(tok):
        kind, t = tok
        if kind == "prose":
            return bool(flags.get(t, False))
        if t[0] in "\"'":
            return t[1:-1]
        if re.fullmatch(r"-?\d+", t):
            return int(t)
        if t in variables:
            return variables[t]
        if flags.get(t):
            return True
        return flags.get(t, None)

    # shunting-yard to respect parentheses / precedence: not > comparison > and > or
    def parse_or(i):
        v, i = parse_and(i)
        while i < len(tokens) and tokens[i] == ("tok", "or"):
            r, i = parse_and(i + 1)
            v = bool(v) or bool(r)
        return v, i

    def parse_and(i):
        v, i = parse_cmp(i)
        while i < len(tokens) and tokens[i] == ("tok", "and"):
            r, i = parse_cmp(i + 1)
            v = bool(v) and bool(r)
        return v, i

    def parse_cmp(i):
        v, i = parse_atom(i)
        while i < len(tokens) and tokens[i][0] == "tok" and tokens[i][1] in (">=", "<=", "==", "!=", ">", "<"):
            op = tokens[i][1]
            r, i = parse_atom(i + 1)
            v = _cmp(v, op, r)
        return v, i

    def parse_atom(i):
        kind, t = tokens[i]
        if t in ("not", "!"):
            v, i = parse_atom(i + 1)
            return (not bool(v)), i
        if t == "(":
            v, i = parse_or(i + 1)
            if i < len(tokens) and tokens[i] == ("tok", ")"):
                i += 1
            return v, i
        return value(tokens[i]), i + 1

    try:
        if not tokens:
            return True
        if len(tokens) == 1 and tokens[0][0] == "prose" and not expr.strip().startswith("not "):
            return bool(flags.get(tokens[0][1], False))
        v, _ = parse_or(0)
        return bool(v)
    except (IndexError, TypeError, ValueError):
        # comparisons between None and ints etc. -> treat as "not equal / false"
        return False


def _cmp(a, op, b):
    try:
        if op == "==":
            return a == b
        if op == "!=":
            return a != b
        if a is None or b is None:
            return False
        if op == ">":
            return a > b
        if op == "<":
            return a < b
        if op == ">=":
            return a >= b
        if op == "<=":
            return a <= b
    except TypeError:
        return False
    return False


# ------------------------------------------------------------------ the model
class SpecModel:
    """Interpreter of the navigation spec. Produces snapshot dicts shaped like
    the legacy simulator's (event/screen/popup/title/note/buttons/seq)."""

    def __init__(self, spec: dict, start: str = "boot", variables: dict | None = None):
        self.spec = spec
        self.states = spec["states"]
        self.vars: dict[str, Any] = copy.deepcopy(DEFAULT_VARS)
        if variables:
            self.vars.update(variables)
        self.stack: list[str] = []
        self.seq = 0
        self.state: str | None = None
        self.trace: list[dict] = []
        self.pipeline_stages: list[str] = []
        self.pipeline_after: str | None = None
        self.in_host_request = False
        self.host_closed: bool = start in HOST_CLOSED_STATES
        self.pending_confirm: str | None = None
        self.as_popup = False   # screens opened by a host request are popups (legacy show_screen(popup=True))
        self.host_result: str | None = None
        self.error: str | None = None
        self._wallet_under: dict[str, Any] | None = None
        self._wallet_under_depth: int | None = None
        self.host_cmd: str | None = None
        self.host_screens: list[str] = []
        self._enter(start)

    # ------------------------------------------------------------- rendering
    def _buttons_of(self, st: dict) -> list[dict]:
        if st.get("menu"):
            menu = self.spec["menus"]["menus"][st["menu"]]
            return menu_buttons(menu, self.vars)
        out = []
        for b in st.get("buttons", []) or []:
            label = template(alias(str(b)), self.vars)
            out.append({"text": label, "has_value": False, "enabled": True})
        return out

    def snapshot(self, popup: bool | None = None) -> dict:
        st = self.states[self.state]
        template_id = st.get("screen")
        title, note = st.get("title"), st.get("note")
        if st.get("menu"):
            menu = self.spec["menus"]["menus"][st["menu"]]
            title = title or menu.get("title") or "What do you want to do?"
            note = note if note is not None else menu.get("note")
        snap = {
            "event": "screen", "seq": self.seq, "screen": TEMPLATE_TO_LEGACY_CLASS.get(template_id, template_id),
            "template": template_id, "popup": (bool(st.get("modal")) or self.as_popup) if popup is None else popup,
            "title": template(title, self.vars), "note": template(note, self.vars),
            "message": template(st.get("message"), self.vars),
            "labels": [template(l, self.vars) for l in self._labels_of(st)],
            "buttons": self._buttons_of(st), "widgets": [], "state": self.state,
        }
        return snap

    def _labels_of(self, st: dict) -> list[str]:
        out = []
        if st.get("menu"):
            for it in menu_items(self.spec["menus"]["menus"][st["menu"]], self.vars):
                if "section" in it:
                    out.append(template(it["section"], self.vars).upper())
        # The line on the wallet's policy is a label of its own on the legacy, on the three screens
        # that carry it: the address of a wallet, the screen that asks to add one and the one with
        # its details (`add_label(wallet.policy)`, `add_label("Policy: " + policy)`,
        # src/apps/wallets/screens.py:27,130). The spec model has no wallet, so the line says what
        # the spec records for the wallet the test mnemonic makes (`test_mnemonic["wallet policy"]`)
        # where no row says otherwise.
        policy = self.vars.get("policy") or ((self.spec.get("story_meta") or {}).get("test_mnemonic") or {}).get(
            "wallet policy", {}).get("value")
        screen = self.spec.get("screens", {}).get("screens", {}).get(st.get("screen") or "")
        for widget in (screen.get("widgets", []) if isinstance(screen, dict) else []):
            if policy and widget.get("type") == "label" and widget.get("role") == "policy":
                out.append(template(widget["text"], {**self.vars, "policy": policy}))
        # The controls of a screen of settings are labels on the legacy, their hints too
        # (`add_label(control["label"])`, `add_label(control.get("hint"))`,
        # src/gui/screens/settings.py:15-21): said as the Rust model says them.
        for control in st.get("controls") or []:
            for field in ("label", "hint"):
                text = template(control.get(field) or "", self.vars)
                if text and "{{" not in text:
                    out.append(text)
        return out

    def _emit(self) -> dict:
        self.seq += 1
        snap = self.snapshot()
        self.trace.append(snap)
        return snap

    def _keep_wallet_screen(self) -> None:
        """Keep the wallet variables of the screen under a host popup before the popup writes
        into them, as the legacy keeps the background screen object (`AsyncGUI.open_popup`,
        src/gui/async_gui.py:54-60) and the Rust model keeps `WALLET_VARS`
        (`keep_wallet_screen`, rust/model/src/lib.rs:807, :2562-2564)."""
        if self._wallet_under is None:
            self._wallet_under = {key: self.vars.get(key, _ABSENT) for key in WALLET_VARS}
            self._wallet_under_depth = len(self.stack) - 1

    def _restore_wallet_screen(self) -> None:
        """Put back the wallet variables kept under a host popup when its `$pop` closes the
        popup, as the legacy reloads the background screen (`AsyncGUI.close_popup`,
        src/gui/async_gui.py:62-65, :78-80) and the Rust model restores `WALLET_VARS`
        (`request_over`, rust/model/src/lib.rs:2540-2553)."""
        if self._wallet_under is None or self._wallet_under_depth is None:
            return
        if len(self.stack) > self._wallet_under_depth:
            return
        under = self._wallet_under
        self._wallet_under = None
        self._wallet_under_depth = None
        for key, value in under.items():
            if value is _ABSENT:
                self.vars.pop(key, None)
            else:
                self.vars[key] = value

    def _enter(self, target: str, flags: dict | None = None) -> None:
        """Move to `target` and follow automatic transitions until a visible screen."""
        flags = flags or {}
        previous = self.state
        request = self.in_host_request
        if target == "$pop":
            depth = max(1, int(flags.pop("$depth", 1)))
            depth = min(depth, len(self.stack))
            target = self.stack[-depth] if self.stack else "menu.main"
            for _ in range(depth):
                if self.stack:
                    self.stack.pop()
            self.as_popup = False
            self._restore_wallet_screen()
        elif target == "$pipeline":
            self._start_pipeline(flags.pop("$pipeline", "tx.sign"))
            return
        elif target == "error":
            # the alert of an error (Specter.handle_exception, src/specter.py:125-156): the name of
            # the error is its title, its text its message, and the row that enters carries both
            # in its `error`. The state is the spec's (`error`), with its button and its rows out.
            # A line titled `Unknown error` is what the legacy answers its host for an error it did
            # not expect (src/hosts/usb.py:174-177); on its panel that error is the alert `Error!`,
            # with "Something unexpected happened..." and, for its traceback, the reason
            title, _, message = flags.pop("$error", "Unknown error").partition(": ")
            if title == "Unknown error":
                title, message = "Error!", "Something unexpected happened...\n\n" + message
            self.vars["error_title"], self.vars["error_message"] = title, message
        elif target == "$self":
            target = self.state
        self.state = target
        self.in_host_request = False
        # automatic transitions (boot)
        for _ in range(10):
            auto = [t for t in self.spec["transitions"]
                    if t["from"] == self.state and t.get("do") == "auto"
                    and eval_expr(t.get("when"), self.vars, {})]
            if not auto:
                break
            t = auto[0]
            if t.get("push"):
                self.stack.append(t["push"])
            self.state = t["to"]
        if request and target != "$pop" and self.state not in self.host_screens:
            self.as_popup = False
            self._restore_wallet_screen()
        if self.state not in self.states:
            # a dynamic target with nothing behind it: report it, never crash the replay
            raise SpecError(f"landed on unknown state {self.state!r} (stack {self.stack}, came from {previous!r})")
        self._emit()

    def _start_pipeline(self, name: str) -> None:
        pipe = self.spec["pipelines"][name]
        self.pipeline_stages = [s["state"] for s in pipe["stages"]
                                if s.get("when", "always") == "always" or eval_expr(s["when"], self.vars, {})]
        self.state = self.pipeline_stages.pop(0) if self.pipeline_stages else "tx.confirm"
        self._emit()

    def _next_stage(self) -> None:
        if self.pipeline_stages:
            self.state = self.pipeline_stages.pop(0)
            self._emit()
        else:
            after = self.pipeline_after or "alert.tx_signed"
            self.pipeline_after = None
            self.state = after
            self._emit()

    # --------------------------------------------------------------- actions
    def _guard_vars(self, action: dict) -> dict:
        """Model variables as seen by guards: the PIN being typed shadows the stored one."""
        if action.get("do") == "pin":
            v = dict(self.vars)
            v["pin"] = action.get("value")
            return v
        return self.vars

    def _find_transition(self, action: dict) -> dict | None:
        flags = dict(action.get("flags", {}))
        if self.in_host_request:
            flags["host request"] = True
        flags.setdefault(CARD_HAS_FILE, bool(_card_files(self.vars)))
        label = action.get("label")
        guard_vars = self._guard_vars(action)
        for t in self.spec["transitions"]:
            if t["from"] != self.state or t.get("do") != action["do"]:
                continue
            if t["from"] == "menu.main" and t.get("to") == "alert.sd_no_files" and flags.get(CARD_HAS_FILE):
                continue
            arg = t.get("arg")
            if action["do"] == "click":
                want = normalize_label(alias(label))
                if arg == "title":
                    if label != "title":
                        continue
                elif arg and "{{" in arg:
                    # templated label (e.g. keystore.load_button, network item, file)
                    if not self._match_templated(arg, label, flags):
                        continue
                elif normalize_label(alias(arg)) != want:
                    continue
                if arg and "{{" not in arg and arg != "title":
                    flags["$value"] = self._menu_value(label)
            elif action["do"] == "pin":
                if arg == "any":
                    pass
                elif arg == "correct" and action.get("value") != self.vars.get("pin"):
                    continue
                elif arg == "wrong" and (action.get("value") == self.vars.get("pin") or self.vars.get("pin") is None):
                    continue
            elif action["do"] in ("text", "digits", "mnemonic"):
                flags["$text"] = action.get("value", "")
            elif action["do"] == "key":
                if arg != action.get("value"):
                    continue
            if not eval_expr(t.get("when"), guard_vars, flags):
                continue
            t = dict(t)
            t["_flags"] = flags
            return t
        return None

    def _variable_text(self, name: str) -> str:
        """A variable as the Rust model reads it (`str_var`): its text, "" when it is not set or
        is not a string."""
        value = self.vars.get(name)
        return value if isinstance(value, str) else ""

    def _button_named(self, label: str | None) -> dict | None:
        """The button of the screen shown that a click on `label` names, as the Rust model has
        it (`button_named`): both as `normalize_label` has them and as the screen shows them,
        without the recolour markup of LVGL that a tap does not send either. `None` when the
        screen shows no button of that name (a button whose `text` is not a string has no
        name: the Rust model could not load such a button)."""
        want = normalize_label(alias(label))
        for button in self._buttons_of(self.states[self.state]):
            text = button.get("text")
            if isinstance(text, str) and normalize_label(plain(text)) == want:
                return button
        return None

    def _menu_value(self, label: str | None) -> Any:
        """The value a click on `label` carries: the value of the button of the screen it names,
        `None` when there is no such button or it has none (`menu_value` of the Rust model)."""
        button = self._button_named(label)
        return button.get("value") if button is not None else None

    def _match_templated(self, arg: str, label: str | None, flags: dict) -> bool:
        """Whether a click on `label` takes the row whose argument is the template `arg`, as
        `match_templated` of the Rust model has it (#67): a tap lands on a button that is drawn,
        so a label the screen does not show is refused."""
        want = normalize_label(alias(label))
        if arg == "{{keystore.load_button}}":
            return want == normalize_label(self._variable_text("keystore.load_button"))
        if arg == "{{keystore.storage_button}}":
            return want == normalize_label(self._variable_text("keystore.storage_button"))
        if arg.startswith("Switch network"):
            return want == normalize_label(template(arg, self.vars))
        if arg == "{{network item}}":
            for net, name in NETWORK_NAMES.items():
                if want == normalize_label(name):
                    flags["$value"] = net
                    return True
            return False
        # any other placeholder ({{item}}, {{wallet name}}, {{key}}...): the clicked entry is the
        # button it names, and the value of that button is the value of the click
        button = self._button_named(label)
        if button is None:
            return False
        flags["$value"] = button.get("value")
        return True

    def _gate(self, t: dict) -> None:
        """Close or open the device towards its host on the rows that lock or unlock it: the
        rows of `wallet_before` and of the transition to `boot` in the Rust model
        (rust/model/src/lib.rs). A closed device answers nothing but the refusal (`_host`)."""
        target = t["to"]
        locks = (
            target == "boot"
            or (t["from"] == "menu.main" and t.get("arg") == "Lock device")
            or (t["from"] in ("prompt.mnemonic_warning", "prompt.card_switch") and target == "pin.enter")
        )
        unlocks = (
            (t["from"] == "pin.enter" and t.get("do") == "pin" and t.get("arg") == "correct")
            or (t["from"] == "pin.setup.confirm" and target != "alert.pin_mismatch")
        )
        if locks:
            self.host_closed = True
        elif unlocks:
            self.host_closed = False

    def act(self, action: dict) -> dict:
        """Apply one user action and return the screen snapshot that follows."""
        self.error = None
        self.host_result = None
        flags = {}
        if action["do"] == "host":
            return self._host(action)
        if action["do"] == "digits":
            # numeric keypads have no per-key transitions in the flow tables:
            # typing only changes the value shown, the screen stays the same
            self.vars["account_input"] = (self.vars.get("account_input") or "") + str(action.get("value", ""))
            self.seq += 1
            self.trace.append(self.snapshot())
            return self.trace[-1]
        t = self._find_transition(action)
        if t is None and action["do"] == "click" and str(self._menu_value(action.get("label"))).startswith("file:"):
            # a file of a list is chosen by a click on its name: the row `select` of the screen takes
            # it, as the Menu of the legacy returns the file (src/keystore/flash.py:275)
            t = self._find_transition(dict(action, do="select"))
            if t is not None:
                t["_flags"]["$value"] = self._menu_value(action.get("label"))
        if t is None:
            raise SpecError(f"no transition for {action} in state {self.state!r}")
        flags = t.get("_flags", {})
        self._gate(t)
        self._apply_set(t.get("set"), action, flags)
        self._keep_key_files(t, action)
        self._keep_saved_file(t)
        self.host_result = self._host_result_from(t.get("host_result"))
        target = t["to"]
        if target == "$next":
            self._next_stage()
            return self.trace[-1]
        depth = t.get("depth", 1)
        if isinstance(depth, str) and depth.startswith("$"):
            depth = int(self.vars.get(depth[1:], 1))
        flags["$depth"] = depth
        if t.get("push"):
            self.stack.append(template(t["push"], self.vars) if "{{" in str(t["push"]) else t["push"])
        if target == "$pipeline":
            flags["$pipeline"] = t.get("pipeline", "tx.sign")
            self.pipeline_after = self.stack.pop() if self.stack and self._pushed_after(t) else None
        if target == "error":
            flags["$error"] = t.get("error", "Unknown error")
        was_request = self.in_host_request
        self._enter(target, flags)
        self._request_answered(was_request, target, t)
        return self.trace[-1]

    def _host_result_from(self, result: Any) -> Any:
        """Map the placeholder answers of the flow tables to concrete strings."""
        if result == "<base64 signature>":
            if not self.vars.get("mnemonic_loaded"):
                # the wallet is asked for the signature when the user confirms, and holds no key:
                # the line the row of the command states (`errors`, `no key`)
                return self.spec["commands"]["signmessage"]["errors"]["no key"]
            # the model cannot sign: 65 recoverable-signature bytes -> 88 base64 chars
            return "A" * 87 + "="
        if result == "<wif>":
            return "L" * 52
        if result == "<label>":
            return self.vars.get("label") or "Specter-DIY"
        return result

    def _pushed_after(self, t: dict) -> bool:
        # the pushed state for a pipeline is the "after" screen, not a return target
        return t.get("to") == "$pipeline"

    def _apply_set(self, assigns: dict | None, action: dict, flags: dict) -> None:
        if not assigns:
            return
        for key, val in assigns.items():
            if key == "stack" and val == "clear":
                self.stack = []
                self._wallet_under = None
                self._wallet_under_depth = None
                continue
            if key == "wallet.name" and isinstance(val, str) and val == "$rename_text":
                old = self.vars.get("wallet.name")
                new = self.vars.get("rename_text")
                if old in self.vars.get("wallets", []):
                    self.vars["wallets"] = [new if w == old else w for w in self.vars["wallets"]]
            if key == "wallets" and isinstance(val, list):
                self.vars[key] = list(val)
                continue
            if key == "wallets":
                if isinstance(val, str) and val.startswith("remove"):
                    name = self.vars.get("wallet.name")
                    self.vars["wallets"] = [w for w in self.vars["wallets"] if (w["name"] if isinstance(w, dict) else w) != name]
                elif isinstance(val, str) and val.startswith("add"):
                    name = self.vars.get("new_wallet_name") or "Untitled"
                    self.vars["wallets"].append(name)
                continue
            self.vars[key] = self._value_of(val, action, flags)

    def _keep_key_files(self, t: dict, action: dict) -> None:
        """The files the keystore of the flash keeps, as the legacy keeps them: Done on the screen
        of the name writes the file of the name typed there (`save_mnemonic`,
        src/keystore/flash.py:227-239), and a delete removes the file chosen on the list
        (`delete_mnemonic`, :295-306). The list of the selection reads them (`menu_items`)."""
        saved = self.vars.get("key files")
        files = list(saved) if isinstance(saved, list) else []
        if t["to"] == "alert.key_stored" and self.vars.get("media") != "sd":
            name = self.vars.get("seed name")
            if name and name not in files:
                files.append(name)
        elif t["to"] == "alert.key_deleted":
            files = [f for f in files if "file:reckless." + f != self._menu_value(action.get("label"))]
        else:
            return
        self.vars["key files"] = sorted(files)

    def _int_var(self, name: str) -> int:
        """Read a model variable as an integer, defaulting to 0 when unset or non-numeric."""
        value = self.vars.get(name)
        if isinstance(value, bool):
            return 0
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                return 0
        return 0

    def _fingerprint(self) -> str:
        """The device fingerprint held by the spec (`story_meta["test_mnemonic"]["fingerprint"]`),
        or empty when absent."""
        meta = self.spec.get("story_meta") or {}
        tm = meta.get("test_mnemonic") or {}
        fp = tm.get("fingerprint")
        return str(fp).lower() if fp else ""

    def _first_word(self) -> str:
        """The first word of the recovery phrase for plaintext SD export (src/keystore/ram.py:402):
        the loaded mnemonic when held, else `first word`, else the spec's test mnemonic phrase."""
        mnemonic = self.vars.get("mnemonic")
        if isinstance(mnemonic, str) and mnemonic.strip() and mnemonic != "derived mnemonic":
            return mnemonic.split()[0]
        held = self.vars.get("first word")
        if isinstance(held, str) and held.strip():
            return held.strip().split()[0]
        meta = self.spec.get("story_meta") or {}
        tm = meta.get("test_mnemonic") or {}
        phrase = tm.get("phrase")
        if isinstance(phrase, str) and phrase.strip():
            return phrase.split()[0]
        return ""

    def _saved_file(self, t: dict) -> str | None:
        """The file name a save row writes on the SD card, as the legacy names it:
        wallet descriptor (src/apps/wallets/wallet.py:92), single key (src/apps/xpubs/xpubs.py:282,301),
        one account or a range of accounts (src/apps/xpubs/xpubs.py:132-135,145-148,170-206,390-404),
        BIP-85 mnemonic and data (src/apps/bip85.py:119-121,147-151,169,177), and plaintext mnemonic
        (src/keystore/ram.py:402,409)."""
        src = t["from"]
        target = t["to"]
        arg = t.get("arg") or ""
        if (src == "wallet.export" and target in ("alert.wallet_exported", "prompt.overwrite_sd")) or (
            src == "prompt.overwrite_sd" and target == "alert.wallet_exported"
        ):
            name = self._variable_text("wallet.name") or "wallet"
            return f"{name}.json"
        if src == "xpub.show" and target == "alert.xpub_saved_single":
            derivation = template(self._variable_text("derivation"), self.vars).rstrip("/")
            tail = derivation[2:] if derivation.startswith("m/") else derivation
            return f"{self._fingerprint()}-{tail.replace('/', '-')}.txt"
        if src == "xpubs.save_format" and target in (
            "alert.xpub_saved",
            "alert.xpubs_saved_all",
            "alert.xpubs_saved_all_cc",
            "prompt.xpubs_overwrite_sd",
        ):
            if arg == "Specter-DIY (plaintext)":
                prefix, ext = "specter-diy", "txt"
            elif arg == "Cold Card (json)":
                prefix, ext = "ckcc", "json"
            else:
                prefix, ext = "None", "json"
            fp = self._fingerprint()
            if self._variable_text("xpubs.export") == "range" or prefix == "None":
                a, b = self._int_var("from_account"), self._int_var("to_account")
                lo, hi = (a, b) if a <= b else (b, a)
                if prefix == "specter-diy":
                    return f"{prefix}-{fp}-{lo}-{hi}.txt"
                acct = lo if target == "prompt.xpubs_overwrite_sd" else hi
                return f"{prefix}-{fp}-{acct}-all.{ext}"
            return f"{prefix}-{fp}-{self._int_var('account')}-all.{ext}"
        if src == "prompt.xpubs_overwrite_sd" and target in (
            "alert.xpub_saved",
            "alert.xpubs_saved_all",
            "alert.xpubs_saved_all_cc",
        ):
            if self._variable_text("file"):
                return None
            fmt = self._variable_text("format")
            if not fmt:
                return None
            fp = self._fingerprint()
            ext = "txt" if fmt == "specter-diy" else "json"
            if self._variable_text("xpubs.export") == "range":
                a, b = self._int_var("from_account"), self._int_var("to_account")
                lo, hi = (a, b) if a <= b else (b, a)
                if fmt == "specter-diy":
                    return f"{fmt}-{fp}-{lo}-{hi}.txt"
                return f"{fmt}-{fp}-{hi}-all.{ext}"
            return f"{fmt}-{fp}-{self._int_var('account')}-all.{ext}"
        if (src == "bip85.mnemonic" and target in ("alert.bip85_saved", "prompt.bip85_overwrite_sd")) or (
            src == "prompt.bip85_overwrite_sd" and target == "alert.bip85_saved"
        ):
            return f"bip85-{self._fingerprint()}-mnemonic-{self._int_var('n')}-{self._int_var('index')}.txt"
        if src in ("bip85.wif", "bip85.xprv", "bip85.entropy") and target == "alert.bip85_saved":
            if src == "bip85.wif":
                what = "wif"
            elif src == "bip85.xprv":
                what = "xprv"
            else:
                what = f"hex-{self._int_var('bytes')}"
            return f"bip85-{self._fingerprint()}-{what}-{self._int_var('index')}.txt"
        if (src == "prompt.mnemonic_sd_warning" and target in ("alert.mnemonic_saved", "prompt.mnemonic_overwrite_sd")) or (
            src == "prompt.mnemonic_overwrite_sd" and target == "alert.mnemonic_saved"
        ):
            first = self._first_word()
            self.vars["first word"] = first
            return f"{first}.txt" if first else ""
        return None

    def _written_card_files(self, t: dict, name: str | None) -> list[str]:
        target = t["to"]
        if target not in CARD_SAVE_ALERTS:
            return []
        src = t["from"]
        arg = t.get("arg") or ""
        if src == "xpubs.save_format" and arg != "Specter-DIY (plaintext)":
            prefix = "ckcc" if arg == "Cold Card (json)" else "None"
            if self._variable_text("xpubs.export") == "range" or prefix == "None":
                a, b = self._int_var("from_account"), self._int_var("to_account")
                lo, hi = (a, b) if a <= b else (b, a)
                fp = self._fingerprint()
                return [f"{prefix}-{fp}-{acct}-all.json" for acct in range(lo, min(hi + 1, lo + CARD_SAVE_LIMIT))]
        if src == "prompt.xpubs_overwrite_sd":
            fmt = self._variable_text("format")
            if fmt and fmt != "specter-diy" and self._variable_text("xpubs.export") == "range":
                a, b = self._int_var("from_account"), self._int_var("to_account")
                lo, hi = (a, b) if a <= b else (b, a)
                fp = self._fingerprint()
                return [f"{fmt}-{fp}-{acct}-all.json" for acct in range(lo, min(hi + 1, lo + CARD_SAVE_LIMIT))]
            chosen = name if name is not None else self._variable_text("file")
            return [chosen] if chosen else []
        return [name] if name else []

    def _keep_saved_file(self, t: dict) -> None:
        """Set `file` (and `first word` for plaintext mnemonic export) before a save alert or
        overwrite prompt renders, so every `{{file}}` message names the file the legacy writes."""
        name = self._saved_file(t)
        if name is not None:
            self.vars["file"] = name
        written = self._written_card_files(t, name)
        if written:
            saved = self.vars.get("card files")
            files = list(saved) if isinstance(saved, list) else []
            for fname in written:
                if fname and fname not in files:
                    files.append(fname)
            self.vars["card files"] = sorted(files)

    def _value_of(self, val: Any, action: dict, flags: dict) -> Any:
        if isinstance(val, str):
            if val == "$pin":
                return action.get("value")
            if val == "$text":
                return action.get("value", "")
            if val == "$value":
                return flags.get("$value")
            if val == "$label":
                return action.get("label")
            if val == "$recommended type":
                return recommended_type(self.vars.get("derivation"))
            if val == "$rename_text":
                return self.vars.get("rename_text")
            if val == "$request_label":
                return self.vars.get("label_new")
            if val == "$current_label":
                return self.vars.get("current label")
            if val == "$changed":
                return True
            if val == "-1":
                return (self.vars.get("attempts_left") or 0) - 1
            if val == "$index+1":
                return (self.vars.get("index") or 0) + 1
            if val == "$index-1":
                return max(0, (self.vars.get("index") or 0) - 1)
            if val == "$attempts_max":
                return self.vars.get("attempts_max")
            if val == "$account_input or 0":
                try:
                    return int(self.vars.get("account_input") or 0)
                except ValueError:
                    return 0
            if val == "$account_input or account":
                try:
                    return int(self.vars.get("account_input") or self.vars.get("account") or 0)
                except ValueError:
                    return self.vars.get("account", 0)
            if val == "m/$text":
                return typed_path(self.vars.get("account_input"))
            if val == "12 + 6*item for mnemonics":
                return 12 + 6 * int(self.vars.get("bip85.item") or 0)
            if val == "$derived":
                return "derived mnemonic"
            if val == "$payload":
                return action.get("payload", "")
            if val == "$mnemonic":
                return action.get("value", "")
            return val
        return val

    def _host_command(self, request: str) -> str:
        """Which row of the command table takes this request, as the apps of the legacy know
        it (`process_host_request`, src/specter.py): a command whose row gives a prefix is
        said by the first word of the request, cut at the space, being that prefix (each
        app compares it for equality); a command the legacy detects by its payload has no
        prefix and goes by its name here, as its wallets app reads a stream without one
        (`parse_stream`); what no app takes is tried as a mnemonic (`maybe_import_mnemonic`).
        A command the table gives to the calls between apps only is the request of no app:
        `set_mnemonic` lives in `cross_app_communicate`, where an app asks the root.

        The first word is what the 20 first bytes of the request hold before a blank, and a
        request shorter than 20 bytes with no blank is its own word (`get_prefix`,
        src/app.py:32-43). A word that no app has names nothing, and nothing more is read
        of the request: it is tried as a mnemonic, as the legacy tries it (#506)."""
        data = request.encode()
        head20 = data[:20]
        if b" " in head20:
            first: str | None = request[: head20.index(b" ")]
        elif len(data) < 20:
            first = request
        else:
            first = None
        if first is not None:
            for cmd_id, cmd in self.spec["commands"].items():
                prefix = cmd.get("prefix") or ""
                if prefix and not prefix.startswith("(") and first == prefix:
                    if "cross-app only" in str(cmd.get("app", "")):
                        break   # said by the first word, but no app of the host has that prefix
                    return cmd_id
            return "import_mnemonic"
        if request.startswith("cHNi") or request.startswith("UR:BYTES/"):
            return "sign"
        head = data[:40].decode(errors="ignore")
        if any(marker in head for marker in ("&", "tr(", "wsh(", "sh(")) and "?" not in head:
            return "addwallet"
        if head.startswith(("bitcoin:", "BITCOIN:")) or "index=" in head:
            return "verify_address"
        return "import_mnemonic"

    def _host(self, action: dict) -> dict:
        request = action.get("request", "")
        if self.host_closed:
            # the device is closed to its host: no screen, no answer but the refusal
            self.as_popup = False
            self.host_result = "error: Device is locked"
            return {"event": "host", "screen": None, "host_result": self.host_result}
        self.vars["mnemonic"] = self.vars.get("mnemonic")
        cmd_id = self._host_command(request)
        cmd = self.spec["commands"].get(cmd_id, {})
        errors = cmd.get("errors", {})
        # what follows the command word, or the whole of a request the legacy tells by what it
        # carries (`host_args` of the Rust model, rust/model/src/host.rs:187-200): read once, so
        # that a request too short for what a screen would read of it faults nowhere below (#559)
        word = "bip39:" if cmd_id == "backup" else cmd_id
        args = request[len(word) + 1:] if request.startswith(word + " ") else ("" if request == word else request)

        def refused(line: str) -> dict:
            """Answered without a screen: nothing this request shows is a popup."""
            self.as_popup = False
            self.host_result = line
            return {"event": "host", "screen": None, "host_result": self.host_result}

        if cmd_id in NO_KEY_REFUSED and cmd_id not in READ_BEFORE_KEY and not self.vars.get("mnemonic_loaded"):
            # `signmessage`, `addwallet` and `showaddr` are asked below, in the order of the Rust
            # model, which reads them before it asks for the key (`READ_BEFORE_KEY`): a path that
            # begins with `m` opens its prompt without a key and the refusal is the answer on
            # Confirm, and a request that cannot be read is refused with its line first
            self.as_popup = False
            self.host_result = self.spec["commands"][cmd_id]["errors"]["no key"]
            return {"event": "host", "screen": None, "host_result": self.host_result}
        if cmd_id == "import_mnemonic" and not host_request_is_mnemonic(request):
            # `maybe_import_mnemonic` raised: no app knows the request, no screen opens.
            # The line shows what is left of the request after the door of the mnemonic
            # read its first 240 bytes (`stream.read(240)`, src/specter.py:653; then
            # `stream.read(100)` of the refusal, src/specter.py:707): nothing, `b''`, for a
            # request of 240 bytes or fewer (#176)
            self.as_popup = False
            self.host_result = "error: Can't find matching app for this request:\n\n %r" % request.encode()[240:340]
            return {"event": "host", "screen": None, "host_result": self.host_result}
        if cmd_id == "backup" and not host_request_is_mnemonic(request.partition(" ")[2]):
            # src/apps/backup.py:23-25: the app judges the words, after the prefix, before it
            # makes a screen; src/hosts/usb.py:169-170 answers the error as it prints itself
            self.as_popup = False
            self.host_result = self.spec["commands"]["backup"]["errors"]["invalid"]
            return {"event": "host", "screen": None, "host_result": self.host_result}
        if cmd_id == "setlabel" and not request.partition(" ")[2].strip():
            # src/apps/label.py:33-35: the app reads the label after the prefix, strips it, and
            # refuses one that is nothing before it makes a screen; a request of the word alone
            # is left at its end by `get_prefix` (src/app.py), so there is no label to read;
            # src/hosts/usb.py:169-170 answers the error as it prints itself
            self.as_popup = False
            self.host_result = self.spec["commands"]["setlabel"]["errors"]["empty"]
            return {"event": "host", "screen": None, "host_result": self.host_result}
        if cmd_id == "getrandom":
            # src/apps/getrandom.py:31-40: the count after the prefix; one that is no number
            # leaves the default of 32 bytes; a negative count, or one over 1000, raises before
            # anything is shown, and the line of a negative count carries the count;
            # src/hosts/usb.py:169-170 answers the error as it prints itself
            try:
                num_bytes = int(request.partition(" ")[2].strip())
            except ValueError:
                num_bytes = 32
            if num_bytes < 0 or num_bytes > 1000:
                self.as_popup = False
                if num_bytes < 0:
                    self.host_result = "error: Seriously? %d bytes? No..." % num_bytes
                else:
                    self.host_result = self.spec["commands"]["getrandom"]["errors"]["too many"]
                return {"event": "host", "screen": None, "host_result": self.host_result}
        path = ""
        if cmd_id == "signmessage":
            # the path and the message, read before any screen as the Rust model reads them
            # (`message::read`, rust/crypto/src/message.rs:118-151), in the order of the legacy
            # (src/apps/signmessage/signmessage.py:39-59): one word is no data; a token that is
            # neither a path from `m` nor an even count of hex digits, eight at most read, is an
            # exception the device does not know, asked of nothing else; then the device has no
            # fingerprint to know the path by where it holds no key, and a token that is not the
            # fingerprint of the device is refused with its line; the path is read; then the
            # encoding of the message
            data = args.strip(ASCII_BLANKS)
            if " " not in data:
                return refused(errors["short"])
            path, message = data.split(" ", 1)
            fp = (self.spec["story_meta"]["test_mnemonic"]["fingerprint"]
                  if self.vars.get("test_mnemonic") else "73c5da0a").lower()
            if not path.startswith("m"):
                # the first eight characters of the token as hex, the whole of it where it is
                # shorter (rust/crypto/src/message.rs:131-132; `unhexlify`,
                # src/apps/signmessage/signmessage.py:47): what is not hex, or of an odd length,
                # is the exception; fewer than four bytes are not the fingerprint of the device
                # (message.rs:133-136; signmessage.py:48-49)
                head = path[:8]
                if not re.fullmatch(r"(?:[0-9a-fA-F]{2})+", head):
                    return refused(errors["malformed path"])
                if not self.vars.get("mnemonic_loaded"):
                    return refused(errors["no key"])
                if head.lower() != fp:
                    return refused(errors["fingerprint"])
                path = "m" + path[8:]
            try:
                steps = read_derivation(path)
            except (ValueError, OverflowError):
                return refused(errors["malformed path"])
            # the path as the legacy writes it back (`path_to_str` of its embit): `m`, the steps
            # in decimal, `h` for a hardened one
            path = "m" + "".join("/%d%s" % (step & 0x7FFFFFFF, "h" if step >= 0x80000000 else "") for step in steps)
            if not message.startswith(("ascii:", "base64:")):
                return refused(errors["encoding"])
        if cmd_id == "xpub":
            # src/apps/xpubs/xpubs.py:267-273: the path is read to the end of the request, stripped,
            # and one that is no path is refused with its line before anything is shown, as the Rust
            # wallet refuses it (`xpub`, rust/crypto/src/lib.rs:502-506): a step that is no number,
            # and a step the Rust wallet refuses as it reads it, beyond the range of an index or
            # negative, answer the same line. The legacy reads such a step and fails where the key
            # is derived, by an exception it does not know (`xpub m/4294967296`, measured on the
            # oracle, fa39eb7, 2026-12-26: `error: Unknown error`; `xpub m/-1`: a key): a
            # divergence of the port its ledger accepts (entry 14, rust/wallet/README.md; D16,
            # docs/playbook/reasoning.md), and the model follows the port (read_derivation)
            requested = args.strip(ASCII_BLANKS)
            try:
                read_derivation(requested)
            except (ValueError, OverflowError):
                return refused(errors["bad path"].replace("...", requested, 1))
        if cmd_id == "addwallet":
            # src/apps/wallets/manager.py:252-253, :768-772: a descriptor that is nothing cannot
            # be read, and is refused with the line of the parser before any screen, as the Rust
            # wallet refuses it (`checked`, rust/crypto/src/lib.rs:709-714) before it asks for the
            # key (`check_wallet`, rust/crypto/src/seam.rs:75-79): where the device holds none
            if not args.strip():
                return refused(errors["parse"])
            if not self.vars.get("mnemonic_loaded"):
                return refused(errors["no key"])
        if cmd_id == "sign":
            # rust/crypto/src/sign.rs, `psbt_bytes`: what is neither a PSBT in BC-UR nor base64
            # under `cHNi` is refused with the line of the legacy (src/apps/wallets/manager.py:209-216).
            # The model reads no PSBT: under the magic every request goes to its screen
            payload = args.strip(ASCII_BLANKS)
            if not payload.startswith(("UR:BYTES/", "cHNi")):
                return refused(errors["magic"])
        if cmd_id == "showaddr":
            # read as the Rust wallet reads it (`derived_address`, rust/crypto/src/lib.rs:595-637;
            # the legacy, src/apps/wallets/manager.py:276-283 and :683-716): the parts first, then
            # the redeem script the host sends, as hex, and the script type it is for, or the
            # count of the paths and the path itself; the key of the device is asked for before
            # the script type of a path is read (lib.rs:624)
            parts = args.split(" ")
            if len(parts) not in (2, 3):
                return refused(errors["arguments"])
            script_type, shown_path = parts[0], parts[1]
            if len(parts) == 3:
                if not re.fullmatch(r"(?:[0-9a-fA-F]{2})*", parts[2]):
                    return refused(errors["malformed path"])
                if script_type not in ("wsh", "sh-wsh", "sh"):
                    return refused(errors["unsupported script"].replace("<script>", script_type))
            else:
                if "," in shown_path:
                    return refused(errors["paths"])
                try:
                    # a path behind a fingerprint loses the eight characters of it
                    read_derivation(shown_path if shown_path.startswith("m/") else "m" + shown_path[8:])
                except (ValueError, OverflowError):
                    return refused(errors["malformed path"])
                if not self.vars.get("mnemonic_loaded"):
                    return refused(errors["no key"])
                if script_type not in ("wpkh", "sh-wpkh", "pkh"):
                    return refused(errors["unsupported script"].replace("<script>", script_type))
            if not shown_path.startswith("m") and not re.fullmatch(r"(?:[0-9a-fA-F]{2})*", shown_path[:8]):
                # the wallet that owns the address is looked for from the first eight characters
                # of the path as the fingerprint of the key (`owner_of`, lib.rs:567-568;
                # `find_wallet_from_address`, src/apps/wallets/manager.py:810-811)
                return refused(errors["malformed path"])
            if not self.vars.get("mnemonic_loaded"):
                return refused(errors["no key"])
        if cmd_id == "verify_address":
            # read before a wallet is looked for (`read_verify_address`, rust/model/src/crypto.rs:156-180;
            # src/apps/wallets/manager.py:259-271), in the order of the Rust model
            # (`verified_address`, rust/crypto/src/lib.rs:645-665)
            try:
                address, index = read_verify_address(request)
            except LookupError:
                return refused(errors["no index"])
            except ValueError:
                return refused(errors["malformed"])
            if index is None or not self.vars.get("wallets"):
                # no index named, or no wallet on the device: none can own the address
                # (find_wallet_from_address, src/apps/wallets/manager.py:801-824)
                return refused(errors["unknown"].replace("<addr>", address))
            if not 0 <= index < 1 << 31:
                # the index reaches the first wallet as it is, which asks for the address at it:
                # one that is negative, or of the hardened range or more, is refused with its
                # number before any screen (lib.rs:649-656; src/apps/wallets/wallet.py:154-155)
                return refused(errors["index out of range"].replace("<index>", str(index)))
            if not self.vars.get("mnemonic_loaded"):
                # a device that holds the PIN entered and no key holds no wallet either: the line
                # of a wallet that is not found, which the Rust model answers there (#559)
                return refused(errors["no key"].replace("<addr>", address))
        gui = cmd.get("gui", [])
        first_screen = None
        for g in gui:
            base = re.sub(r" \(.*", "", g)
            if base in self.states and not base.startswith("prompt.wallet_nokey"):
                first_screen = base
                break
        self.stack.append(self.state)
        confirm = action.get("confirm") or "Confirm"
        snap = None
        stop = action.get("stop_at_prompt", False)
        self.as_popup = True
        self.in_host_request = True
        self.host_cmd, self.host_screens = cmd_id, [re.sub(r" \(.*", "", g) for g in gui]
        if stop and first_screen:
            # USB protocol emulation: show the popup, let the caller click, answer later
            self.in_host_request = True
            self.as_popup = True
            self.vars["path"] = path if first_screen == "prompt.signmessage" else ""
            if first_screen == "prompt.setlabel":
                self.vars["current label"] = self.vars.get("label") or "Specter-DIY"
                self.vars["label_new"] = request.split(" ", 1)[1]
                self.vars["label"] = self.vars["label_new"]
            if first_screen == "wallet.confirm":
                self._keep_wallet_screen()
                self.vars["new_wallet_name"] = wallet_name_of(args)
                self.vars["wallet.name"] = self.vars["new_wallet_name"]
                origin = re.search(r"\[[0-9a-f]{8}(/[0-9h/]+)\]", request)
                if origin and origin.group(1) != "/44h/1h/0h":
                    first_screen = "prompt.wallet_nokey"  # key not ours: warning first
            elif first_screen == "wallet.address":
                self._keep_wallet_screen()
                self._address_place(cmd_id, args, request)
            if cmd_id == "sign":
                self.vars["signed_inputs"] = 0
                self.vars["num_inputs"] = 1
                self._start_pipeline("tx.sign")
            else:
                self.state = first_screen
                self._emit()
            self.pending_confirm = (cmd_id, request)
            return self.trace[-1]
        if first_screen == "prompt.signmessage":
            self.vars["path"] = path
            self.state = first_screen
            snap = self._emit()
            self._answer_prompt(confirm, "Confirm", "Cancel")
            return snap
        if first_screen == "prompt.slip77":
            # the prompt of the master blinding key opens where the device is unlocked to its host:
            # Confirm answers the key, Cancel the error of a user who backed out, as the rows of
            # the state say (#559)
            self.state = first_screen
            snap = self._emit()
            self._answer_prompt(confirm, "Confirm", "Cancel")
            return snap
        if first_screen == "wallet.address":
            # the screen of an address of a wallet opens (`WalletScreen`,
            # src/apps/wallets/screens.py:18-40): the model holds no address, and cannot tell
            # whether a wallet of the device owns the one asked for, so the request always
            # reaches it, as it does on the Rust model with its recorded wallet
            # (`VectorCrypto::show_address`, rust/model/src/crypto.rs). One tap is taken, the
            # label the caller gives or `Close`, the way out of the screen; a label the screen
            # does not show leaves the request waiting here, as where a story stops at it
            self._keep_wallet_screen()
            self._address_place(cmd_id, args, request)
            self.state = first_screen
            snap = self._emit()
            self.pending_confirm = (cmd_id, request)
            try:
                self.act({"do": "click", "label": action.get("confirm") or "Close"})
            except SpecError:
                return snap
            if self.host_result is None and self.state not in self.host_screens:
                # the request is over and the tap answered nothing: `answer_signed` of the Rust
                # model gives `success` for a verification, and for the address of its recorded
                # wallet (rust/model/src/host.rs:356-364)
                self.host_result = "success"
            return snap
        if first_screen == "prompt.setlabel":
            new_label = request.split(" ", 1)[1]
            old_label = self.vars.get("label") or "Specter-DIY"
            self.vars["label_new"] = new_label
            self.vars["label"] = new_label          # title shows the proposed label
            self.vars["current label"] = old_label  # message shows the current one
            self.state = first_screen
            snap = self._emit()
            if confirm == "Confirm":
                self.host_result = new_label
            else:
                self.host_result = "error: User cancelled"
                self.vars["label"] = old_label
            self._enter("$pop")
            return snap
        if first_screen == "wallet.confirm":
            self._keep_wallet_screen()
            self.vars["new_wallet_name"] = wallet_name_of(args)
            self.vars["wallet.name"] = self.vars["new_wallet_name"]
            # the model only holds the m/44h/1h/0h xpub of the test mnemonic: any
            # other origin path in the descriptor is a key that is not ours
            origin = re.search(r"\[[0-9a-f]{8}(/[0-9h/]+)\]", request)
            foreign = bool(origin) and origin.group(1) != "/44h/1h/0h"
            if foreign:
                self.state = "prompt.wallet_nokey"
                snap = self._emit()
                t = self._find_transition({"do": "click", "label": confirm, "flags": {"host request": True}})
                if t is None:
                    raise SpecError("cannot answer the foreign-key warning")
                if confirm != "Confirm":
                    self.host_result = "error: User cancelled"
                    self._enter("$pop")
                    return snap
                self.state = first_screen
                self._emit()
            else:
                self.state = first_screen
                snap = self._emit()
            t = self._find_transition({"do": "click", "label": confirm, "flags": {"host request": True}})
            if t is None:
                raise SpecError(f"cannot confirm addwallet in {self.state}")
            self._apply_set(t.get("set"), {"label": confirm}, {"host request": True})
            self.host_result = t.get("host_result")
            self._enter("$pop")
            return snap
        if first_screen == "mnemonic.imported":
            self.state = first_screen
            snap = self._emit()
            self._find_and_apply({"do": "click", "label": confirm})
            return snap
        if cmd_id == "sign":
            # the plain regtest vector: one unsigned input from the Default wallet, default sighash
            self.vars["signed_inputs"] = 0
            self.vars["num_inputs"] = 1
            self._start_pipeline("tx.sign")
            snap = self.trace[-1]
            t = self._find_transition({"do": "click", "label": confirm, "flags": {}})
            if t is None:
                raise SpecError(f"cannot answer {self.state}")
            self._apply_set(t.get("set"), {"label": confirm}, {})
            if t["to"] == "$pop":
                self.host_result = t.get("host_result")
                self.pipeline_stages = []
                self._enter("$pop")
            else:
                self._next_stage()
                if not self.pipeline_stages and self.state == "alert.tx_signed":
                    self.host_result = self.spec["commands"]["sign"]["example"]["response"]
                    self._enter("$pop")
            return snap
        if first_screen == "prompt.backup":
            self.state = first_screen
            snap = self._emit()
            self._answer_prompt(confirm, "Confirm", "Cancel")
            return snap
        # no GUI: answer from the command examples / simple derivations
        self.as_popup = False   # no screen was opened, so nothing is a popup
        self.in_host_request = False
        self.stack.pop()        # and none was opened: the frame pushed above must not keep Back here
        example = cmd.get("example", {})
        if cmd_id == "fingerprint":
            self.host_result = self.spec["story_meta"]["test_mnemonic"]["fingerprint"] if self.vars.get("test_mnemonic") else "73c5da0a"
        elif cmd_id == "listwallets":
            names = [(w["name"] if isinstance(w, dict) else w) for w in self.vars.get("wallets", [])]
            self.host_result = json.dumps(names)
        elif cmd_id == "getlabel":
            self.host_result = self.vars.get("label", "Specter-DIY")
        elif example.get("response"):
            self.host_result = example["response"]
        else:
            self.host_result = "success"
        return snap or {"event": "host", "screen": None, "host_result": self.host_result}

    def _address_place(self, cmd_id: str, args: str, request: str) -> None:
        """Where in its wallet the screen of an address is, as the request names it: the branch
        and the index (`WalletScreen(w, network, idx, branch_idx)`, src/apps/wallets/screens.py:18-40).
        The last two steps of the path of a `showaddr`, the index of the query of a verification;
        the first address of the receiving branch where neither reads so."""
        if cmd_id == "verify_address":
            try:
                _, index = read_verify_address(request)
            except (LookupError, ValueError):
                return
            if index is not None and 0 <= index < 0x80000000:
                self.vars["index"], self.vars["branch"] = index, "Receiving"
            return
        parts = args.split(" ")
        if not 2 <= len(parts) <= 3:
            return
        path = parts[1]
        if not path.startswith("m/"):
            # behind the fingerprint of the device, eight hex digits (manager.py:704-705)
            path = "m" + path[8:]
        try:
            steps = read_derivation(path)
        except (ValueError, OverflowError):
            return
        if len(steps) >= 2 and all(0 <= step < 0x80000000 for step in steps[-2:]):
            branch, index = steps[-2:]
            self.vars["index"] = index
            self.vars["branch"] = {0: "Receiving", 1: "Change"}.get(branch, "Branch %d" % branch)

    def _answer_prompt(self, confirm: str | None, yes: str, no: str) -> None:
        label = confirm or yes
        t = self._find_transition({"do": "click", "label": label, "flags": {"host request": True}})
        if t is None:
            raise SpecError(f"cannot answer prompt in {self.state} with {label!r}")
        self._apply_set(t.get("set"), {"label": label}, {"host request": True})
        self.host_result = self._host_result_from(t.get("host_result"))
        self._enter("$pop")

    def _find_and_apply(self, action: dict) -> None:
        t = self._find_transition(action)
        if t is None:
            raise SpecError(f"no transition for {action} in {self.state!r}")
        flags = t.get("_flags", {})
        self._apply_set(t.get("set"), action, flags)
        self.host_result = t.get("host_result")
        was_request = self.in_host_request
        self._enter(t["to"], flags)
        self._request_answered(was_request, t["to"], t)

    def _request_answered(self, was_request: bool, target: str, t: dict) -> None:
        """Answer a request of the host that the row `t` ended without an answer, as the Rust
        model does (`act`, rust/model/src/lib.rs:2018-2029): a popup that closed or a Cancel is a
        user who backed out (`error: User cancelled`, what the USB host of the legacy answers to
        nothing, src/hosts/usb.py:78-79), a way that went through is a success. The request is
        over where the row goes to `$pop` or walks out of the screens the command table names
        for it (`in_request_screens`, :2464-2466; the rule at :2003). Nothing where the Rust
        model answers with what the wallet signed or computed (`answer_signed`: the PSBT of a
        `sign`, rust/model/src/lib.rs:2717; the address of `showaddr`, the `success` of
        `verify_address`, rust/model/src/host.rs:338-343). Of these the model holds no address:
        where the screen of the address is closed it answers `success`, as the Rust model does
        for its recorded wallet (#559)."""
        if self.host_result is not None or not was_request:
            return
        if self.host_cmd in SIGNED_ANSWERS:
            if t.get("from") == "wallet.address" and target == "$pop":
                self.host_result = "success"
            return
        if target != "$pop" and self.state in self.host_screens:
            return
        tapped = plain(str(t.get("arg") or "")).lower()
        backed_out = target == "$pop" or tapped.startswith("cancel") or tapped.startswith("back")
        self.host_result = "error: User cancelled" if backed_out else "success"

    # PIN special cases: the typed PIN is remembered for confirmation and unlock
    def act_pin(self, value: str) -> dict:
        prev = self.state
        if prev == "pin.setup.confirm":
            self.vars["pin_tmp_ok"] = (value == self.vars.get("pin_tmp"))
        snap = self.act({"do": "pin", "value": value})
        if prev == "pin.setup.confirm" and self.state != "alert.pin_mismatch":
            # the new PIN was confirmed: it is the PIN from now on
            self.vars["pin"] = value
            self.vars["attempts_left"] = self.vars.get("attempts_max")
        return snap
