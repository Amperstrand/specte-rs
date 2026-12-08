"""The forms of OrderedDict creation whose order differs between the two compilers of the fork.

Import this module once from its source (the unix binary compiles it at run time, with the
OrderedDict special case of py/compile.c) and once from an .mpy that bin/mpy-cross made
(no special case), and compare the two outputs: ordered_dict_frozen_probe.sh does both.
"""
from collections import OrderedDict


def plain_literal():
    """The dict literal alone: a hash table in every compiler."""
    return list({"zpub": 1, "ypub": 2, "legacy": 3, "taproot": 4})


def od_literal():
    """The application's form: OrderedDict({...}) with four keys, nothing popped."""
    d = OrderedDict({"zpub": 1, "ypub": 2, "legacy": 3, "taproot": 4})
    return list(d)


def od_literal_popped():
    """The application's form after descriptors.pop("zpub"): create_wallet's menu."""
    d = OrderedDict({"zpub": 1, "ypub": 2, "legacy": 3, "taproot": 4})
    d.pop("zpub")
    return list(d)


def od_from_dict_call():
    """The same items through dict(...): the call is not a literal, so no special case."""
    d = OrderedDict(dict(zpub=1, ypub=2, legacy=3, taproot=4))
    d.pop("zpub")
    return list(d)


def od_literal_three_popped():
    """The application before 2026-11: three keys in the literal, taproot stored afterwards."""
    d = OrderedDict({"zpub": 1, "ypub": 2, "legacy": 3})
    d["taproot"] = 4
    d.pop("zpub")
    return list(d)


def hash_values(keys):
    """hash() of the four keys as this interpreter computes them, in the order of its table."""
    return {k: hash(k) for k in keys}
