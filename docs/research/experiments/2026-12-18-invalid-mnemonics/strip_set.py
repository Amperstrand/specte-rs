"""The characters `str.strip()` of the MicroPython of the oracle takes off: measured, not recalled.

Runs INSIDE the oracle (`bin/micropython_unix` of the legacy tree built at the commit
`spec/legacy/inventory.json` names):

    <the legacy tree>/bin/micropython_unix docs/research/experiments/2026-12-18-invalid-mnemonics/strip_set.py

The answer is kept beside this file, in `strip_set.txt`. The port strips the words of a
mnemonic with the set it gives (`specte_wallet::mnemonic::strip`), which is not the one
`str::trim` of Rust takes (the White_Space of Unicode).

Asked one by one: the five controls of ASCII and the space; the four separators of
information U+001C to U+001F (White_Space for Unicode and for Python, not for Rust); and
every code point of the property White_Space that Rust's `str::trim` takes beyond those,
with four look-alikes that are not in it (U+180E, U+200B, U+2060, U+FEFF).
"""

controls = list(range(0x09, 0x0E)) + [0x1C, 0x1D, 0x1E, 0x1F, 0x20]
others = [0x85, 0xA0, 0x1680, 0x180E] + list(range(0x2000, 0x200B)) + [
    0x200B, 0x2028, 0x2029, 0x202F, 0x205F, 0x2060, 0x3000, 0xFEFF
]

takes = lambda c: (chr(c) + "x").strip() == "x"

stripped = ["%04X" % c for c in controls + others if takes(c)]
kept = ["%04X" % c for c in controls + others if not takes(c)]

# what the port reads of it: the five controls of ASCII and the space, and nothing else
# (`specte_wallet::mnemonic::is_device_blank`); U+001C to U+001F are the separators of
# information, which the `str.strip` of Python takes and this one leaves
expected = [0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20]
asked = sorted(controls + others)
elsewhere = ["%04X" % c for c in asked if takes(c) != (c in expected)]

print("stripped: " + " ".join(stripped))
print("kept:     " + " ".join(kept))
print("asked: %d characters, %d taken off" % (len(asked), len(stripped)))
print("the set the port reads: " + ("yes" if not elsewhere else "no: " + " ".join(elsewhere)))
