"""What the legacy writes to its card, by the legacy's own functions under CPython: the expectations of the files.

The tests of the card (`test_sdcard.py`) and the journey "what the card holds" (`journey.py`)
read back what the port wrote to an image with the DOS tools (`sdcard.py`) and compare it
with what this module says the legacy writes. Nothing of it is the Rust under test, and
nothing of it is a second guess at the legacy: the texts come from the modules of the legacy
itself, run under CPython.

- The descriptor of a wallet: `Descriptor.branch` and `add_checksum` of embit, and the object
  `Wallet.export_menu` fills (src/apps/wallets/wallet.py:75-84), written as `json.dump` writes it.
- Every key of an account: `_dump_account` of the app of the xpubs itself
  (src/apps/xpubs/xpubs.py:208-255), called with a keystore that answers what the legacy's
  keystore answers for the words: `get_xpub(derivation)` and `fingerprint`.
- BIP-85: `derive_mnemonic`, `derive_wif`, `derive_xprv` and `derive_hex` of the embit the
  firmware vendors, which derives the published BIP-85 (#171 says what was believed
  otherwise for a day, and what holds the module of the port to it).
- One key: what the screen of the legacy shows, as `show_xpub` and `XPubScreen.__init__` make
  it (src/apps/xpubs/xpubs.py:282-297, src/apps/xpubs/screens.py:19-24): the origin, then the
  key in the version SLIP-132 gives its account type where that differs from the plain one.
  The calls are those of the legacy (`get_xpub`, `detect_version`, `to_base58`); the four lines
  that put them together are written here, as the legacy writes them.
- The mnemonic in plaintext: the words.

The host of the card of the legacy, `SDHost` (src/hosts/sd.py), runs under CPython too, with
the device stood in (`CardHost`): its list of the files of a card, the request it makes of one,
the name it writes an answer under, its prompts and the bytes it writes, on a card the test
holds in a dict. The journey of the card as a host (`journey_sd_host` of `journey.py`) holds
the port to it on the same card, tap for tap.

The tree of the legacy is read where the harness reads its bip39 (`SPECTER_LEGACY_ROOT`,
`/root/src/specter-diy` by default): `f469-disco/libs/common/embit/src` and `src/`. Where it
is not there, `Legacy` cannot be made, and a test that needs it is skipped with that said.
The words are the test mnemonic of the stories, or one a test makes: never a real key.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import types
from binascii import hexlify
from pathlib import Path

ROOT = Path(os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/specter-diy"))
# the test mnemonic of the spec: public test material
TEST_WORDS = " ".join(["abandon"] * 11 + ["about"])


class Legacy:
    """The functions of the legacy that make the files of the card."""

    def __init__(self, root: Path = ROOT):
        embit = root / "f469-disco" / "libs" / "common" / "embit" / "src"
        source = root / "src"
        # where the modules of the firmware are, for what is loaded from there afterwards
        self.source = source
        if not (embit / "embit" / "bip85.py").is_file() or not (source / "apps" / "xpubs" / "xpubs.py").is_file():
            raise FileNotFoundError(f"the tree of the legacy is not at {root}: its embit and its apps are needed")
        # the tree first, whatever is on the path already (the harness appends the same one)
        sys.path[:] = [known for known in sys.path if known != str(embit)]
        sys.path.insert(0, str(embit))
        # by name, once the tree is on the path: `embit` is not a package of requirements.txt,
        # it is the tree of the legacy (as the harness takes its bip39). An embit installed on
        # the host would answer first, by the path or because it is loaded already (one is, on
        # ai-legion-small): the expectations are those of the tree the firmware vendors, so an
        # embit that is not from the tree is dropped from the cache before anything is asked
        # of it, and an import from anywhere else is refused.
        tree = embit.resolve()
        for name in [n for n in sys.modules if n == "embit" or n.startswith("embit.")]:
            if not Path(getattr(sys.modules[name], "__file__", "") or ".").resolve().is_relative_to(tree):
                del sys.modules[name]
        try:
            self.bip32 = importlib.import_module("embit.bip32")
            self.bip39 = importlib.import_module("embit.bip39")
            self.bip85 = importlib.import_module("embit.bip85")
            self.Descriptor = importlib.import_module("embit.descriptor").Descriptor
            self.add_checksum = importlib.import_module("embit.descriptor.checksum").add_checksum
            self.networks = importlib.import_module("embit.networks").NETWORKS
        except (ImportError, OSError) as error:
            # not there, or not to be read by this user
            raise FileNotFoundError(f"the tree of the legacy is not read at {root}: {error}") from error
        if not Path(self.bip85.__file__).resolve().is_relative_to(tree):
            raise FileNotFoundError(f"embit was imported from {self.bip85.__file__}, not from the tree of the legacy at {embit}")
        self.xpubs = self._app(source)

    @staticmethod
    def _app(source: Path):
        """The module of the app of the xpubs, with what it imports of the device stood in:
        the screen classes and the platform are not needed for `_dump_account`."""
        for name, members in {
            "app": ["BaseApp", "AppError"],
            "gui": [],
            "gui.screens": ["Menu", "DerivationScreen", "NumericScreen", "Alert", "InputScreen", "Prompt"],
            "helpers": ["is_liquid"],
        }.items():
            sys.modules.setdefault(name, types.ModuleType(name))
            for member in members:
                setattr(sys.modules[name], member, type(member, (Exception,), {}) if name == "app" else object)
        package = types.ModuleType("apps.xpubs")
        package.__path__ = [str(source / "apps" / "xpubs")]
        sys.modules["apps.xpubs"] = package
        # the screen of the app is LVGL: stood in, it is not asked anything
        screens = types.ModuleType("apps.xpubs.screens")
        screens.XPubScreen = object
        sys.modules["apps.xpubs.screens"] = screens
        sys.path[:] = [known for known in sys.path if known != str(source)]
        sys.path.insert(0, str(source))
        spec = importlib.util.spec_from_file_location("apps.xpubs.xpubs", source / "apps" / "xpubs" / "xpubs.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules["apps.xpubs.xpubs"] = module
        try:
            spec.loader.exec_module(module)
        except ImportError as error:
            raise FileNotFoundError(f"the app of the xpubs of the legacy does not load under CPython: {error}") from error
        return module.XpubApp

    def keystore(self, words: str):
        """What the legacy's keystore is to the app of the xpubs: the root key, `get_xpub`
        and `fingerprint` (src/keystore/ram.py:67: the fingerprint the root gives its first
        child, which is its own)."""
        root_key = self.bip32.HDKey.from_seed(self.bip39.mnemonic_to_seed(words))
        parse_path = self.bip32.parse_path

        class Keystore:
            root = root_key
            fingerprint = root_key.my_fingerprint

            @staticmethod
            def get_xpub(derivation, *args, **kwargs):
                # as the keystore of the legacy answers (src/keystore/ram.py, `get_xpub`): the
                # public key at the derivation
                return root_key.derive(parse_path(derivation.rstrip("/") or "m")).to_public()

        return Keystore, self

    def wallet_descriptor(self, descriptor: str, name: str) -> tuple[str, bytes]:
        """The file of a wallet: `<name or wallet>.json` with the descriptor of its first
        branch and its checksum, the label, and `branches` where there are more than two
        (src/apps/wallets/wallet.py:75-84, :92). `descriptor` is the text the wallet was
        made of, as `create_default_wallet` builds it (src/apps/wallets/manager.py:753-766)."""
        held = self.Descriptor.from_string(descriptor)
        obj = {"descriptor": self.add_checksum(str(held.branch(0))), "label": name}
        if held.num_branches > 2:
            obj["branches"] = [self.add_checksum(str(held.branch(i))) for i in range(held.num_branches)]
        return f"{name or 'wallet'}.json", json.dumps(obj).encode()

    def default_descriptor(self, words: str, network: str = "regtest") -> str:
        """The descriptor of the wallet `Default` of a key: `wpkh`, BIP-84, the coin of the
        network (src/apps/wallets/manager.py:753-760)."""
        keystore, _ = self.keystore(words)
        net = self.networks[network]
        der = "m/84h/%dh/0h" % net["bip32"]
        xpub = keystore.get_xpub(der)
        return "wpkh([%s%s]%s/{0,1}/*)" % (hexlify(keystore.fingerprint).decode(), der[1:], xpub.to_base58(net["xpub"]))

    def account_file(self, words: str, network: str, account: int, file_format: str) -> tuple[str, bytes]:
        """The file of every key of one account (src/apps/xpubs/xpubs.py:141-161, :208-255):
        its name, and what `_dump_account` of the legacy writes in it. `file_format` is
        `specter-diy` or `ckcc`."""
        keystore, legacy = self.keystore(words)
        app = legacy.xpubs.__new__(legacy.xpubs)
        app.network, app.keystore = network, keystore
        fingerprint = hexlify(keystore.fingerprint).decode()
        extension = "txt" if file_format == app.export_specter_diy else "json"
        import io

        held = io.StringIO()
        app._dump_account(held, file_format, account)
        return "%s-%s-%d-all.%s" % (file_format, fingerprint, account, extension), held.getvalue().encode()

    def accounts_file(self, words: str, network: str, first: int, last: int, file_format: str) -> list[tuple[str, bytes]]:
        """The files of a range of accounts, the smaller first (src/apps/xpubs/xpubs.py:170-171),
        as `export_multiple_accounts_xpubs` writes them (:163-206): one file for them all in
        the format of Specter-DIY, named `<format>-<fingerprint>-<first>-<last>.txt`
        (:176-195); one per account in the format of Cold Card, through `save_all_to_sd`
        (:196-199), each the file `account_file` makes."""
        first, last = min(first, last), max(first, last)
        if file_format != "specter-diy":
            return [self.account_file(words, network, account, file_format) for account in range(first, last + 1)]
        keystore, legacy = self.keystore(words)
        app = legacy.xpubs.__new__(legacy.xpubs)
        app.network, app.keystore = network, keystore
        import io

        held = io.StringIO()
        for account in range(first, last + 1):
            app._dump_account(held, file_format, account)
        return [("%s-%s-%d-%d.txt" % (file_format, hexlify(keystore.fingerprint).decode(), first, last), held.getvalue().encode())]

    def bip85_file(self, words: str, what: str, index: int, words_count: int = 12, bytes_count: int = 32) -> tuple[str, bytes]:
        """A file of the app of BIP-85 (src/apps/bip85.py:118-187): `mnemonic` (of
        `words_count` words), `wif`, `xprv` or `entropy` (of `bytes_count` bytes)."""
        keystore, _ = self.keystore(words)
        fingerprint = hexlify(keystore.fingerprint).decode()
        if what == "mnemonic":
            return "bip85-%s-mnemonic-%d-%d.txt" % (fingerprint, words_count, index), self.bip85.derive_mnemonic(keystore.root, words_count, index).encode()
        if what == "wif":
            return "bip85-%s-wif-%d.txt" % (fingerprint, index), str(self.bip85.derive_wif(keystore.root, index)).encode()
        if what == "xprv":
            return "bip85-%s-xprv-%d.txt" % (fingerprint, index), str(self.bip85.derive_xprv(keystore.root, index)).encode()
        raw = self.bip85.derive_hex(keystore.root, bytes_count, index)
        return "bip85-%s-hex-%d-%d.txt" % (fingerprint, bytes_count, index), hexlify(raw).decode().encode()

    def single_key_file(self, words: str, derivation: str) -> tuple[str, bytes]:
        """The file of one key (src/apps/xpubs/xpubs.py:300-309): the text of the screen of the
        legacy at the click, which is what `save_to_sd` returns (src/apps/xpubs/screens.py:
        56-61): as `XPubScreen.__init__` makes it of what `show_xpub` passes (:19-24), the
        origin and the key in the version SLIP-132 gives the account type, or in the plain
        version where the two are the same (src/apps/xpubs/xpubs.py:284-294)."""
        keystore, _ = self.keystore(words)
        net = self.networks["regtest"]
        derivation = derivation.rstrip("/")
        xpub = keystore.get_xpub(derivation)
        ver = self.bip32.detect_version(derivation, default="xpub", network=net)
        canonical = xpub.to_base58(net["xpub"])
        slip132 = xpub.to_base58(ver)
        message = slip132 if slip132 != canonical else canonical
        fingerprint = hexlify(keystore.fingerprint).decode()
        prefix = "[%s%s]" % (fingerprint, derivation[1:])
        return "%s-%s.txt" % (fingerprint, derivation[2:].replace("/", "-")), (prefix + message).encode()


class CardHost:
    """The host of the card of the legacy, `SDHost` (src/hosts/sd.py), under CPython: the code
    of the firmware as it is, with what it has of the device stood in. The card is a dict of
    the test's (`files`: a name and its bytes), and the frame of the device another; `open`,
    `os` and `platform` are the names of the legacy over them. The GUI keeps what it is asked
    (`menus`, `prompts`) and answers what the test said: `click` is the value of the button the
    user taps on a menu (`None` backs out), `confirm` the answer to a prompt, or the answers in
    order.

    The module is loaded with its import lines left out: `Host`, `HostError` and the two
    functions of `helpers` are stood in after them, so `a2b_base64_stream` is not there and
    neither is the QR of the panel (`_show_qr` ends on its menu of the forms)."""

    def __init__(self, legacy: "Legacy", files: dict[str, bytes] | None = None, fingerprint: str = ""):
        self.card = dict(files or {})
        self.ram: dict[str, bytes] = {}
        self.menus: list[dict] = []
        self.prompts: list[dict] = []
        self.click: str | None = None
        self.confirm: list[bool] | bool = True
        card, ram = self.card, self.ram

        class Card:
            """`os` of the legacy over the card of the test: what `select_file` and
            `reset_and_mount` ask of it (`ilistdir` gives a name, 0x8000 for a file, an inode,
            a size)."""

            @staticmethod
            def ilistdir(path):
                return [(name, 0x8000, 0, len(data)) for name, data in card.items()]

            @staticmethod
            def remove(name):
                (ram if name.startswith("/ram/") else card).pop(name.rsplit("/", 1)[-1], None)

        platform = types.SimpleNamespace(
            sdcard=types.SimpleNamespace(is_present=True, mount=lambda: None, unmount=lambda: None),
            file_exists=lambda name: name.rsplit("/", 1)[-1] in card,
        )

        def opened(path, mode="r", *_args, **_kwargs):
            """A file of the card or of the frame, as the legacy opens it: a file opened to
            write is the card's once it is closed."""
            where = ram if path.startswith("/ram/") else card
            name = path.rsplit("/", 1)[-1]
            if "w" not in mode:
                return io.BytesIO(where.get(name, b""))
            sink = io.BytesIO()
            write, close = sink.write, sink.close

            def put(data, count=-1):
                return write(data if count < 0 else data[:count])

            def shut():
                if not sink.closed:
                    where[name] = sink.getvalue()
                close()

            sink.write, sink.close = put, shut
            return sink

        host = self

        class Gui:
            """The GUI of the legacy as a record: a menu and a prompt are kept, and answered."""

            async def menu(self, buttons, title=None, last=None):
                host.menus.append({"title": title, "buttons": [(value, text) for value, text in buttons], "last": last})
                return host.click

            async def prompt(self, title, message, *_args, **_kwargs):
                host.prompts.append({"title": title, "message": message})
                answers = host.confirm
                return answers.pop(0) if isinstance(answers, list) else answers

        path = legacy.source / "hosts" / "sd.py"
        # the module begins with its imports; what follows them is the class, as it stands
        _, imports, body = path.read_text().partition("from helpers import a2b_base64_stream\n")
        if not imports or "class SDHost" not in body:
            raise FileNotFoundError(f"{path} does not begin as it did: its imports are stood in after them")
        room = {
            "Host": type("Host", (), {}),
            "HostError": type("HostError", (Exception,), {"NAME": "Host error"}),
            "fpath": lambda said: said,
            "hexlify": hexlify,
            "os": Card,
            "platform": platform,
            "open": opened,
        }
        exec(compile(body, str(path), "exec"), room)
        host_class = room["SDHost"]
        # the fields `__init__` gives it (its `Host` is stood in): the frame in `/ram`, the card at `/sd`
        self.host = host_class.__new__(host_class)
        self.host.path, self.host.sdpath = "/ram", "/sd"
        self.host.fram, self.host.f = "/ram/data", None
        self.host.parent = types.SimpleNamespace(fingerprint=bytes.fromhex(fingerprint))
        self.host.manager = types.SimpleNamespace(gui=Gui())

    def select_file(self) -> dict | str:
        """The list the legacy makes of the card (`select_file`, src/hosts/sd.py:71-100): its
        title, its buttons as `(value, text)` (a section has none) and its last one; or, where
        the legacy raises, the message of the error."""
        import asyncio

        self.click = None
        try:
            asyncio.run(self.host.select_file([".psbt", ".txt", ".json"]))
        except Exception as error:  # HostError of the legacy: said by its message alone
            return str(error)
        return self.menus[-1]

    def completed_filename(self, file: str) -> str:
        """The name of the root the legacy writes an answer under (`completed_filename`,
        src/hosts/sd.py:102-111): `file` is a name of the card or its path where the legacy
        mounts it."""
        return self.host.completed_filename(file).rsplit("/", 1)[-1]

    def truncate(self, name: str) -> str:
        """A name of the list as the legacy shows it (`truncate`, src/hosts/sd.py:66-69)."""
        return self.host.truncate(name)

    def request_of(self, file: str) -> bytes:
        """The request the legacy makes of a file of the card (`get_data`, src/hosts/sd.py:
        43-64): the file as the device gets it, `sign ` before a `.psbt` that has it not."""
        import asyncio

        self.click = f"/sd/{file}"
        self.confirm = False
        asyncio.run(self.host.get_data())
        if "data" not in self.ram:
            raise AssertionError(f"the legacy did not take {file}: it asked {self.menus[-1] if self.menus else None}")
        return self.ram["data"]

    def send(self, answer: bytes, confirm: list[bool] | bool = False) -> list[dict]:
        """The legacy saves an answer to the card (`send_data`, src/hosts/sd.py:114-142), after
        `request_of` named the file it answers. Said: the prompts it asked, in order, as
        `(title, message)`. What it writes is in `card`. The answer to the last prompt, whether
        to show the code, ends the run where it is refused: the QR of the panel is not here."""

        import asyncio

        self.prompts, self.confirm = [], confirm
        asyncio.run(self.host.send_data(io.BytesIO(answer), None))
        return [(asked["title"], asked["message"]) for asked in self.prompts]


def files_of(words: str = TEST_WORDS, network: str = "regtest") -> dict[str, bytes]:
    """Every file the legacy writes for `words` on the way of the tests: a dictionary of the
    name and the bytes."""
    legacy = Legacy()
    files: dict[str, bytes] = {}
    name, content = legacy.wallet_descriptor(legacy.default_descriptor(words, network), "Default")
    files[name] = content
    name, content = legacy.account_file(words, network, 0, "specter-diy")
    files[name] = content
    name, content = legacy.account_file(words, network, 0, "ckcc")
    files[name] = content
    for what, index in (("mnemonic", 1), ("wif", 1), ("xprv", 1), ("entropy", 1)):
        name, content = legacy.bip85_file(words, what, index)
        files[name] = content
    name, content = legacy.single_key_file(words, "m/84h/1h/0h")
    files[name] = content
    files[f"{words.split()[0]}.txt"] = words.encode()
    return files


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Write the files the legacy writes for the test mnemonic.")
    ap.add_argument("--out", type=Path, required=True, help="the directory to write them to")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, content in files_of().items():
        (args.out / name).write_bytes(content)
        print(f"{name}\t{len(content)} bytes")
