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
  firmware vendors, which is the draft of BIP-85, not the published one (#171).
- The mnemonic in plaintext: the words.

The tree of the legacy is read where the harness reads its bip39 (`SPECTER_LEGACY_ROOT`,
`/root/src/specter-diy` by default): `f469-disco/libs/common/embit/src` and `src/`. Where it
is not there, `Legacy` cannot be made, and a test that needs it is skipped with that said.
The words are the test mnemonic of the stories, or one a test makes: never a real key.
"""

from __future__ import annotations

import importlib.util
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
        if not (embit / "embit" / "bip85.py").is_file() or not (source / "apps" / "xpubs" / "xpubs.py").is_file():
            raise FileNotFoundError(f"the tree of the legacy is not at {root}: its embit and its apps are needed")
        if str(embit) not in sys.path:
            sys.path.append(str(embit))
        # by name, once the tree is on the path: `embit` is not a package of requirements.txt,
        # it is the tree of the legacy (as the harness takes its bip39)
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

    def single_key_file(self, words: str, derivation: str, shown: str) -> tuple[str, bytes]:
        """The file of one key (src/apps/xpubs/xpubs.py:300-309): `shown` is the text of the
        screen at the click, the key with the version of the network."""
        keystore, _ = self.keystore(words)
        net = self.networks["regtest"]
        xpub = keystore.get_xpub(derivation.rstrip("/"))
        fingerprint = hexlify(keystore.fingerprint).decode()
        return "%s-%s.txt" % (fingerprint, derivation[2:].replace("/", "-")), shown(net["xpub"], xpub).encode()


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
    for what, index in (("mnemonic", 1), ("wif", 1), ("xprv", 1)):
        name, content = legacy.bip85_file(words, what, index)
        files[name] = content
    name, content = legacy.single_key_file(words, "m/84h/1h/0h", lambda version, xpub: xpub.to_base58(version))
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
