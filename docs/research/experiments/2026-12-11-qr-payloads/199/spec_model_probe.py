#!/usr/bin/env python3
"""What the spec model (python/specter_harness/spec.py) shows on the screen of a master public key:
the caption as the screen opens on every derivation of the menus, on the path the story types and on
a path it does not, and after a finger on each switch. Read-only.

    python3 docs/research/experiments/2026-12-11-qr-payloads/199/spec_model_probe.py > spec-model.txt

Run from the root of the worktree. The tables hold the forms of the test mnemonic for the seven
derivations the legacy showed, so the screen opens with its text there; the four positions of the
switches are held for the key of Single key alone (also Single Native Segwit, the same key), and
for any other key the part a switch takes off comes back empty."""
import sys

sys.path.insert(0, "python")
from specter_harness.spec import SpecError, SpecModel, load_spec  # noqa: E402

spec = load_spec("spec")
WAYS = [
    ["Single key"], ["Multisig"],
    ["Show more keys", "Single Native Segwit\nm/84h/1h/0h"], ["Show more keys", "Multisig Native Segwit\nm/48h/1h/0h/2h"],
    ["Show more keys", "Single Taproot\nm/86h/1h/0h"], ["Show more keys", "Single Nested Segwit\nm/49h/1h/0h"],
    ["Show more keys", "Multisig Nested Segwit\nm/48h/1h/0h/1h"],
]
for way in WAYS:
    model = SpecModel(spec, start="xpubs.menu", variables={"network": "regtest"})
    for label in way:
        model.act({"do": "click", "label": label})
    print("%-24s opens: %s" % (way[-1].split("\n")[0], model.snapshot()["message"]))
    for caption in ("Use SLIP-132", "Show derivation path", "Use SLIP-132", "Show derivation path"):
        try:
            model.act({"do": "click", "label": caption})
            print("%-24s after %-21s %s" % ("", caption + ":", model.snapshot()["message"]))
        except SpecError as error:
            print("%-24s after %-21s refused: %s" % ("", caption + ":", str(error)[:74]))
# another account, and the path the story types, and one it does not
model = SpecModel(spec, start="xpubs.menu", variables={"network": "regtest"})
model.act({"do": "click", "label": "Change account number"})
model.act({"do": "digits", "value": "1"})
model.act({"do": "key", "value": "\uf00c"})
model.act({"do": "click", "label": "Show more keys"})
shown = model.act({"do": "click", "label": "Single Native Segwit\nm/84h/1h/1h"})
print("account 1, Single Native Segwit  opens: %s" % (shown["message"] or "(nothing)"))
for typed in ("84h1h5h7h", "86h1h0h"):
    model = SpecModel(spec, start="xpubs.menu", variables={"network": "regtest"})
    model.act({"do": "click", "label": "Enter custom derivation"})
    for key in typed:
        model.act({"do": "digits", "value": key})
    shown = model.act({"do": "key", "value": "\uf00c"})
    print("typed %-10s              opens: %s" % (typed, shown["message"] or "(nothing)"))
