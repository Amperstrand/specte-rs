"""Rows of the specte-rs column for capacities the wallet crate does not have (they stay absent).

`search` is applied to every line of the ten modules of rust/wallet/src; `only`, when
given, lists the words a hit line must contain, and `counts` the hits per word.
`ref` and `text` are what the evidence cites: (path, symbol) for a line found by
rsloc.locate, (path, line, text) for a line checked literally. `ids` are strings
that must occur in the named file.
"""

STORAGE = r'[Kk]ey[Ss]tore|storage|Storage|flash|\bsave\b|sdcard'
HEADER = ('rust/wallet/src/lib.rs', 9, 'talks to a screen, a file or a wire')
MEMBERS = ('rust/Cargo.toml', 3, 'members = ["model", "sim", "wallet", "wallet-vectors"]')

ABSENT_ROWS = {
    'wallet.mnemonic.generate': dict(
        summary="No Rust code generates a mnemonic; the crate validates a phrase and turns it into a seed only, and the screen flow exists as a spec story.",
        search=r'generat|entropy_to|Entropy|rand\b',
        ref=[('rust/wallet/src/mnemonic.rs', 'is_valid'), ('rust/wallet/src/mnemonic.rs', 'to_seed')],
        evidence="rust/wallet/src/mnemonic.rs has two functions only, `is_valid` (line {is_valid}) and `to_seed` (line {to_seed}); a search of rust/wallet/src for generat, entropy_to, Entropy and rand finds no line. The screen flow is story `onboarding.new_key` (spec/stories/legacy_v1.json).",
        related=["spec/stories/legacy_v1.json (story onboarding.new_key)"],
        ids=[('spec/stories/legacy_v1.json', 'onboarding.new_key')]),
    'wallet.seed.storage': dict(
        summary="No keystore or storage code in the crate.",
        search=STORAGE, only=['KeyStoreError', 'keystore root'], counts={'KeyStoreError': 6, 'keystore root': 2}, text=[HEADER],
        evidence="A search of rust/wallet/src for keystore, storage, flash, save and sdcard hits only the error class name `KeyStoreError` and the doc comments of the signer on the keystore root; the crate header says that nothing in it talks to a screen, a file or a wire (rust/wallet/src/lib.rs:9)."),
    'wallet.message.sign': dict(
        summary="No message signing in the crate; the host command exists only as a spec row.",
        search=r'sign_message|SignMessage|message_sign|simple_sign',
        evidence="A search of rust/wallet/src for sign_message, SignMessage, message_sign and simple_sign finds no line. The host command `signmessage` (spec/flows/host.json) and the story `host.signmessage` exist in the spec only.",
        ids=[('spec/flows/host.json', 'signmessage'), ('spec/stories/legacy_v1.json', 'host.signmessage')]),
    'wallet.bip85': dict(
        summary="No BIP-85 code in the crate; the flow exists only as a spec story.",
        search=r'[Bb]ip-?85',
        evidence="A search of rust/wallet/src for bip85 and BIP-85 finds no line. Story `bip85.derive_mnemonic` (spec/stories/legacy_v1.json) is a spec row only.",
        ids=[('spec/stories/legacy_v1.json', 'bip85.derive_mnemonic')]),
    'wallet.wallet_registry': dict(
        summary="No wallet store in the crate; the navigation around it is specified.",
        search=r'registry|listwallets|addwallet',
        evidence="A search of rust/wallet/src for registry, listwallets and addwallet finds no line. The spec has the host commands `listwallets` and `addwallet` (spec/flows/host.json) and the stories wallets.browse_default, wallets.rename, host.addwallet and host.addwallet_foreign; rust/model replays that navigation only.",
        ids=[('spec/flows/host.json', 'listwallets'), ('spec/flows/host.json', 'addwallet'),
             ('spec/stories/legacy_v1.json', 'wallets.browse_default'), ('spec/stories/legacy_v1.json', 'wallets.rename'),
             ('spec/stories/legacy_v1.json', 'host.addwallet'), ('spec/stories/legacy_v1.json', 'host.addwallet_foreign')]),
    'wallet.ur': dict(
        summary="No UR code in the crate.",
        search=r'\bUR\b|fountain|bytewords',
        evidence="A search of rust/wallet/src for UR, fountain and bytewords finds no line. The `ur` crate named as the candidate to adopt is a claim of prior-art.md, a document of the main repo that this worktree does not carry."),
    'wallet.qr_payload': dict(
        summary="No QR encoder or renderer in the crate.",
        search=r'\b[qQ][rR]\b|qrcode',
        evidence="A search of rust/wallet/src for QR and qrcode finds no line. README.md states for rust_sim that keypads, QR and mnemonic grids are not rendered yet; port/map.json has no QR row."),
    'device.boot': dict(
        summary="No firmware crate and no board code: the workspace has only the model, the simulator and the two wallet crates.",
        text=[MEMBERS, ('rust/wallet/src/lib.rs', 7, 'no_std')],
        evidence="rust/Cargo.toml:3 lists the workspace members model, sim, wallet and wallet-vectors; no board support code is in the worktree. The crate is `no_std` unless its `std` feature is on, and its README reports that the board build passes."),
    'device.qr.acquire': dict(
        summary="No scanner or camera code in the crate.",
        search=r'scanner|gm65|GM65|camera',
        evidence="A search of rust/wallet/src for scanner, gm65, GM65 and camera finds no line. The GM65 board driver is claimed in another repository (/root/src/gm65-scanner, used by micronuts)."),
    'device.rng': dict(
        summary="No entropy source in the crate.",
        search=r'\brand\b|Rng|entropy|getrandom',
        evidence="A search of rust/wallet/src for rand, Rng, entropy and getrandom finds no line; the crate depends on {deps} only (rust/wallet/Cargo.toml)."),
    'device.storage': dict(
        summary="No storage code in the crate.",
        search=STORAGE, only=['KeyStoreError', 'keystore root'], counts={'KeyStoreError': 6, 'keystore root': 2}, text=[HEADER],
        evidence="A search of rust/wallet/src for storage, flash, save and sdcard hits only `KeyStoreError` and the doc comments of the signer on the keystore root; nothing in the crate talks to a file (rust/wallet/src/lib.rs:9). port/map.json has no storage row."),
    'device.smartcard': dict(
        summary="No smartcard code in the crate.",
        search=r'[Aa][Pp][Dd][Uu]|7816|smartcard|javacard|JavaCard',
        evidence="A search of rust/wallet/src for APDU, 7816, smartcard and JavaCard finds no line. Rust smartcard work is claimed in another repository (/root/src/ccid-firmware-rs)."),
    'device.firmware.update': dict(
        summary="No firmware exists yet, so no update path.",
        search=r'[Dd][Ff][Uu]|bootloader|firmware_update', text=[MEMBERS],
        evidence="A search of rust/wallet/src for DFU, bootloader and firmware_update finds no line, and rust/Cargo.toml:3 lists no firmware crate (model, sim, wallet, wallet-vectors)."),
    'device.power': dict(
        summary="No board code, so no power management.",
        search=r'battery|Battery|power|reboot|charger',
        evidence="A search of rust/wallet/src for battery, power, reboot and charger finds no line."),
}
