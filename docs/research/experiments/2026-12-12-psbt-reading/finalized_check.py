# The follow-up of the probe: the PSBT of another transaction at the same vout, with its
# input already final. Run like the probe, under bin/micropython_unix.
import probe_legacy as P


def run():
    ks, wapp, other_root, tpub44, tpub45, other_fp, other_tpub45 = P.make_env()
    third_seed = P.bip39.mnemonic_to_seed(
        "letter advice cage absurd amount doctor acoustic avoid letter advice cage above", "")
    third_root = P.bip32.HDKey.from_seed(third_seed)
    for ownership in ("ours", "foreign_with_ours", "foreign_only"):
        for scenario in ("wrong_non_witness_utxo_only_p2pkh", "wrong_non_witness_utxo_only_p2wpkh",
                         "wrong_non_witness_utxo_with_witness_utxo"):
            psbt, _chain = P.build_psbt(ks, other_root, third_root, scenario, ownership, None)
            for idx in range(len(psbt.inputs)):
                psbt.inputs[idx].final_script_witness = P.script.Witness([b"\x01"])
            res = P.asyncio.run(P.run_one(wapp, psbt.to_base64()))
            if res["ok"]:
                print("FINAL %-42s %-18s shown=%s signed" % (
                    scenario, ownership, res["captured"]["screen_shown"]))
            else:
                print("FINAL %-42s %-18s shown=%s error=%s: %s" % (
                    scenario, ownership, res["captured"]["screen_shown"],
                    res["error_class"], res["error_msg"].replace("\n", "\\n")))


run()
