"""Run wallet_type_order_probe from the directory named on the command line and print where it came from.

usage: micropython_unix wallet_type_order_probe_run.py <directory that holds wallet_type_order_probe.py or .mpy>
"""
import sys

sys.path.insert(0, sys.argv[1])
import wallet_type_order_probe as probe  # noqa: E402

print("module file :", probe.__file__)
for key in ("zpub", "ypub", "legacy", "taproot"):
    print("%-7s popped: list of pairs %s, v1.10.5 form %s, dict literal %s"
          % (key, probe.popped(key), probe.popped_1105(key), probe.popped_literal(key)))
