"""Run od_probe from the directory named on the command line and print where it came from.

usage: micropython_unix od_probe_run.py <directory that holds od_probe.py or od_probe.mpy>
"""
import sys

sys.path.insert(0, sys.argv[1])
import od_probe  # noqa: E402

print("module file                             :", od_probe.__file__)
print("plain dict literal, 4 keys              :", od_probe.plain_literal())
print("OrderedDict(literal), nothing popped    :", od_probe.od_literal())
print("OrderedDict(literal), zpub popped       :", od_probe.od_literal_popped())
print("OrderedDict(dict(k=v)), zpub popped     :", od_probe.od_from_dict_call())
print("OrderedDict(3 keys)+taproot, zpub popped:", od_probe.od_literal_three_popped())
print("hash() of the keys                      :", od_probe.hash_values(["zpub", "ypub", "legacy", "taproot"]))
