"""Run with the simulator's interpreter:  micropython_unix ordered_dict_probe.py

`OrderedDict({...})` written out in full is compiled by a special case (py/compile.c, "handle special
OrderedDict constructor"): the items go into the empty OrderedDict one by one, in the order of the
source. The same dict literal in any other shape is a hash table.
"""
from collections import OrderedDict

KEYS = ("zpub", "ypub", "legacy", "taproot")


def inline(x):
    return OrderedDict({"zpub": x + "a", "ypub": x + "b", "legacy": x + "c", "taproot": x + "d"})


def stored(x):
    lit = {"zpub": x + "a", "ypub": x + "b", "legacy": x + "c", "taproot": x + "d"}
    return OrderedDict(lit)


def plain(x):
    return {"zpub": x + "a", "ypub": x + "b", "legacy": x + "c", "taproot": x + "d"}


import sys
print(sys.implementation.name, sys.implementation.version)
print("hash of the keys:", [hash(k) for k in KEYS])
for name, make in (("dict literal", plain), ("OrderedDict({...})", inline), ("OrderedDict(variable)", stored)):
    d = make("v")
    before = [k for k in d]
    d.pop("zpub")
    print((name + " " * 24)[:24], "iterates", before, "after the pop", [k for k in d])
