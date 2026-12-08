"""create_wallet's menu with its OrderedDict built from a list of pairs (the fix) and from a dict
literal (before), through both compilers of the fork.

Import this module once from its source (the unix binary compiles it at run time, with the
OrderedDict special case of py/compile.c) and once from an .mpy that bin/mpy-cross made
(no special case): wallet_type_order_probe.sh does both and prints the orders side by side.
"""
from collections import OrderedDict


def popped(key):
    """The remaining wallet types, in the order create_wallet lists them, when `key` was recommended."""
    d = OrderedDict([
        ("zpub", 1),
        ("ypub", 2),
        ("legacy", 3),
        ("taproot", 4),
    ])
    d.pop(key)
    return list(d)


def popped_1105(key):
    """The same for the v1.10.5 lineage: taproot is added when the keystore supports it."""
    d = OrderedDict([
        ("zpub", 1),
        ("ypub", 2),
        ("legacy", 3),
    ])
    d["taproot"] = 4
    d.pop(key)
    return list(d)


def popped_literal(key):
    """The application before the fix: the same four keys in a dict literal."""
    d = OrderedDict({
        "zpub": 1,
        "ypub": 2,
        "legacy": 3,
        "taproot": 4,
    })
    d.pop(key)
    return list(d)
