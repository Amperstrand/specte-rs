"""Counts the rows of ``legacy_rows.tsv`` where the port and the legacy answer alike.

The side of the legacy is the file, written by ``legacy_probe.py`` on the simulator.
The side of the port is transcribed below from what ``rust/crypto/tests/psbt_reading.rs``
asserts of ``main``: this script does not run the port. Run: ``python3 crosscheck.py``.
"""
import collections
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# (shown, values shown, fee shown, answer): the answer is "signed" (the input of the
# device is signed), "nothing-signed" (the line the legacy has when it signed nothing,
# after the panel), or "refused" (before the panel, with the line given).
PORT = {
    ("both_utxos_witness_larger", "ours"): (True, [100000], 91000, "signed", ""),
    ("both_utxos_witness_larger", "foreign_with_ours"): (True, [10000, 100000], 91000, "signed", ""),
    ("both_utxos_witness_larger", "foreign_only"): (True, [100000], 91000, "nothing-signed", ""),
    ("both_utxos_non_witness_larger", "ours"): (True, [10000], 1000, "signed", ""),
    ("both_utxos_non_witness_larger", "foreign_with_ours"): (True, [10000, 10000], 1000, "signed", ""),
    ("both_utxos_non_witness_larger", "foreign_only"): (True, [10000], 1000, "nothing-signed", ""),
    ("both_utxos_different_script", "ours"): (True, [10000], 1000, "nothing-signed", ""),
    ("both_utxos_different_script", "foreign_with_ours"): (True, [10000, 10000], 1000, "signed", ""),
    ("both_utxos_different_script", "foreign_only"): (True, [10000], 1000, "nothing-signed", ""),
    ("witness_utxo_on_p2pkh", "ours"): (True, [10000], 1000, "nothing-signed", ""),
    ("witness_utxo_on_p2pkh", "foreign_with_ours"): (True, [10000, 10000], 1000, "signed", ""),
    ("witness_utxo_on_p2pkh", "foreign_only"): (True, [10000], 1000, "nothing-signed", ""),
    ("witness_utxo_on_p2sh", "ours"): (True, [10000], 1000, "nothing-signed", ""),
    ("witness_utxo_on_p2sh", "foreign_with_ours"): (True, [10000, 10000], 1000, "signed", ""),
    ("witness_utxo_on_p2sh", "foreign_only"): (True, [10000], 1000, "nothing-signed", ""),
    ("both_utxos_on_p2pkh_non_witness_larger", "ours"): (True, [10000], 1000, "nothing-signed", ""),
    ("both_utxos_on_p2pkh_non_witness_larger", "foreign_with_ours"): (True, [10000, 10000], 1000, "signed", ""),
    ("both_utxos_on_p2pkh_non_witness_larger", "foreign_only"): (True, [10000], 1000, "nothing-signed", ""),
    ("wrong_non_witness_utxo_only_p2pkh", "ours"): (False, [], None, "refused", "utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_only_p2pkh", "foreign_with_ours"): (False, [], None, "refused", "utxo-mismatch: input 1: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_only_p2pkh", "foreign_only"): (False, [], None, "refused", "utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_only_p2wpkh", "ours"): (False, [], None, "refused", "utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_only_p2wpkh", "foreign_with_ours"): (False, [], None, "refused", "utxo-mismatch: input 1: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_only_p2wpkh", "foreign_only"): (False, [], None, "refused", "utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_with_witness_utxo", "ours"): (False, [], None, "refused", "utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_with_witness_utxo", "foreign_with_ours"): (False, [], None, "refused", "utxo-mismatch: input 1: names a transaction that is not the one its output is spent from"),
    ("wrong_non_witness_utxo_with_witness_utxo", "foreign_only"): (False, [], None, "refused", "utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"),
    ("fee_lied_witness_only_p2wpkh", "ours"): (True, [10000], 1000, "signed", ""),
    ("fee_lied_witness_only_p2wpkh", "foreign_with_ours"): (True, [10000, 10000], 1000, "signed", ""),
    ("fee_lied_witness_only_p2wpkh", "foreign_only"): (True, [10000], 1000, "nothing-signed", ""),
    ("fee_negative_witness_positive_chain", "ours"): (False, [], None, "refused", "Invalid PSBT:\n\nit pays more than it spends"),
    ("fee_negative_witness_positive_chain", "foreign_with_ours"): (False, [], None, "refused", "Invalid PSBT:\n\nit pays more than it spends"),
    ("fee_negative_witness_positive_chain", "foreign_only"): (False, [], None, "refused", "Invalid PSBT:\n\nit pays more than it spends"),
}
LEGACY_NOTHING = "We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it."


def legacy_of(cells):
    shown = cells[3] == "shown"
    values = [int(v) for v in cells[4].split(",") if v]
    fee = int(cells[5]) if cells[5] else None
    outcome = cells[6]
    error = cells[7].replace("\\n", "\n")
    if outcome == "signed":
        return shown, values, fee, "signed", ""
    if outcome == "shown-then-refused" and error == LEGACY_NOTHING:
        return shown, values, fee, "nothing-signed", ""
    return shown, values, fee, "refused", error


def main():
    counts = collections.Counter()
    rows = 0
    with open(os.path.join(HERE, "legacy_rows.tsv")) as f:
        for line in f:
            cells = line.rstrip("\n").split("\t")
            key = (cells[0], cells[1])
            legacy = legacy_of(cells)
            port = PORT[key]
            rows += 1
            if legacy[3] == "refused" and port[3] == "refused":
                kind = "agree" if legacy == port else "both refuse before the panel, another line"
            elif legacy == port:
                kind = "agree"
            else:
                kind = "differ"
            counts[kind] += 1
            print("%-62s %-8s %s" % (" ".join(key), cells[2], kind))
    print("PSBTs run on the legacy: %d" % rows)
    for kind in ("differ", "both refuse before the panel, another line", "agree"):
        print("%-44s %3d" % (kind, counts[kind]))


main()
