"""What the keystore of the legacy holds after `set_mnemonic` refused a mnemonic.

Runs INSIDE the MicroPython of the oracle (`bin/micropython_unix` of the legacy tree, built
at the commit `spec/legacy/inventory.json` names), with the modules of the legacy imported
unmodified, on the path of `tools/differential/mp_oracle.py`:

    SPECTER_LEGACY_ROOT=<the legacy tree> SPECTER_DIFF_SCRATCH=<a scratch directory> \
        <the legacy tree>/bin/micropython_unix \
        docs/research/experiments/2026-12-18-invalid-mnemonics/refused_set_mnemonic.py

`RAMKeyStore.set_mnemonic` keeps the words before it judges them
(f469-disco/src/keystore/ram.py:61-64), so after `Invalid mnemonic` the keystore holds two
things that are not one key: the words it refused, and the root key of the words it had.
The answer is kept beside this file, in `refused_set_mnemonic.txt`.
"""

import os
import sys
import json

ROOT = os.getenv("SPECTER_LEGACY_ROOT")
SCRATCH = os.getenv("SPECTER_DIFF_SCRATCH")

# the order of test/run_native_tests.py of the legacy: embit's package before the folder
# that holds its repository
for part in [
    "src",
    "f469-disco/libs/common/embit/src",
    "f469-disco/libs/common",
    "f469-disco/libs/unix",
]:
    sys.path.append(ROOT + "/" + part)

from embit import bip39  # noqa: E402
from keystore.ram import RAMKeyStore  # noqa: E402
from keystore.core import KeyStoreError  # noqa: E402


def _loader(title=None):
    pass


# the test mnemonic of the spec: twelve words with a valid checksum
GOOD = "abandon " * 11 + "about"
# the same eleven words and a twelfth of the list whose checksum does not verify
BAD = "abandon " * 11 + "zoo"


def state(keystore):
    return {
        "mnemonic": keystore.mnemonic,
        "mnemonic_is_valid": bool(bip39.mnemonic_is_valid(keystore.mnemonic)),
        "fingerprint": str(keystore.fingerprint),
    }


keystore = RAMKeyStore()
keystore.show_loader = _loader
keystore.set_mnemonic(GOOD)
before = state(keystore)

refused = None
try:
    keystore.set_mnemonic(BAD)
except KeyStoreError as error:
    refused = str(error)
after = state(keystore)

print(
    json.dumps(
        {
            "refused_with": refused,
            "before": before,
            "after": after,
            "the_words_are_the_rejected_ones": after["mnemonic"] == BAD,
            "the_key_is_the_one_before": after["fingerprint"] == before["fingerprint"],
        }
    )
)
