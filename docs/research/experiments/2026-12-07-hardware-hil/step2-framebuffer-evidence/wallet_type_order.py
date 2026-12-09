"""Why the wallet types come out in another order on the board than in the simulator.

The application builds `OrderedDict({...})` from a dict literal with four keys and pops one of them
(src/apps/xpubs/xpubs.py, create_wallet). A dict literal is a hash table: its order is the order of its
keys' hashes in the table. This script computes that order with the interpreter's own hash function
(py/qstr.c: djb2 with XOR, masked to MICROPY_QSTR_BYTES_IN_HASH = 2 bytes) and linear probing as in
py/map.c, and compares it with the orders the two targets showed (step2-evidence/crawl.006.*.layout.json).
"""
import json
from pathlib import Path

SOURCE_ORDER = ["zpub", "ypub", "legacy", "taproot"]
LABELS = {"zpub": "Native Segwit", "ypub": "Nested Segwit", "legacy": "Legacy", "taproot": "Taproot"}
HASHES_OF_THE_SIMULATOR_BINARY = {"zpub": 10104, "ypub": 29083, "legacy": 21456, "taproot": 11526}
HERE = Path(__file__).resolve().parent


def qstr_hash(text: str, mask: int = 0xFFFF) -> int:
    value = 5381
    for byte in text.encode():
        value = ((value << 5) + value) ^ byte
    value &= mask
    return value or 1


def table_order(keys: list[str], slots: int) -> list[str]:
    table = [None] * slots
    for key in keys:
        pos = qstr_hash(key) % slots
        while table[pos] is not None:
            pos = (pos + 1) % slots
        table[pos] = key
    return [key for key in table if key]


def labels(keys: list[str]) -> list[str]:
    return [LABELS[k] for k in keys]


hashes = {k: qstr_hash(k) for k in SOURCE_ORDER}
print("hash of the four keys, 16 bits:", hashes)
print("the simulator's interpreter prints for hash(k):", HASHES_OF_THE_SIMULATOR_BINARY)
assert hashes == HASHES_OF_THE_SIMULATOR_BINARY, "the emulated hash is not the interpreter's"
literal = table_order(SOURCE_ORDER, 4)
print("order of the dict literal (4 slots):", literal)
by_hash = [k for k in literal if k != "zpub"]
by_source = [k for k in SOURCE_ORDER if k != "zpub"]
print("after popping zpub, filled by walking the literal's table:", by_hash, labels(by_hash))
print("after popping zpub, in the order of the source:        ", by_source, labels(by_source))

def wallet_types(path: Path) -> list[str]:
    steps = json.load(open(path))["steps"]
    step = [s for s in steps if s.get("title") == "Select wallet type to create"][0]
    return [b for b in step["buttons"] if "Back" not in b]


on_board = wallet_types(HERE.parent / "step2-evidence" / "crawl.006.board.layout.json")
on_simulator = wallet_types(HERE.parent / "step2-evidence" / "crawl.006.simulator.layout.json")
print("buttons of the step 2 trace, board:    ", on_board)
print("buttons of the step 2 trace, simulator:", on_simulator)
print("board == table order:", ["Native Segwit"] + labels(by_hash) == on_board,
      "| simulator == source order:", ["Native Segwit"] + labels(by_source) == on_simulator)
