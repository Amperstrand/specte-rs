#!/usr/bin/env python3
"""Harvest pass H3: vectors recorded from the running legacy wallet code.

A copy of the legacy's ``test/run_native_tests.py`` that installs a tracing shim before
the tests run. The shim wraps the pure wallet functions behind the ``fingerprint``,
``xpub``, ``addwallet``, ``showaddr`` and ``sign`` commands of the device and records
every call with its arguments and its result or exception class: one vector per distinct
call.

A signing call is ``PSBTView.sign_input``: the keystore root and the private key of a
wallet both end there. Its vector carries the PSBT the view reads, the input, the key
(``key`` is an extended key, ``wif`` a plain private key) and the sighash type asked
for, absent when the device lets the input choose. What the legacy signed (``count``,
``signed``) is expected exactly; its signatures (``signatures`` of the vector) are
compared with the ``verify-signature`` rule only, because the legacy grinds nonces.

The legacy tree is only read (no bytecode files are written there either), and the tests
run from a scratch directory because they write into ``./testdir``. The legacy's own
tests must pass under the shim; otherwise no vector file is written.

How a wallet text was read is part of ``given.wallet``: ``true`` is ``from_descriptor``
of the firmware (comment and blanks ignored, the default derivation added), ``"native"``
is the same call in the legacy's host test setup (no default derivation), absent is
``Descriptor.from_string``. ``given.named`` marks a call through ``Wallet.parse``.

From the worktree root::

    python3 tools/wallet_vectors/record_legacy.py \\
        --testbed /path/to/specter-diy-testbed \\
        --scratch /tmp/opencode/specter-wallet/legacy_run --out vectors/legacy
"""

import argparse
import base64
import hashlib
import inspect
import io
import json
import os
import subprocess
import sys
import unittest
from collections import Counter, OrderedDict
from pathlib import Path

sys.dont_write_bytecode = True  # the legacy tree is only read

REPO = "cryptoadvance/specter-diy"
EMBIT_REPO = "diybitcoinhardware/embit"
HARDENED = 0x80000000
GROUP = [
    ("embit_keys", ("bip39.to_seed", "bip32.derive", "bip32.parse")),
    ("wallets", ("descriptor.parse", "descriptor.derive")),
    ("signing", ("psbt.sign",)),
]
# How a wallet text is read before the descriptor itself is parsed.
STRICT, WALLET, NATIVE = "strict", "wallet", "native"


def git_head(path):
    """The commit of a git checkout, or ``not established`` when it is none."""
    done = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else "not established"


def path_text(path):
    """A derivation path as the device prints it: ``m/84h/0h``."""
    if isinstance(path, str):
        return path.rstrip("/") or "m"
    steps = ["%dh" % (step - HARDENED) if step >= HARDENED else "%d" % step for step in path]
    return "m" + "".join("/" + step for step in steps)


def network_name(networks, network):
    """The name of a network in the legacy table (``main``, ``test``, ...)."""
    for name, candidate in networks.items():
        if candidate is network or candidate == network:
            return name
    return None


def vector(kind, given, outcome, fields, network=None, tags=()):
    """One recorded call as a vector: a rejection when the legacy raised."""
    if outcome[0] == "error":
        expected, compare = {"error": outcome[1]}, ["reject"]
    else:
        expected, compare = fields(outcome[1]), ["exact"]
    return {"kind": kind, "network": network, "given": given, "expected": expected, "compare": compare, "tags": list(tags)}


def reading_flag(given, reading):
    """Tells the harness how the wallet text was read."""
    if reading == NATIVE:
        given["wallet"] = NATIVE
    elif reading == WALLET:
        given["wallet"] = True
    return given


class Recorder:
    """The tracing shim: wraps the functions and keeps one vector per distinct call."""

    def __init__(self, skip_tests):
        self.skip_tests = skip_tests
        self.vectors = OrderedDict()
        self.calls = Counter()
        self.skipped = Counter()
        self.outside = Counter()
        self.plain = {}       # the functions as they were before the shim
        self.wallets = {}     # id(wallet) -> (text, reading)
        self.passwords = {}   # id(keystore) -> password of its mnemonic
        self.test = "no test"
        self.busy = False     # a vector is being written: nested calls are not recorded
        self.reading = STRICT
        self.wallet_reading = WALLET
        self.networks = None
        self.signing = None    # the call of PSBTView.sign_input being recorded
        self.single_cases = []  # calls the legacy signed with a SIGHASH_SINGLE digest Bitcoin does not validate
        self.signing_roots = {}  # xprv of every private root of sign_calls, for completing a transaction
        self.tags = []         # tags of the call being recorded
        self.hdkey = None
        self.privatekey = None

    # ---- plumbing ----

    def wrap(self, owner, name, convert, scope=None):
        """Replaces ``owner.name`` by a function that records every call through ``convert``."""
        raw = inspect.getattr_static(owner, name)
        wrapped = isinstance(raw, (classmethod, staticmethod))
        original = raw.__func__ if wrapped else raw
        self.plain["%s.%s" % (owner.__name__, name)] = original
        recorder = self

        def shim(*args, **kwargs):
            previous = recorder.reading
            if scope is not None:
                recorder.reading = scope
            try:
                try:
                    result = original(*args, **kwargs)
                except Exception as error:
                    recorder.record(name, convert, args, kwargs, ("error", type(error).__name__))
                    raise
                recorder.record(name, convert, args, kwargs, ("ok", result))
                return result
            finally:
                recorder.reading = previous

        setattr(owner, name, type(raw)(shim) if wrapped else shim)

    def record(self, name, convert, args, kwargs, outcome):
        self.calls[name] += 1
        if self.busy or any(part in self.test for part in self.skip_tests):
            return
        self.busy = True
        try:
            made = convert(args, kwargs, outcome)
            made = [] if made is None else [made] if isinstance(made, dict) else made
        except Exception as error:
            self.skipped["%s: %s: %s" % (name, type(error).__name__, error)] += 1
            made = []
        finally:
            self.busy = False
        # Taproot, Liquid and the forms the task does not list are outside the slice: those
        # calls are counted, never recorded.
        made = [item for item in made if self.inside_slice(item)]
        for item in made:
            self.keep(item, name)

    def keep(self, item, name):
        """Keeps a vector unless its call was kept already."""
        key = json.dumps([item["kind"], item["given"], item["expected"]], sort_keys=True)
        if key not in self.vectors:
            item["test"] = self.test
            item["function"] = name
            self.vectors[key] = item

    def inside_slice(self, item):
        descriptor = item["given"].get("descriptor")
        if isinstance(descriptor, str):
            for form in ("tr(", "blinded(", "slip77(", "sh(pkh("):
                if form in descriptor:
                    self.outside["%s descriptor" % form[:-1]] += 1
                    return False
        return True

    def text(self, key):
        return self.plain["HDKey.to_base58"](key)

    @staticmethod
    def side(key):
        return "xprv" if key.is_private else "xpub"

    def key_network(self, key):
        if key is None:
            return None
        version = bytes(key.version)
        for name in ("main", "test"):
            known = [bytes(value) for value in self.networks[name].values() if isinstance(value, (bytes, bytearray))]
            if version in known:
                return name
        return None

    def descriptor_network(self, descriptor):
        if descriptor is None:
            return None
        names = {self.key_network(key.key) for key in descriptor.keys if key.is_extended}
        return names.pop() if len(names) == 1 and None not in names else None

    def origin(self, descriptor):
        """Text and reading of a descriptor, or ``None`` when the shim did not see it parsed."""
        return getattr(descriptor, "_specter_origin", None)

    def wallet_origin(self, wallet):
        return self.wallets.get(id(wallet)) or self.origin(wallet.descriptor) or (str(wallet.descriptor), STRICT)

    # ---- embit: keys ----

    def mnemonic_to_seed(self, args, kwargs, outcome):
        mnemonic = args[0] if args else kwargs.get("mnemonic")
        password = args[1] if len(args) > 1 else kwargs.get("password", "")
        if not isinstance(mnemonic, str) or not isinstance(password, str):
            return None
        given = {"mnemonic": mnemonic}
        if password:
            given["passphrase"] = password
        return vector("bip39.to_seed", given, outcome, lambda seed: {"seed": seed.hex()})

    def from_seed(self, args, kwargs, outcome):
        seed = args[1] if len(args) > 1 else kwargs.get("seed")
        if not isinstance(seed, (bytes, bytearray)):
            return None
        key = outcome[1] if outcome[0] == "ok" else None
        given = {"seed": bytes(seed).hex(), "path": "m"}
        if kwargs.get("version") is not None:
            given["version_prv"] = bytes(kwargs["version"]).hex()
        return vector("bip32.derive", given, outcome, lambda key: {"xprv": self.text(key)}, self.key_network(key))

    def from_base58(self, args, kwargs, outcome):
        text = args[1] if len(args) > 1 else kwargs.get("s")
        if not isinstance(text, str):
            return None
        key = outcome[1] if outcome[0] == "ok" else None

        def facts(key):
            return {
                "key": self.text(key),
                "is_private": key.is_private,
                "depth": key.depth,
                "child_number": key.child_number,
                "parent_fingerprint": key.fingerprint.hex(),
                "my_fingerprint": key.my_fingerprint.hex(),
            }

        return vector("bip32.parse", {"key": text}, outcome, facts, self.key_network(key))

    def derive(self, args, kwargs, outcome):
        key, path = args[0], args[1]
        if not isinstance(path, (str, list)):
            return None
        child = outcome[1] if outcome[0] == "ok" else None
        given = {"key": self.text(key), "path": path_text(path)}
        return vector("bip32.derive", given, outcome, lambda child: {self.side(child): self.text(child)}, self.key_network(child))

    def to_base58(self, args, kwargs, outcome):
        key = args[0]
        version = args[1] if len(args) > 1 else kwargs.get("version")
        if version is None or bytes(version) == bytes(key.version):
            return None
        given = {"key": self.text(key), "version_prv" if key.is_private else "version_pub": bytes(version).hex()}
        return vector("bip32.derive", given, outcome, lambda text: {self.side(key): text}, self.key_network(key))

    def parse_path(self, args, kwargs, outcome):
        path = args[0]
        if not isinstance(path, str):
            return None
        return vector("bip32.parse", {"path": path}, outcome, lambda steps: {"indexes": list(steps)})

    # ---- embit and apps.wallets: descriptors ----

    def descriptor_facts(self, descriptor):
        return {
            "descriptor": str(descriptor),
            "num_branches": descriptor.num_branches,
            "is_multisig": descriptor.is_basic_multisig,
            "sorted": descriptor.is_sorted,
            "threshold": descriptor.miniscript.args[0].num if descriptor.is_basic_multisig else None,
            "has_private_keys": any(key.is_private for key in descriptor.keys),
        }

    def wallet_facts(self, wallet):
        # The legacy property `Wallet.fingerprint` raises (it hashes a string), so it is not a fact to record.
        facts = {"name": wallet.name}
        facts.update(self.descriptor_facts(wallet.descriptor))
        return facts

    def from_string(self, args, kwargs, outcome):
        text = args[1] if len(args) > 1 else kwargs.get("desc")
        if not isinstance(text, str):
            return None
        descriptor = outcome[1] if outcome[0] == "ok" else None
        if descriptor is not None:
            descriptor._specter_origin = (text, self.reading)
        given = reading_flag({"descriptor": text}, self.reading)
        return vector("descriptor.parse", given, outcome, self.descriptor_facts, self.descriptor_network(descriptor))

    def from_descriptor(self, args, kwargs, outcome):
        text = args[1] if len(args) > 1 else kwargs.get("desc")
        if not isinstance(text, str):
            return None
        made = [vector("descriptor.parse", reading_flag({"descriptor": text, "named": True}, self.reading), outcome, self.wallet_facts)]
        firmware = getattr(args[0], "_native_original_from_descriptor", None)
        if self.reading == NATIVE and firmware is not None:
            # The same call in the firmware (the host test setup replaced it): an extra
            # call of the legacy, recorded apart.
            try:
                wallet = firmware(text, None)
            except Exception as error:
                firmware_outcome = ("error", type(error).__name__)
            else:
                firmware_outcome = ("ok", wallet)
            made.append(
                vector(
                    "descriptor.parse",
                    {"descriptor": text, "wallet": True, "named": True},
                    firmware_outcome,
                    self.wallet_facts,
                    tags=["extra call of the firmware from_descriptor"],
                )
            )
        return made

    def wallet_init(self, args, kwargs, outcome):
        wallet, descriptor = args[0], args[1]
        self.wallets[id(wallet)] = getattr(descriptor, "_specter_origin", (str(descriptor), STRICT))

    def wallet_parse(self, args, kwargs, outcome):
        text = args[1] if len(args) > 1 else kwargs.get("desc")
        if not isinstance(text, str):
            return None
        given = reading_flag({"descriptor": text, "named": True}, self.wallet_reading)
        return vector("descriptor.parse", given, outcome, self.wallet_facts)

    def derived_facts(self, derived):
        def show(script):
            return None if script is None else script.data.hex()

        return {
            "descriptor": str(derived),
            "script_pubkey": derived.script_pubkey().data.hex(),
            "witness_script": show(derived.witness_script()),
            "redeem_script": show(derived.redeem_script()),
        }

    def descriptor_derive(self, args, kwargs, outcome):
        descriptor = args[0]
        index = args[1] if len(args) > 1 else kwargs.get("idx")
        branch = args[2] if len(args) > 2 else kwargs.get("branch_index")
        origin = self.origin(descriptor)
        if origin is None or not isinstance(index, int) or (branch is not None and not isinstance(branch, int)):
            return None
        given = reading_flag({"descriptor": origin[0], "index": index, "branch": 0 if branch is None else branch}, origin[1])
        return vector("descriptor.derive", given, outcome, self.derived_facts)

    def check_derivation(self, args, kwargs, outcome):
        descriptor, claim = args[0], args[1]
        origin = self.origin(descriptor)
        fingerprint, derivation = getattr(claim, "fingerprint", None), getattr(claim, "derivation", None)
        if origin is None or not isinstance(fingerprint, (bytes, bytearray)) or not isinstance(derivation, list):
            return None
        given = reading_flag(
            {"descriptor": origin[0], "derivation": {"fingerprint": bytes(fingerprint).hex(), "path": path_text(derivation)}},
            origin[1],
        )

        def found(pair):
            answer = {"found": pair is not None}
            if pair is not None:
                answer.update({"index": pair[0], "branch": pair[1]})
            return answer

        return vector("descriptor.derive", given, outcome, found)

    def get_address(self, args, kwargs, outcome):
        wallet = args[0]
        index = args[1] if len(args) > 1 else kwargs.get("idx")
        branch = args[3] if len(args) > 3 else kwargs.get("branch_index", 0)
        network = network_name(self.networks, args[2] if len(args) > 2 else kwargs.get("network"))
        if network is None or not isinstance(index, int) or not isinstance(branch, int):
            return None
        text, reading = self.wallet_origin(wallet)
        given = reading_flag({"descriptor": text, "index": index, "branch": branch}, reading)
        return vector("descriptor.derive", given, outcome, lambda result: str(result[0]), network)

    def check_network(self, args, kwargs, outcome):
        wallet = args[0]
        network = network_name(self.networks, args[1] if len(args) > 1 else kwargs.get("network"))
        if network is None:
            return None
        text, reading = self.wallet_origin(wallet)
        given = reading_flag({"descriptor": text, "network": network}, reading)
        return vector("descriptor.parse", given, outcome, lambda checked: {"network_ok": bool(checked)}, network)

    def get_key_dicts(self, args, kwargs, outcome):
        wallet = args[0]
        network = network_name(self.networks, args[1] if len(args) > 1 else kwargs.get("network"))
        if network is None:
            return None
        text, reading = self.wallet_origin(wallet)
        given = reading_flag({"descriptor": text, "network": network, "key_dicts": True}, reading)

        def shown(keys):
            return {"keys": [{"pubkey": str(key["key"]), "canonical": key["canonical"], "slip132": key["slip132"]} for key in keys]}

        return vector("descriptor.parse", given, outcome, shown, network)

    # ---- keystore: the fingerprint and xpub commands ----

    def set_mnemonic(self, args, kwargs, outcome):
        keystore = args[0]
        mnemonic = args[1] if len(args) > 1 else kwargs.get("mnemonic")
        password = args[2] if len(args) > 2 else kwargs.get("password", "")
        if outcome[0] == "ok":
            mnemonic, self.passwords[id(keystore)] = keystore.mnemonic, password
        if not isinstance(mnemonic, str) or not isinstance(password, str):
            return None
        given = {"mnemonic": mnemonic, "path": "m", "fingerprint": "legacy"}
        if password:
            given["passphrase"] = password

        def facts(_):
            return {"fingerprint": keystore.fingerprint.hex(), "xprv": self.text(keystore.root)}

        return vector("bip32.derive", given, outcome, facts)

    def get_xpub(self, args, kwargs, outcome):
        keystore, path = args[0], args[1]
        if not isinstance(path, (str, list)):
            return None
        given = {"mnemonic": keystore.mnemonic, "path": path_text(path)}
        password = self.passwords.get(id(keystore), "")
        if password:
            given["passphrase"] = password
        return vector("bip32.derive", given, outcome, lambda key: {"xpub": self.text(key)})

    # ---- psbtview: the sign command ----

    @staticmethod
    def view_bytes(view):
        """The PSBT a view reads, from its offset to the end of its stream."""
        stream, offset = view.stream, view.offset or 0
        if hasattr(stream, "getvalue"):
            return bytes(stream.getvalue()[offset:])
        if hasattr(stream, "seek") and hasattr(stream, "read"):
            back = stream.tell()
            try:
                stream.seek(offset)
                return stream.read()
            finally:
                stream.seek(back)
        return None

    @staticmethod
    def scope_facts(scope):
        """What decides a signature on one input scope."""
        utxo = scope.utxo
        return (
            sorted((pub.sec(), der.fingerprint, tuple(der.derivation)) for pub, der in scope.bip32_derivations.items()),
            scope.sighash_type,
            None if scope.witness_script is None else scope.witness_script.data,
            None if scope.redeem_script is None else scope.redeem_script.data,
            None if utxo is None else (utxo.value, utxo.script_pubkey.data),
        )

    def key_given(self, root):
        """The signing key the way the harness hands it to the crate."""
        if isinstance(root, self.hdkey):
            return {"key": self.text(root)}
        if isinstance(root, self.privatekey):
            return {"wif": root.wif()}
        return None

    def before_signing(self, view, index, root, sighash, extra):
        """What a call of ``PSBTView.sign_input`` gets, or ``None`` when it is not recorded."""
        self.calls["PSBTView.sign_input"] += 1
        if not 0 <= index < view.num_inputs:
            self.skipped["PSBTView.sign_input: input index out of range"] += 1
            return None
        read = self.plain["PSBTView.input"]
        scope = read(view, index)
        if extra is not None:
            merged = read(view, index)
            merged.update(extra)
            if self.scope_facts(merged) != self.scope_facts(scope):
                self.skipped["PSBTView.sign_input: extra scope data changes the input"] += 1
                return None
            scope = merged
        utxo = scope.utxo
        if utxo is not None and utxo.script_pubkey.script_type() == "p2tr":
            self.outside["taproot input"] += 1
        elif scope.taproot_bip32_derivations:
            self.outside["input with taproot key paths"] += 1
        elif scope.partial_sigs:
            self.skipped["PSBTView.sign_input: the input carries signatures already"] += 1
        elif sighash == 0x80 or scope.sighash_type == 0x80:
            # The legacy signs with this byte (DEFAULT with ANYONECANPAY); the crate has no such type.
            self.outside["sighash type 0x80"] += 1
        elif sighash is not None and not (isinstance(sighash, int) and 0 <= sighash <= 0xFF):
            self.outside["sighash number %r" % (sighash,)] += 1
        else:
            key = self.key_given(root)
            if key is None:
                self.skipped["PSBTView.sign_input: root of type %s" % type(root).__name__] += 1
            else:
                raw = self.view_bytes(view)
                if raw is None:
                    self.skipped["PSBTView.sign_input: stream that cannot be read back"] += 1
                else:
                    given = {"psbt_base64": base64.b64encode(raw).decode(), "input": index, "keys": [key]}
                    if sighash is not None:
                        given["sighash"] = sighash
                    return {"given": given, "deviation": self.single_deviation(view, scope, index, sighash)}
        return None

    @staticmethod
    def single_deviation(view, scope, index, sighash):
        """The bucket a SIGHASH_SINGLE call goes to when the legacy signs a digest that is
        not the one Bitcoin validates, or ``None`` (the sighash choice of
        ``PSBTView.sign_input``). An input without an output of its index: the legacy
        signs the zero hash (segwit) or ``00..01`` (non-segwit). An input with one, on a
        non-segwit script: the legacy serializes the other outputs with the value
        ``0xFFFFFFFF``, Bitcoin's validation with ``-1``."""
        segwit = (
            scope.witness_script
            or scope.witness_utxo
            or scope.redeem_script is not None and scope.redeem_script.script_type() in ("p2wpkh", "p2wsh")
            or scope.utxo is not None and scope.utxo.script_pubkey.script_type() in ("p2wpkh", "p2wsh")
        )
        required = None if sighash is None else sighash or 1
        found = scope.sighash_type if scope.sighash_type is not None else required or 0
        if found & 3 != 3 or (required is not None and found != required):
            return None
        if index >= view.num_outputs:
            return "SIGHASH_SINGLE without an output"
        # input 0 has no other output to serialize, so the digests agree there
        return None if segwit or index == 0 else "SIGHASH_SINGLE on a non-segwit input"

    def recorded_signing(self, before, outcome):
        """Writes the vector of a call ``before_signing`` accepted."""
        if before is None or any(part in self.test for part in self.skip_tests):
            return
        given = before["given"]
        index = given["input"]
        if outcome[0] == "ok":
            scope = self.signing.get("scope")
            if scope is None:
                self.skipped["PSBTView.sign_input: no input scope seen"] += 1
                return
            if outcome[1] and before["deviation"] is not None:
                # the legacy signed a digest that is not the one Bitcoin validates: counted, see README;
                # the call itself is kept apart (never a vector) for the Bitcoin Core check of the ledger
                self.outside[before["deviation"]] += 1
                self.single_cases.append(
                    {
                        "reason": before["deviation"],
                        "tags": list(self.tags),
                        "given": given,
                        "signatures": [
                            {"input": index, "pubkey": pub.sec().hex(), "signature": sig.hex()}
                            for pub, sig in sorted(scope.partial_sigs.items(), key=lambda item: item[0].sec().hex())
                        ],
                    }
                )
                return
            sigs = sorted(scope.partial_sigs.items(), key=lambda item: item[0].sec().hex())
            expected = {"count": outcome[1], "signed": [[index, pub.sec().hex(), sig[-1]] for pub, sig in sigs]}
            item = {"kind": "psbt.sign", "network": None, "given": given, "expected": expected, "compare": ["exact", "verify-signature"]}
            item["tags"] = list(self.tags)
            item["signatures"] = [
                {"input": index, "pubkey": pub.sec().hex(), "sighash_type": sig[-1], "signature": sig.hex()} for pub, sig in sigs
            ]
        else:
            item = vector("psbt.sign", given, outcome, None, tags=self.tags)
        self.keep(item, "PSBTView.sign_input")

    def wrap_sign_input(self, owner, name):
        """Replaces ``PSBTView.sign_input``, the function behind the ``sign`` command."""
        original = inspect.getattr_static(owner, name)
        self.plain["%s.%s" % (owner.__name__, name)] = original
        recorder = self

        def shim(view, index, root, sig_stream, *args, **kwargs):
            sighash = args[0] if args else kwargs.get("sighash", 0)
            extra = args[1] if len(args) > 1 else kwargs.get("extra_scope_data")
            before = None
            if recorder.signing is None:
                try:
                    before = recorder.before_signing(view, index, root, sighash, extra)
                except Exception as error:
                    recorder.skipped["PSBTView.sign_input: %s: %s" % (type(error).__name__, error)] += 1
            recorder.signing = before
            try:
                try:
                    result = original(view, index, root, sig_stream, *args, **kwargs)
                except Exception as error:
                    recorder.recorded_signing(before, ("error", type(error).__name__))
                    raise
                recorder.recorded_signing(before, ("ok", result))
                return result
            finally:
                recorder.signing = None

        setattr(owner, name, shim)

    def wrap_scope(self, owner, name):
        """Replaces ``PSBTView.input``: the scope ``sign_input`` works on is the one it changes."""
        original = inspect.getattr_static(owner, name)
        self.plain["%s.%s" % (owner.__name__, name)] = original
        recorder = self

        def shim(*args, **kwargs):
            scope = original(*args, **kwargs)
            if recorder.signing is not None:
                recorder.signing["scope"] = scope
            return scope

        setattr(owner, name, shim)

    # ---- what gets wrapped ----

    def install(self):
        import embit.bip32
        import embit.bip39
        from apps.wallets import wallet
        from embit.descriptor import descriptor
        from embit.networks import NETWORKS
        from keystore import ram

        self.networks = NETWORKS
        hdkey, legacy, legacy_wallet = embit.bip32.HDKey, descriptor.Descriptor, wallet.Wallet
        self.legacy = {"Descriptor": legacy, "Wallet": legacy_wallet}
        self.wallet_reading = NATIVE if hasattr(legacy_wallet, "_native_original_from_descriptor") else WALLET
        self.wrap(embit.bip39, "mnemonic_to_seed", self.mnemonic_to_seed)
        self.wrap(hdkey, "from_seed", self.from_seed)
        self.wrap(hdkey, "from_base58", self.from_base58)
        self.wrap(hdkey, "derive", self.derive)
        self.wrap(hdkey, "to_base58", self.to_base58)
        self.wrap(embit.bip32, "parse_path", self.parse_path)
        self.wrap(legacy, "from_string", self.from_string)
        self.wrap(legacy, "derive", self.descriptor_derive)
        self.wrap(legacy, "check_derivation", self.check_derivation)
        self.wrap(legacy_wallet, "__init__", self.wallet_init)
        self.wrap(legacy_wallet, "from_descriptor", self.from_descriptor, scope=self.wallet_reading)
        self.wrap(legacy_wallet, "parse", self.wallet_parse)
        self.wrap(legacy_wallet, "get_address", self.get_address)
        self.wrap(legacy_wallet, "check_network", self.check_network)
        self.wrap(legacy_wallet, "get_key_dicts", self.get_key_dicts)
        self.wrap(ram.RAMKeyStore, "set_mnemonic", self.set_mnemonic)
        self.wrap(ram.RAMKeyStore, "get_xpub", self.get_xpub)
        import embit.ec
        from embit.psbtview import PSBTView

        self.hdkey, self.privatekey = embit.bip32.HDKey, embit.ec.PrivateKey
        self.wrap_scope(PSBTView, "input")
        self.wrap_sign_input(PSBTView, "sign_input")


class Result(unittest.TextTestResult):
    """Names the test whose run made a call."""
    recorder = None

    def startTest(self, test):
        Result.recorder.test = test.id()
        super().startTest(test)


EXTRA = "extra call: "


def test_path(test, modules):
    """Where the test that made a call lives: ``test/tests_native/test_x.py::Class.test_y``;
    an extra call names the legacy function it made."""
    if test.startswith(EXTRA):
        return test[len(EXTRA) :]
    parts = test.split(".")
    if len(parts) < 2:
        return "test/" + modules[0]
    return "test/%s/%s.py::%s" % (parts[0], parts[1], ".".join(parts[2:]))


def extra_calls(recorder):
    """Calls no legacy test makes, on texts written here (H4 of the research note): the
    forms, networks and mistakes the tests never reach. Every answer comes from the
    legacy, like for any other call."""
    import embit
    from binascii import unhexlify

    from embit.descriptor.arguments import KeyOrigin

    legacy, legacy_wallet = recorder.legacy["Descriptor"], recorder.legacy["Wallet"]
    networks, bip32, bip39, ec = recorder.networks, embit.bip32, embit.bip39, embit.ec
    hard = HARDENED
    root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed("ability " * 11 + "acid", ""))
    first = root.derive([84 | hard, 1 | hard, 0 | hard])
    second = root.derive([48 | hard, 1 | hard, 0 | hard, 2 | hard])
    child = first.derive([0])
    fingerprint = root.child(0).fingerprint.hex()
    xpub, xpub2, xprv = first.to_public().to_base58(), second.to_public().to_base58(), first.to_base58()
    tpub = first.to_public().to_base58(networks["test"]["xpub"])
    zpub = first.to_public().to_base58(networks["main"]["zpub"])
    a = "[%s/84h/1h/0h]%s" % (fingerprint, xpub)
    b = "[%s/48h/1h/0h/2h]%s" % (fingerprint, xpub2)
    p = "[%s/84h/1h/0h]%s" % (fingerprint, xprv)
    pub, wif, nums = child.to_public().key.sec().hex(), child.key.wif(), ec.NUMS_PUBKEY.sec().hex()
    texts = [
        # one key, read every way the device reads it
        "wpkh(%s/<0;1>/*)" % a,
        "wpkh(%s/{0,1}/*)" % a,
        "wpkh([%s/84'/1'/0']%s/<0;1>/*)" % (fingerprint, xpub),
        "wpkh([%s/84H/1H/0H]%s/<0;1>/*)" % (fingerprint, xpub),
        "wpkh(%s/<0>/*)" % a,
        "wpkh(%s/{0}/*)" % a,
        "wpkh(%s)" % a,
        "wpkh(%s/0/5)" % a,
        "wpkh(%s/<1;0>/*)" % a,
        "wpkh(%s/<0;1;2>/*)" % a,
        "wpkh(%s/<2;0;1>/*)" % a,
        "wpkh(%s/<0;1>/*)" % xpub,
        "wpkh([%s/84h/1h/0h]%s/<0;1>/*)" % (fingerprint, tpub),
        "wpkh([%s/84h/1h/0h]%s/<0;1>/*)" % (fingerprint, zpub),
        "wpkh(%s/<0;1>/*)" % p,
        "wpkh(%s/0h/*)" % p,
        "wpkh(%s/<0h;1h>/*)" % p,
        "wpkh(%s/0/*)" % pub,
        "wpkh(%s)" % pub,
        "wpkh(%s)" % wif,
        "wpkh(%s)" % nums,
        # the checksum comment and what follows the text
        "wpkh(%s/<0;1>/*)#abc" % a,
        "wpkh(%s/<0;1>/*) #abc" % a,
        "wpkh(%s/<0;1>/*)xyz" % a,
        "wpkh(%s/<0;1>/*" % a,
        "wpkh(%s/<0;1>/*))" % a,
        "wpkh(%s/)" % a,
        "wpkh(%s//*)" % a,
        # derivations the legacy refuses
        "wpkh(%s/0h/*)" % a,
        "wpkh(%s/2147483648/*)" % a,
        "wpkh(%s/-1/*)" % a,
        "wpkh(%s/*/*)" % a,
        "wpkh(%s/<0;1>/<0;1>/*)" % a,
        "wpkh(%s/<0;<1;2>>/*)" % a,
        "wpkh(%s/<0;1/*)" % a,
        "wpkh(%s/{0;1/*)" % a,
        "wpkh(%s/abc/*)" % a,
        "wpkh(%s/0/*)" % pub,
        # origins and keys
        "wpkh([%s/84h]%s)" % (fingerprint, xpub),
        "wpkh([%s]%s)" % (fingerprint, xpub),
        "wpkh([%s/84h/1h/0h]%s)" % (fingerprint.upper(), xpub),
        "wpkh([%s/84h/1h/0h]%s)" % (fingerprint, xpub.lower()),
        "wpkh([%s/84h/1h/0h%s)" % (fingerprint, xpub),
        "wpkh(%s)" % xpub.lower(),
        "wpkh()",
        "wpkh",
        "wpkh(%s,%s)" % (a, a),
        # the other forms, and forms that are none of them
        "sh(wpkh(%s/<0;1>/*))" % a,
        "pkh(%s/<0;1>/*)" % a,
        "pkh(%s)" % pub,
        "sh(wpkh(%s))" % wif,
        "wsh(multi(2,%s/<0;1>/*,%s/<0;1>/*))" % (a, b),
        "wsh(sortedmulti(2,%s/<0;1>/*,%s/<0;1>/*))" % (b, a),
        "wsh(multi(2,%s/<1;0>/*,%s/<0;1>/*))" % (b, a),
        "wsh(multi(2,%s/<0;1>/*,%s/0h/*))" % (a, b),
        "wsh(multi(2,%s/<0;1>/*,02))" % a,
        "wsh(multi(2,%s,%s))" % (a, b),
        "wsh(multi(1,%s/<0>/*,%s))" % (a, b),
        "sh(multi(1,%s,%s))" % (a, b),
        "sh(sortedmulti(1,%s,%s))" % (a, b),
        "sh(wsh(multi(2,%s/<0;1>/*,%s/<0;1>/*)))" % (a, b),
        "sh(wsh(sortedmulti(2,%s/<0;1>/*,%s/<0;1>/*)))" % (a, b),
        "sh(multi(2,%s/*,%s/*))" % (a, b),
        "wsh(multi(0,%s,%s))" % (a, b),
        "wsh(multi(3,%s,%s))" % (a, b),
        "wsh(multi(x,%s,%s))" % (a, b),
        "wsh(multi(,%s,%s))" % (a, b),
        "wsh(multi(2,%s))" % a,
        "wsh(multi(2,%s,%s,%s))" % (a, b, a),
        "wsh(multi(2,%s,%s))xyz" % (a, b),
        "sortedmulti(2,%s,%s)" % (a, b),
        "multi(2,%s,%s)" % (a, b),
        "wsh(multi(2,%s,%s)" % (a, b),
        "wsh(multi(2, %s, %s))" % (a, b),
        "sh(%s)" % a,
        "wsh(%s)" % a,
        "sh(pkh(%s))" % a,
        "foo(%s)" % a,
        "pk(%s)" % a,
        "",
    ]

    def attempt(function, *args):
        try:
            return function(*args)
        except Exception:
            return None

    def claim(whose, path):
        return KeyOrigin(unhexlify(whose), bip32.parse_path(path))

    claims = [
        claim(fingerprint, "m/84h/1h/0h/0/7"),
        claim(fingerprint, "m/84h/1h/0h/1/7"),
        claim(fingerprint, "m/84h/1h/0h/5/7"),
        claim(fingerprint, "m/84h/1h/0h/0"),
        claim(fingerprint, "m/84h/1h/0h/0/7/0"),
        claim(fingerprint, "m/0/7"),
        claim(fingerprint, "m/84h/1h/0h/1/2147483648"),
        claim("00000000", "m/84h/1h/0h/0/7"),
        claim(first.my_fingerprint.hex(), "m/0/7"),
        claim(first.my_fingerprint.hex(), "m/1/7"),
        claim(first.my_fingerprint.hex(), "m/0"),
    ]
    readings = [
        ("embit/src/embit/descriptor/descriptor.py::Descriptor.from_string", legacy.from_string, lambda text: (text,)),
        ("src/apps/wallets/wallet.py::Wallet.from_descriptor", legacy_wallet.from_descriptor, lambda text: (text, None)),
        ("src/apps/wallets/wallet.py::Wallet.parse", legacy_wallet.parse, lambda text: ("Default&" + text,)),
    ]
    for text in texts:
        for where, function, arguments in readings:
            recorder.test = EXTRA + where
            result = attempt(function, *arguments(text))
            if result is None:
                continue
            if where.endswith("Descriptor.from_string"):
                attempt(result.derive, 0, 0)
                attempt(result.derive, 7, 1)
                for item in claims:
                    result.check_derivation(item)
            elif where.endswith("Wallet.from_descriptor"):
                for network in networks:
                    result.check_network(networks[network])
                    result.get_key_dicts(network)
                for network in ("main", "test"):
                    for index, branch in ((0, 0), (5, 1), (2147483647, 0)):
                        attempt(result.get_address, index, network, branch)
                for network in ("signet", "regtest"):
                    attempt(result.get_address, 0, network, 0)
    for name in ("", "a&b", "&"):
        recorder.test = EXTRA + "src/apps/wallets/wallet.py::Wallet.parse"
        attempt(legacy_wallet.parse, name + "&wpkh(%s/<0;1>/*)" % a)


def sign_calls(recorder):
    """Calls no legacy test makes, on PSBTs built here (H4 of the research note): every form
    of the slice signs through both paths of the device, the keystore root and the private
    key of a wallet, with every sighash type the device accepts. Every answer comes from
    the legacy, like for any other call."""
    import hashlib
    import io

    import embit
    from embit import bip32, bip39, ec, script
    from embit.psbt import PSBT, DerivationPath
    from embit.psbtview import PSBTView
    from embit.transaction import Transaction, TransactionInput, TransactionOutput

    hard = HARDENED
    VALUE, FEE = 100000, 2000
    SIGHASHES = [(0, "DEFAULT"), (1, "ALL"), (2, "NONE"), (3, "SINGLE"), (0x81, "ALL|ANYONECANPAY"), (0x82, "NONE|ANYONECANPAY"), (0x83, "SINGLE|ANYONECANPAY")]
    accounts = {"pkh": [44 | hard, 1 | hard, 0 | hard], "wpkh": [84 | hard, 1 | hard, 0 | hard], "sh(wpkh)": [49 | hard, 1 | hard, 0 | hard]}
    multisig = [48 | hard, 1 | hard, 0 | hard, 2 | hard]
    forms = ["pkh", "wpkh", "sh(wpkh)", "wsh(multi)", "sh(multi)", "sh(wsh(multi))", "wsh(sortedmulti)", "sh(sortedmulti)", "sh(wsh(sortedmulti))"]
    legacy_wallet = recorder.legacy["Wallet"]

    def seed(label):
        return hashlib.sha256(b"specte-wallet psbt vectors: " + label).digest()

    def name_of(number):
        if number is None:
            return "own type"
        return dict(SIGHASHES).get(number, "0x%02x" % number)

    def key(node, path, private):
        account = node.derive(path)
        text = account.to_base58() if private else account.to_public().to_base58()
        return "[%s%s]%s/<0;1>/*" % (node.child(0).fingerprint.hex(), path_text(path)[1:], text)

    def text(form, keys):
        if form in accounts:
            return "sh(wpkh(%s))" % keys[0] if form == "sh(wpkh)" else "%s(%s)" % (form, keys[0])
        opening = form[: form.rindex("(") + 1]
        return opening + "%s(2,%s)" % ("sortedmulti" if "sortedmulti" in form else "multi", ",".join(keys)) + ")" * opening.count("(")

    def own_keys(form):
        path = accounts.get(form, multisig)
        return [key(root, path, True), key(cosigner, path, False), key(outsider, path, False)]

    def foreign_keys(form):
        path = accounts.get(form, multisig)
        return [key(cosigner, path, False), key(outsider, path, False), key(outsider, [48 | hard, 0 | hard, 0 | hard, 2 | hard], False)]

    def build(claims, utxo="witness", sighash_type=None, outputs=2):
        """An unsigned PSBT spending what ``claims`` names, (descriptor, index, branch)
        triples, each input carrying the scripts and key paths a coordinator attaches."""
        vins, total = [], 0
        for owner, index, branch in claims:
            spent = owner.derive(index, branch).script_pubkey()
            if utxo == "witness":
                txid = hashlib.sha256(b"specte-wallet psbt vectors" + spent.data + bytes([index])).digest()
            else:
                funding = Transaction(vin=[TransactionInput(b"\x00" * 32, 0xFFFFFFFF)], vout=[TransactionOutput(VALUE, spent)])
                txid = funding.txid()  # embit keeps a txid in display order and reverses it on the wire
            vins.append(TransactionInput(txid, 0))
            total += VALUE
        psbt = PSBT(
            Transaction(vin=vins, vout=[TransactionOutput((total - FEE) // outputs, script.p2wpkh(ec.NUMS_PUBKEY)) for _ in range(outputs)])
        )
        for scope, (owner, index, branch) in zip(psbt.inputs, claims):
            derived = owner.derive(index, branch)
            spent = TransactionOutput(VALUE, derived.script_pubkey())
            if utxo != "witness":
                scope.non_witness_utxo = Transaction(vin=[TransactionInput(b"\x00" * 32, 0xFFFFFFFF)], vout=[spent])
            if utxo != "non_witness":
                scope.witness_utxo = spent
            if derived.witness_script() is not None:
                scope.witness_script = derived.witness_script()
            if derived.redeem_script() is not None:
                scope.redeem_script = derived.redeem_script()
            for item in derived.keys:
                if item.origin is not None:
                    scope.bip32_derivations[item.get_public_key()] = DerivationPath(item.origin.fingerprint, list(item.origin.derivation))
            if sighash_type is not None:
                scope.sighash_type = sighash_type
        return psbt

    where = EXTRA + "embit/src/embit/psbtview.py::PSBTView.sign_input"

    def calls(psbt, signer, sighash, tags):
        """One call per input, as the device makes them once the user confirmed: the wallet
        gets the input scope of the view, as the wallet manager hands it over."""
        for index in range(len(psbt.inputs)):
            view = PSBTView.view(io.BytesIO(psbt.serialize()))
            recorder.test, recorder.tags = where, tags + ["asked %s" % name_of(sighash)]
            kind, who = signer
            try:
                if kind == "wallet":
                    who.sign_input(view, index, io.BytesIO(), sighash, view.input(index))
                else:
                    view.sign_input(index, who, io.BytesIO(), sighash)
            except Exception:
                pass

    root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed("ability " * 11 + "acid", ""))
    cosigner = bip32.HDKey.from_seed(seed(b"second key"))
    outsider = bip32.HDKey.from_seed(seed(b"key of someone else"))
    recorder.signing_roots = {name: node.to_base58() for name, node in (("root", root), ("cosigner", cosigner), ("outsider", outsider))}
    own, foreign = {}, {}
    for form in forms:
        recorder.test = EXTRA + "src/apps/wallets/wallet.py::Wallet.from_descriptor"
        own[form] = legacy_wallet.from_descriptor(text(form, own_keys(form)), None)
        recorder.test = EXTRA + "embit/src/embit/descriptor/descriptor.py::Descriptor.from_string"
        foreign[form] = recorder.legacy["Descriptor"].from_string(text(form, foreign_keys(form)))

    default_utxo = {form: ("non_witness" if form in ("pkh", "sh(multi)", "sh(sortedmulti)") else "witness") for form in forms}
    for form in forms:
        descriptor = own[form].descriptor
        spending = [(descriptor, 0, 0), (descriptor, 1, 1), (foreign[form], 7, 0)]
        for number in (None, 2, 0x82):
            # the keystore root signs every input it has a key path for
            psbt = build(spending, default_utxo[form], number)
            for asked in (None, 1):
                calls(psbt, ("root", root), asked, [form, "keystore", "input sighash %s" % name_of(number)])
        for number in (None, 1, 2, 3, 0x81, 0x82, 0x83):
            # the wallet signs with the private key its descriptor derives for the input
            psbt = build(spending, default_utxo[form], number)
            calls(psbt, ("wallet", own[form]), None, [form, "wallet", "input sighash %s" % name_of(number)])
        if default_utxo[form] == "witness":
            psbt = build(spending, "both", None)
            calls(psbt, ("root", root), None, [form, "keystore", "witness and non-witness utxo"])
    for form in ("pkh", "wpkh"):
        # every input sighash type against every sighash type asked for
        for number in (None,) + tuple(number for number, _ in SIGHASHES):
            psbt = build([(own[form].descriptor, 0, 0)], default_utxo[form], number)
            for asked in (None, 0, 1, 2, 3, 0x81, 0x82, 0x83, 5, 0xFF):
                calls(psbt, ("root", root), asked, [form, "keystore", "sighash matrix"])
    for form in ("pkh", "wpkh", "sh(wpkh)"):
        # SIGHASH_SINGLE on an input without an output of the same index
        psbt = build([(own[form].descriptor, 0, 0), (own[form].descriptor, 1, 1)], default_utxo[form], 3, outputs=1)
        calls(psbt, ("root", root), None, [form, "keystore", "SIGHASH_SINGLE without an output"])
    for form in ("pkh", "wpkh", "sh(wpkh)"):
        # a plain private key in the script and no key path in the PSBT
        account = root.derive(accounts[form]).derive([0, 0])
        wif = account.key.wif()
        descriptor = recorder.legacy["Descriptor"].from_string(text(form, [wif]))
        psbt = build([(descriptor, 0, 0)], default_utxo[form])
        for asked in (None, 1):
            calls(psbt, ("root", account.key), asked, [form, "private key without a key path"])
    wif = root.derive(multisig).derive([0, 0]).key.wif()
    descriptor = recorder.legacy["Descriptor"].from_string(text("wsh(multi)", [wif, key(cosigner, multisig, False)]))
    calls(build([(descriptor, 0, 0)]), ("root", root.derive(multisig).derive([0, 0]).key), None, ["wsh(multi)", "private key without a key path"])
    # a key path that does not lead to the key it claims
    psbt = build([(own["wpkh"].descriptor, 0, 0)], default_utxo["wpkh"])
    psbt.inputs[0].bip32_derivations = {pub: DerivationPath(der.fingerprint, [0, 0]) for pub, der in psbt.inputs[0].bip32_derivations.items()}
    calls(psbt, ("root", root), None, ["wpkh", "keystore", "key path of another key"])


def write_files(out, recorder, modules, commits):
    """One file per group, ids numbered in the order the calls were first made."""
    out.mkdir(parents=True, exist_ok=True)
    commit = commits["testbed"]
    root = "test/" + "/".join(modules)
    summary = Counter()
    for stem, kinds in GROUP:
        rows, counts = [], Counter()
        for vector in recorder.vectors.values():
            kind = vector["kind"]
            if kind not in kinds:
                continue
            counts[kind] += 1
            path = test_path(vector["test"], modules)
            rows.append(
                OrderedDict(
                    [
                        ("schema", 1),
                        ("id", "%s/legacy-%s-%03d" % (kind, stem, counts[kind])),
                        ("kind", kind),
                        ("source", {"repo": REPO, "commit": commit, "path": path, "url": "https://github.com/%s/blob/%s/%s" % (REPO, commit, path.split("::")[0])}),
                        ("network", vector["network"]),
                        ("given", vector["given"]),
                        ("intermediary", {}),
                        ("expected", vector["expected"]),
                        ("compare", vector["compare"]),
                        ("tags", vector["tags"] + ["legacy", vector["function"]]),
                    ]
                    + ([("signatures", vector["signatures"])] if "signatures" in vector else [])
                )
            )
            summary["%s %s" % (stem, kind)] += 1
        document = {
            "schema": 1,
            "source": {"repo": REPO, "commit": commit, "path": root, "url": "https://github.com/%s/blob/%s/%s" % (REPO, commit, root)},
            "recorded": {
                "by": "tools/wallet_vectors/record_legacy.py",
                "tests": modules,
                "embit": {"repo": EMBIT_REPO, "commit": commits["embit"]},
                "python": sys.version.split()[0],
            },
            "vectors": rows,
        }
        target = out / (stem + ".json")
        with open(target, "w") as handle:
            json.dump(document, handle, indent=1)
            handle.write("\n")
        print("%s: %d vectors" % (target, len(rows)))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--testbed", required=True, help="the legacy checkout, read only")
    parser.add_argument("--scratch", required=True, help="working directory of the tests (they write into ./testdir)")
    parser.add_argument("--out", default="vectors/legacy", help="where the vector files go")
    parser.add_argument(
        "--single-out",
        default=None,
        help="where the SIGHASH_SINGLE calls the legacy signed go (default: <scratch>/single_deviation_calls.json; never a vector file)",
    )
    parser.add_argument("--tests", nargs="+", default=["tests_native"], help="unittest modules of the legacy to run")
    parser.add_argument("--skip-tests", nargs="+", default=["rng"], help="calls made by tests whose name contains one of these are not recorded")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    testbed = Path(args.testbed).resolve()
    scratch = Path(args.scratch).resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    out = Path(args.out).resolve()  # before the tests change the working directory
    commits = {
        "testbed": git_head(testbed),
        "embit": git_head(testbed / "f469-disco/libs/common/embit"),
    }
    # The import paths of test/run_native_tests.py.
    tests = testbed / "test"
    sys.path.insert(0, str(tests))
    sys.path.insert(1, str(testbed / "src"))
    sys.path.insert(2, str(testbed / "f469-disco/libs/common/embit/src"))
    for part in ("f469-disco/libs/common", "f469-disco/libs/unix", "f469-disco/usermods/udisplay_f469/display_unixport", "f469-disco/tests"):
        sys.path.append(str(testbed / part))

    from native_support import setup_native_stubs

    setup_native_stubs()
    from tests import util

    os.chdir(scratch)
    util.clear_testdir()
    recorder = Recorder(args.skip_tests)
    recorder.install()
    Result.recorder = recorder
    suite = unittest.TestLoader().loadTestsFromNames(args.tests)
    result = unittest.TextTestRunner(verbosity=2 if args.verbose else 1, resultclass=Result).run(suite)

    print("tests: %d run, %d failures, %d errors" % (result.testsRun, len(result.failures), len(result.errors)))
    extra_calls(recorder)
    sign_calls(recorder)
    print("calls:", json.dumps(recorder.calls, sort_keys=True))
    print("skipped:", json.dumps(recorder.skipped, sort_keys=True)[:1500] or "{}")
    print("outside the slice (not recorded):", json.dumps(recorder.outside, sort_keys=True) or "{}")
    single_out = Path(args.single_out) if args.single_out else scratch / "single_deviation_calls.json"
    single_out.write_text(
        json.dumps(
            {
                "note": "calls of PSBTView.sign_input the legacy signed with a SIGHASH_SINGLE digest Bitcoin does not validate; "
                "kept for the Bitcoin Core check of the crate README, not vectors",
                "recorded": {"by": "tools/wallet_vectors/record_legacy.py", "testbed": commits["testbed"], "embit": commits["embit"]},
                "roots": recorder.signing_roots,
                "cases": recorder.single_cases,
            },
            indent=1,
        )
        + "\n"
    )
    print("SIGHASH_SINGLE calls signed by the legacy (not recorded): %d -> %s" % (len(recorder.single_cases), single_out))
    if result.failures or result.errors:
        for test, trace in result.failures + result.errors:
            print("FAILED %s:\n%s" % (test.id(), trace[-1200:]))
        print("the legacy's tests did not pass under the shim: no vector file is written")
        return 1
    summary = write_files(out, recorder, args.tests, commits)
    print("vectors:", json.dumps(dict(sorted(summary.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
