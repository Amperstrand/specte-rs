"""Rows of the specte-rs column that the wallet crate covers (part 1 of the crate rows).

`ep` lists (path, symbol): the line is found by rsloc.locate when the map is refreshed.
`kinds` are the vector kinds of vectors/manifest.json that belong to the row.
"""

CRATE_ROWS = {
    'wallet.mnemonic.restore': dict(
        summary="Library half in the wallet crate (validate, to seed); no Rust screen flow and no firmware caller.",
        how="`mnemonic::is_valid` and `mnemonic::to_seed` wrap the `bip39` crate; an invalid mnemonic is a `KeyStoreError`, the class name of the legacy device. 26 `bip39.to_seed` vectors (2 of the legacy, 24 of the BIP-39 set) pass, one generated test per vector. The screen flow exists only as story `onboarding.recover` in the spec.",
        ep=[('rust/wallet/src/mnemonic.rs', 'is_valid'), ('rust/wallet/src/mnemonic.rs', 'to_seed')],
        kinds=['bip39.to_seed'],
        libraries=['bip39 3.0.0 (rust/wallet/Cargo.toml:12)'],
        tests=[],
        quirks=["no `bip39.entropy_to_mnemonic` vector recorded"],
        same_as=[dict(project='specter-diy', shared="same job as `RAMKeyStore.set_mnemonic`, same error class names")]),
    'wallet.derivation': dict(
        summary="Library only, and the best tested part of the wallet crate: 264 BIP-32 vectors are replayed.",
        how="`key::HdKey` keeps the 78 raw bytes of an extended key, so SLIP-132 versions that `bitcoin::bip32` cannot decode still work, and leaves the cryptography to `bitcoin::bip32` and `secp256k1`: `from_seed`, `child`, `derive`, `to_public`, `my_fingerprint`. `path` parses and prints derivation paths with the legacy error classes (`IndexError` for an empty step, `ValueError` for a non-number). 140 `bip32.derive` and 59 `bip32.parse` vectors of the legacy and the public BIP-32, BIP-49, BIP-84 and BIP-39 sets (189 and 75 in all) pass, one test per vector.",
        ep=[('rust/wallet/src/key.rs', 'HdKey'), ('rust/wallet/src/key.rs', 'HdKey.from_seed'),
            ('rust/wallet/src/key.rs', 'HdKey.child'), ('rust/wallet/src/key.rs', 'HdKey.derive'),
            ('rust/wallet/src/path.rs', 'parse'), ('rust/wallet/src/path.rs', 'parse_origin')],
        kinds=['bip32.derive', 'bip32.parse'],
        libraries=['bitcoin 0.32.102 (rust/wallet/Cargo.toml:10)'],
        tests=['vectors/legacy/embit_keys.json'],
        quirks=["not wired into any firmware: the crate only provides the functions"],
        same_as=[dict(project='specter-diy', shared="vectors recorded from embit `HDKey` at commit 8eab8c3")]),
    'wallet.xpub.export': dict(
        summary="Library only: the texts of the `xpub` and `fingerprint` host commands are built in rust/wallet/src/xpub.rs.",
        how="`AccountType` names the script type and its SLIP-132 name, `account_path` builds the account derivation, `export` returns the account public key with the version its account type calls for, and `account_file` the origin line of an account file. Version bytes come from `slip132` (`detect_version`, `version`, `name`). In the spec these are the host commands `xpub` and `fingerprint` (spec/flows/host.json) and the story `xpubs.single_key`.",
        ep=[('rust/wallet/src/xpub.rs', 'AccountType'), ('rust/wallet/src/xpub.rs', 'account_path'),
            ('rust/wallet/src/xpub.rs', 'export'), ('rust/wallet/src/xpub.rs', 'account_file'),
            ('rust/wallet/src/slip132.rs', 'detect_version')],
        kinds=[],
        libraries=['bitcoin 0.32.102'],
        tests=["no vector kind of its own: `version` in rust/wallet-vectors/tests/common/replay.rs calls `xpub::export` and `slip132::detect_version`"],
        quirks=["the commands are specified and replayed against the legacy simulator, but no Rust firmware answers them yet"],
        same_as=[dict(project='specter-diy', shared="same outputs as `XpubApp.show_xpub`; versions as in embit `bip32.detect_version`")]),
    'wallet.descriptor.parse': dict(
        summary="Library only: a descriptor reader around `miniscript` that reproduces the legacy device's readings and error classes; 1357 descriptor vectors of the legacy are replayed.",
        how="`descriptor::Descriptor` reads keys the way the legacy device does (name before the last `&`, checksum comment, blanks, SLIP-132 versions) and hands `miniscript` one plain descriptor per branch. `parse`, `parse_wallet`, `read(raw, reading)` and `parse_named` are the readers; `derive`, `address`, `check_derivation` and `key_dicts` the uses. 625 `descriptor.parse` and 732 `descriptor.derive` vectors recorded from the legacy `embit Descriptor.from_string`, `Wallet.from_descriptor` and `Wallet.parse` pass, one test per vector.",
        ep=[('rust/wallet/src/descriptor.rs', 'Descriptor'), ('rust/wallet/src/descriptor.rs', 'Descriptor.parse'),
            ('rust/wallet/src/descriptor.rs', 'Descriptor.parse_wallet'), ('rust/wallet/src/descriptor.rs', 'Descriptor.read'),
            ('rust/wallet/src/descriptor.rs', 'Descriptor.parse_named'), ('rust/wallet/src/descriptor.rs', 'Descriptor.derive'),
            ('rust/wallet/src/descriptor.rs', 'Kind')],
        kinds=['descriptor.parse', 'descriptor.derive'],
        libraries=['miniscript 13.2.0, no_std', 'bitcoin 0.32.102'],
        tests=['vectors/legacy/wallets.json'],
        quirks=["no crate reads or prints descriptors the way the device does; that glue is the reason the module exists (module doc)"],
        same_as=[dict(project='specter-diy', shared="same readings as `Wallet.parse` / `Wallet.from_descriptor` and embit `Descriptor.from_string`, proven by recorded vectors")]),
}
