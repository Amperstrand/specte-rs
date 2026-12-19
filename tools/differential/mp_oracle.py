"""The side of the legacy in the differential run: it runs INSIDE the MicroPython of the
oracle (`bin/micropython_unix`, built from the legacy tree at the commit `spec/legacy/
inventory.json` names), with the legacy modules imported unmodified from that tree.

The protocol is that of `rust/fuzz-driver`: one JSON case per line of the standard input,
one answer per line out, `{"id": <number>, "answer": {...}}`.

An answer is what the legacy function paired with the command returns (`tools/
differential/README.md` has the table), `{"error": <class>, "message": <text>}` where it
raises, or, for the host commands, `{"line": <the line a host reads>, "exception":
{"class", "message"}} ` where that line is the one the USB host writes for an exception
(src/hosts/usb.py:166-181: the message of a `BaseError`, `Unknown error` for any other
exception on the device).

For the two doors of a mnemonic (`host_import_mnemonic`, `host_backup`) the request is
asked of `Specter.process_host_request` itself (src/specter.py:679-729): the Specter it
runs on is a stand-in with the GUI of the oracle, the keystore of the case and the apps of
the device that a request of these kinds can reach (the backup app); where no app claims
the request, the code falls to `maybe_import_mnemonic` (:650-677) as on the device. A
screen a door opens is recorded as it is built (`_door_screen`), and Confirm is tapped at
it (`_confirm`): one run of the code of the legacy for the request and for its answer.

What is swapped for a stand-in is as little as the screen: a function that shows one gets
an async function that taps Confirm, and a screen class an app builds on the path of the
oracle is replaced by a class that only is built (with no display, building the real ones
crashes the interpreter). The class of the screen of an xpub keeps what `show_xpub` gives
it, and the `print` of the specter module prints nothing (`_unprinted`). The randomness of
the seal is the IV of the case (the `rng` of `helpers` is replaced for one case, so
`aead_encrypt` itself stays the code of the legacy). Nothing of a number
is re-implemented: the `int` that reads a step of a path is the one of this MicroPython.

The environment:
- `SPECTER_LEGACY_ROOT`: the legacy tree (required)
- `SPECTER_DIFF_SCRATCH`: a directory the oracle may write to (required)
"""

import sys
import os
import gc
import json
from io import BytesIO
from binascii import hexlify, unhexlify

ROOT = os.getenv("SPECTER_LEGACY_ROOT")
SCRATCH = os.getenv("SPECTER_DIFF_SCRATCH")
# the order of test/run_native_tests.py of the legacy: embit's package before the folder
# that holds its repository
for part in [
    "src",
    "f469-disco/libs/common/embit/src",
    "f469-disco/libs/common",
    "f469-disco/libs/unix",
    "f469-disco/usermods/udisplay_f469/display_unixport",
]:
    sys.path.append(ROOT + "/" + part)

import asyncio  # noqa: E402
from errors import BaseError  # noqa: E402
from embit import bip32, bip39, bip85  # noqa: E402
from embit.liquid.networks import NETWORKS  # noqa: E402
from embit.descriptor import Descriptor  # noqa: E402
from keystore.ram import RAMKeyStore  # noqa: E402
from keystore.core import KeyStoreError  # noqa: E402
from app import BaseApp  # noqa: E402
from apps.xpubs import xpubs as xpubs_module  # noqa: E402
from apps.signmessage import signmessage as signmessage_module  # noqa: E402
from apps.wallets import manager as manager_module  # noqa: E402
from apps.wallets.wallet import Wallet  # noqa: E402
from apps.backup import App as BackupApp  # noqa: E402
import apps.backup as backup_module  # noqa: E402
import specter as specter_module  # noqa: E402
import helpers  # noqa: E402
import qrencoder  # noqa: E402
import doors  # noqa: E402

REAL_RNG = helpers.rng
COUNTER = [0]


class _Screen:
    """Stands in for a screen class of the legacy: it is built, and forgotten."""

    def __init__(self, *args, **kwargs):
        pass


# the screens the apps build on the paths of the oracle: with no display they are
# stand-ins, so the code between them is the code of the legacy
manager_module.Prompt = _Screen
manager_module.ConfirmWalletScreen = _Screen
manager_module.WalletScreen = _Screen
signmessage_module.Prompt = _Screen


def _unprinted(*args, **kwargs):
    """Stands in for the `print` of the specter module: what it prints is a trace of the
    console (the error the import door raised, src/specter.py:705), not a line a host reads.
    The standard output of the oracle is the protocol, and its standard error is a pipe
    nobody reads until the process dies (`tail` of the orchestrator): the trace would stop
    the oracle at its 64 KB."""


def _door_screen(name):
    """Stands in for a screen a door of a mnemonic builds (`MnemonicPrompt` of the import,
    `Prompt` and its `MnemonicTable` of the backup): keeps the words its table shows, and
    is the screen the door built last (`_SHOWN`)."""

    class _StandIn:
        def __init__(self, *args, **kwargs):
            self.name = name
            self.what = kwargs
            self.words = None
            self.message = args[1] if len(args) > 1 else None
            _SHOWN[0] = self

        def align(self, *args, **kwargs):
            pass

        def set_mnemonic(self, mnemonic):
            self.words = mnemonic

    return _StandIn


specter_module.print = _unprinted
specter_module.MnemonicPrompt = _door_screen("MnemonicPrompt")
backup_module.Prompt = _door_screen("Prompt")
backup_module.MnemonicTable = _door_screen("Prompt")


def _text(case, key):
    return case.get(key) or ""


def _hex(data):
    return hexlify(data).decode()


def _scratch(tag):
    COUNTER[0] += 1
    return "%s/%s-%d" % (SCRATCH, tag, COUNTER[0])


def _loader(title=None):
    pass


def _empty_keystore():
    """`RAMKeyStore` as a device without a key holds it."""
    keystore = RAMKeyStore()
    keystore.show_loader = _loader
    return keystore


def _keystore(case):
    """`RAMKeyStore` with the mnemonic of the case loaded as the device loads it."""
    keystore = RAMKeyStore()
    keystore.show_loader = _loader
    keystore.set_mnemonic(_text(case, "words"), _text(case, "passphrase"))
    return keystore


async def _confirm_false(scr):
    return False


class _XpubScreen:
    """Stands in for `XPubScreen` of the legacy: keeps what `show_xpub` gives it."""

    CREATE_WALLET = 1

    def __init__(self, **what):
        self.what = what
        _SHOWN[0] = self


def _wallet_fields(wallet, name=False):
    descriptor = wallet.descriptor
    fields = {
        "policy": wallet.policy,
        "multisig": descriptor.is_basic_multisig,
        "k": descriptor.miniscript.args[0].num if descriptor.is_basic_multisig else None,
        "n": len(descriptor.keys),
        "sorted": descriptor.is_sorted,
        "branches": descriptor.num_branches,
        "text": str(descriptor),
    }
    if name:
        fields["name"] = wallet.name
    return fields


_SHOWN = [None]


class _FixedRandom:
    """The `rng` of `helpers` for one case: its bytes are the IV of the case."""

    def __init__(self, iv):
        self.iv = iv

    def get_random_bytes(self, count):
        return self.iv[:count]


def _qr_parts(encoder_class, case):
    # the encoders read the payload from a file, as the hosts of the legacy hand it to
    # them (`BytesIO` of this MicroPython has no `tell`)
    payload = _scratch("payload")
    with open(payload, "wb") as out:
        out.write(unhexlify(_text(case, "data")))
    path = _scratch("qr")
    data = open(payload, "rb")
    with encoder_class(data, case["max_part_len"], path) as encoder:
        result = {
            "seq_len": len(encoder),
            "parts": [encoder[i] for i in range(len(encoder))],
            "full": encoder.get_full(),
        }
    data.close()
    return result


async def _confirm(screen):
    return True


def _usb_line(go):
    """The line the USB host answers to a request (`process_command`, src/hosts/usb.py:
    158-178) for what the coroutine `go()` returns, with what raised when something did.
    An exception that is no `BaseError` is answered as the device answers it, `error:
    Unknown error` alone (usb.py:176-178); the simulator of the legacy answers the
    exception after it (usb.py:174-175)."""
    try:
        result = asyncio.run(go())
    except BaseError as error:
        return b"error: %s" % error, {"class": type(error).__name__, "message": str(error)}
    except Exception as error:
        return b"error: Unknown error", {"class": type(error).__name__, "message": str(error)}
    if result is None or result is False:
        return b"error: User cancelled", None
    if result is True:
        return b"success", None
    return result[0].read(), None


def _host_line(app, request):
    return _usb_line(lambda: app.process_host_command(BytesIO(request), _confirm))


class _DoorGui:
    """The GUI as `process_host_request` asks of it: a loader that shows nothing."""

    def show_loader(self, title=None):
        pass

    def hide_loader(self):
        pass


class _DoorDevice:
    """The Specter the two doors run on: what `process_host_request` and
    `maybe_import_mnemonic` ask of it (src/specter.py:650-729), its GUI, its apps, its
    keystore and `init_apps` once a key is loaded. The apps are the backup app, the one a
    request of these kinds can reach (`doors.py` says why any other is not asked);
    `init_apps` makes the wallets of the key again on the device, and nothing here."""

    def __init__(self, keystore, network):
        self.gui = _DoorGui()
        self.keystore = keystore
        app = BackupApp(_scratch("backup"))
        app.init(keystore, network, _loader, None)
        self.apps = [app]

    def init_apps(self):
        pass

    maybe_import_mnemonic = specter_module.Specter.maybe_import_mnemonic


def _doors(case):
    """The two doors of a mnemonic of the device, the request as a host sends it: the
    screen the request opens and the words its table shows (both empty where none opens),
    the line the host reads with Confirm tapped (`line`), and the key the device holds
    after it (`after`: the fingerprint the host reads, `none` where it is refused; the
    line as read is `after_asked`)."""
    request = _text(case, "request").encode()
    elsewhere = doors.claimed_elsewhere(request)
    if elsewhere:
        return {"unreachable": "not a request of a door of a mnemonic: %s answers it" % elsewhere}
    try:
        keystore = _keystore(case) if case.get("words") else _empty_keystore()
    except Exception as error:
        # no key, so nothing is answered: the port has no key of these words either
        return {"unreachable": "no key: %s: %s" % (type(error).__name__, str(error))}
    network = case["network"]
    device = _DoorDevice(keystore, network)
    _SHOWN[0] = None
    line, why = _usb_line(
        lambda: specter_module.Specter.process_host_request(device, BytesIO(request), True, None, _confirm))
    shown = _SHOWN[0]
    screen = shown.name if shown is not None else ""
    words = ""
    if shown is not None:
        words = shown.words if shown.words is not None else (shown.what.get("mnemonic") or "")
    app = xpubs_module.XpubApp(_scratch("xpubs"))
    app.init(keystore, network, _loader, None)
    held, _ = _host_line(app, b"fingerprint")
    return {
        "screen": screen,
        "words": words,
        "line": line.decode(),
        "after": "none" if held.startswith(b"error:") else held.decode(),
        "after_asked": held.decode(),
        "exception": why,
    }


def _host(case):
    command = case["cmd"]
    try:
        keystore = _keystore(case)
    except Exception as error:
        # no key, so nothing is answered: the port has no key of these words either
        return {"unreachable": "no key: %s: %s" % (type(error).__name__, str(error))}
    network = case["network"]
    args = _text(case, "args").encode()
    if command == "host_fingerprint":
        app = xpubs_module.XpubApp(_scratch("xpubs"))
        app.init(keystore, network, _loader, None)
        line, why = _host_line(app, b"fingerprint")
        return {"line": line.decode(), "exception": why}
    if command == "host_xpub":
        app = xpubs_module.XpubApp(_scratch("xpubs"))
        app.init(keystore, network, _loader, None)
        # the host sends the command word and the rest in one line
        line, why = _host_line(app, b"xpub " + args if args else b"xpub")
        return {"line": line.decode(), "exception": why}
    if command == "host_signmessage":
        app = signmessage_module.MessageApp(_scratch("message"))
        app.init(keystore, network, _loader, None)
        line, why = _host_line(app, b"signmessage " + args)
        return {"line": line.decode(), "exception": why}
    if command == "host_addwallet":
        # the files of the wallets go to a directory of this case
        BaseApp.TEMPDIR = _scratch("tmp")
        manager = manager_module.WalletManager(_scratch("wallets"))
        manager.init(keystore, network, _loader, None)
        added, why = _host_line(manager, b"addwallet " + args)
        listed, why2 = _host_line(manager, b"listwallets")
        return {
            "addwallet": added.decode(),
            "listwallets": listed.decode(),
            "exception": why,
            "list_exception": why2,
        }
    if command in ("host_showaddr", "host_verify_address", "host_showaddr_multi", "host_verify_address_multi"):
        # the same wallets app, with the wallet of the case added before the request or
        # without one: the `Default` wallet is made by `init` as the device makes it
        BaseApp.TEMPDIR = _scratch("tmp")
        manager = manager_module.WalletManager(_scratch("wallets"))
        manager.init(keystore, network, _loader, None)
        added = b"none"
        if case.get("add"):
            added, _ = _host_line(manager, b"addwallet " + _text(case, "add").encode())
        if command.startswith("host_showaddr"):
            request = b"showaddr " + args
        else:
            # a request without a command word: the app knows it by its shape (`parse_stream`,
            # src/apps/wallets/manager.py:202-203), and skips the scheme of Bitcoin itself
            request = _text(case, "request").encode()
            if manager.parse_stream(BytesIO(request))[0] != manager_module.VERIFY_ADDRESS:
                return {"unreachable": "the wallets app does not read the request as one to verify an address"}
        line, why = _host_line(manager, request)
        return {"addwallet": added.decode(), "line": line.decode(), "exception": why}
    raise ValueError("unknown host command %s" % command)


def _run(case):
    command = case["cmd"]
    if command == "mnemonic_is_valid":
        return {"valid": bool(bip39.mnemonic_is_valid(_text(case, "words")))}
    if command == "seed":
        # the keystore strips the words and checks them first (src/keystore/ram.py:54-62)
        words = _text(case, "words").strip()
        if not bip39.mnemonic_is_valid(words):
            raise KeyStoreError("Invalid mnemonic")
        return {"seed": _hex(bip39.mnemonic_to_seed(words, _text(case, "passphrase")))}
    if command == "root_key":
        return {"xprv": _keystore(case).root.to_string()}
    if command == "bip85_mnemonic":
        return {"mnemonic": bip85.derive_mnemonic(
            _keystore(case).root, num_words=case["num_words"], index=case["index"])}
    if command == "bip85_wif":
        return {"wif": str(bip85.derive_wif(_keystore(case).root, index=case["index"]))}
    if command == "bip85_xprv":
        return {"xprv": str(bip85.derive_xprv(_keystore(case).root, index=case["index"]))}
    if command == "bip85_hex":
        raw = bip85.derive_hex(_keystore(case).root, case["num_bytes"], case["index"])
        return {"hex": _hex(raw)}
    if command == "path_parse":
        return {"steps": bip32.parse_path(_text(case, "path"))}
    if command == "slip132":
        network = NETWORKS[case["network"]] if case.get("network") else None
        return {"version": _hex(bip32.detect_version(
            _text(case, "path"), default=_text(case, "default"), network=network))}
    if command == "xpub_export":
        # the real `show_xpub` (src/apps/xpubs/xpubs.py:280-296); its screen is a recorder
        keystore = _keystore(case)
        app = xpubs_module.XpubApp(_scratch("xpubs"))
        app.init(keystore, case["network"], _loader, None)
        screen = xpubs_module.XPubScreen
        xpubs_module.XPubScreen = _XpubScreen
        try:
            asyncio.run(app.show_xpub(_text(case, "derivation"), _confirm_false))
        finally:
            xpubs_module.XPubScreen = screen
        shown = _SHOWN[0].what
        return {
            "canonical": shown["xpub"],
            "slip132": shown["slip132"],
            "prefix": shown["prefix"],
            "derivation": _text(case, "derivation").rstrip("/"),
        }
    if command == "descriptor_parse":
        return _wallet_fields(Wallet(Descriptor.from_string(_text(case, "descriptor"))))
    if command == "descriptor_wallet":
        return _wallet_fields(Wallet.parse(_text(case, "descriptor")), name=True)
    if command == "descriptor_address":
        wallet = Wallet.parse(_text(case, "descriptor"))
        address, _ = wallet.get_address(case["index"], case["network"], branch_index=case["branch"])
        return {"address": address}
    if command == "aead_encrypt":
        helpers.rng = _FixedRandom(unhexlify(case["iv"]))
        try:
            data = helpers.aead_encrypt(
                unhexlify(case["key"]), unhexlify(_text(case, "adata")), unhexlify(_text(case, "plaintext")))
        finally:
            helpers.rng = REAL_RNG
        return {"data": _hex(data)}
    if command == "aead_decrypt":
        adata, plaintext = helpers.aead_decrypt(unhexlify(_text(case, "data")), unhexlify(case["key"]))
        return {"adata": _hex(adata), "plaintext": _hex(plaintext)}
    if command == "qr_text_parts":
        return _qr_parts(qrencoder.Base64QREncoder, case)
    if command == "qr_bcur_parts":
        return _qr_parts(qrencoder.LegacyBCUREncoder, case)
    if command in ("host_import_mnemonic", "host_backup"):
        return _doors(case)
    return _host(case)


async def _confirm_false(screen):
    return False


def answer(case):
    try:
        return _run(case)
    except Exception as error:
        return {"error": type(error).__name__, "message": str(error)}


def main():
    out = sys.stdout
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            case = json.loads(line)
            result = answer(case)
        except Exception as error:
            # a case that is not JSON, or has no field the oracle reads
            result = {"unreachable": "%s: %s" % (type(error).__name__, str(error))}
            case = {}
        # the standard output of this port is not buffered: its `flush` fails when
        # nothing is pending, so nothing is flushed here
        out.write(json.dumps({"id": case.get("id"), "answer": result}))
        out.write("\n")
        gc.collect()


main()
