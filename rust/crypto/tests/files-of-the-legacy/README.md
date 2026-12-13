# The files the legacy writes to its card, for the test mnemonic of the stories

Made by the legacy's own functions under CPython, not by this port:

    SPECTER_LEGACY_ROOT=<the tree of the legacy> .venv/bin/python rust/board/tools/legacy_files.py \
        --out rust/crypto/tests/files-of-the-legacy

`rust/crypto/src/tests/files_of_the_legacy.rs` holds what the wallet answers `Crypto::saved` against them, byte for
byte (`the_files_are_the_legacy_s`). The words are the test mnemonic, public test material:
`abandon` eleven times and `about`; the private keys among them are what the legacy's own BIP-85
derives from it (the published BIP-85, through the embit the firmware vendors; #171), which
is what it exports in plaintext.
