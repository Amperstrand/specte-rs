import sys
import os
import json
from io import BytesIO
from binascii import hexlify, b2a_base64, a2b_base64

SPECTER = "/root/src/specter-diy"
sys.path.append(SPECTER + "/src")
sys.path.append(SPECTER + "/f469-disco/libs/common")
sys.path.insert(1, SPECTER + "/f469-disco/libs/common/embit/src")
sys.path.append(SPECTER + "/f469-disco/libs/unix")

import asyncio
import platform
from app import BaseApp
from keystore.ram import RAMKeyStore
from apps.wallets import App as WalletsApp
import apps.wallets.manager as wallet_manager
from apps.wallets.manager import BASE64_STREAM, RAW_STREAM
from apps.wallets.wallet import WalletError


class FakePrompt:
    def __init__(self, title, message, confirm_text="Confirm", cancel_text="Cancel"):
        self.title = title
        self.message = message
        self.confirm_text = confirm_text
        self.cancel_text = cancel_text


class FakeTransactionScreen:
    def __init__(self, title, meta):
        self.title = title
        self.meta = meta


wallet_manager.Prompt = FakePrompt
wallet_manager.TransactionScreen = FakeTransactionScreen
from embit import bip32, bip39, ec, hashes, script
from embit.networks import NETWORKS
from embit.psbt import PSBT, DerivationPath
from embit.transaction import Transaction, TransactionInput, TransactionOutput, SIGHASH

STORAGE = "/tmp/opencode/psbt-reading/legacy_storage"
MNEMONIC = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
FOREIGN_MNEMONIC = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong"
NET = NETWORKS["regtest"]


def reset_storage():
    try:
        platform.delete_recursively(STORAGE, include_self=True)
    except Exception:
        pass
    platform.maybe_mkdir(STORAGE)
    platform.maybe_mkdir(STORAGE + "/keystore")
    platform.maybe_mkdir(STORAGE + "/wallets")
    platform.maybe_mkdir(STORAGE + "/tmp")


def show_loader(*args, **kwargs):
    pass


async def communicate(*args, **kwargs):
    return None


def make_env():
    reset_storage()
    ks = RAMKeyStore()
    ks.path = STORAGE + "/keystore"
    ks.show_loader = show_loader
    ks.show = lambda *a, **k: None
    ks.load_secret(ks.path)
    ks.initialized = True
    ks._unlock("1234")
    ks.set_mnemonic(MNEMONIC, "")

    BaseApp.tempdir = STORAGE + "/tmp"
    wapp = WalletsApp(STORAGE + "/wallets")
    wapp.init(ks, "regtest", show_loader, communicate)

    fp = hexlify(ks.fingerprint).decode()
    # Add LegacyPkh wallet: pkh([fp/44h/1h/0h]tpub/{0,1}/*)
    tpub44 = ks.get_xpub("m/44h/1h/0h").to_base58(NET["xpub"])
    w_pkh = wapp.manager.parse_wallet("LegacyPkh&pkh([%s/44h/1h/0h]%s/{0,1}/*)" % (fp, tpub44))
    wapp.manager.add_wallet(w_pkh)

    # Add LegacySh wallet: sh(sortedmulti(1, [fp/45h/1h/0h]tpub/{0,1}/*, [other/45h/1h/0h]other_tpub/{0,1}/*))
    other_seed = bip39.mnemonic_to_seed(FOREIGN_MNEMONIC, "")
    other_root = bip32.HDKey.from_seed(other_seed)
    other_fp = hexlify(other_root.my_fingerprint).decode()
    tpub45 = ks.get_xpub("m/45h/1h/0h").to_base58(NET["xpub"])
    other_tpub45 = other_root.derive("m/45h/1h/0h").to_public().to_base58(NET["xpub"])
    desc_sh = "sh(sortedmulti(1,[%s/45h/1h/0h]%s/{0,1}/*,[%s/45h/1h/0h]%s/{0,1}/*))" % (
        fp, tpub45, other_fp, other_tpub45
    )
    w_sh = wapp.manager.parse_wallet("LegacySh&" + desc_sh)
    wapp.manager.add_wallet(w_sh)

    return ks, wapp, other_root, tpub44, tpub45, other_fp, other_tpub45


def make_funding_tx(spk, value, nonce_byte):
    vin = [TransactionInput(bytes([nonce_byte] * 32), 0, sequence=0xFFFFFFFF)]
    vout = [TransactionOutput(value, spk)]
    return Transaction(version=2, vin=vin, vout=vout, locktime=0)


def make_external_spk(tag):
    sk = ec.PrivateKey(bytes([tag] * 32))
    return script.p2wpkh(sk.get_public_key())


def input_spec(root, kind, index, branch, other_root=None, second_root=None, second_path=None):
    fp = root.my_fingerprint
    if kind == "p2wpkh":
        path = [0x80000000 + 84, 0x80000000 + 1, 0x80000000 + 0, branch, index]
        pub = root.derive(path).get_public_key()
        return {"spk": script.p2wpkh(pub), "redeem": None, "witness": None,
                "derivs": {pub: DerivationPath(fp, path)}}
    elif kind == "p2pkh":
        path = [0x80000000 + 44, 0x80000000 + 1, 0x80000000 + 0, branch, index]
        pub = root.derive(path).get_public_key()
        return {"spk": script.p2pkh(pub), "redeem": None, "witness": None,
                "derivs": {pub: DerivationPath(fp, path)}}
    elif kind == "p2sh":
        path = [0x80000000 + 45, 0x80000000 + 1, 0x80000000 + 0, branch, index]
        pub1 = root.derive(path).get_public_key()
        pub2 = second_root.derive(second_path).get_public_key()
        pubs = sorted([pub1, pub2], key=lambda p: p.sec())
        redeem = script.multisig(1, pubs)
        return {"spk": script.p2sh(redeem), "redeem": redeem, "witness": None,
                "derivs": {pub1: DerivationPath(fp, path),
                           pub2: DerivationPath(second_root.my_fingerprint, second_path)}}
    raise ValueError(kind)


def build_psbt(ks, other_root, third_root, scenario, ownership, sighash_val):
    """Build deterministic PSBT for (scenario, ownership, sighash_val)."""

    # Determine script kind for adversarial input
    if scenario in ("witness_utxo_on_p2pkh", "wrong_non_witness_utxo_only_p2pkh", "both_utxos_on_p2pkh_non_witness_larger"):
        adv_kind = "p2pkh"
    elif scenario == "witness_utxo_on_p2sh":
        adv_kind = "p2sh"
    else:
        adv_kind = "p2wpkh"

    if ownership == "ours":
        adv_spec = input_spec(ks.root, adv_kind, 0, 0, second_root=other_root,
                              second_path=[0x80000000 + 45, 0x80000000 + 1, 0x80000000 + 0, 0, 0])
    else:
        # a wallet of another seed: both of its keys come from that seed, the second at
        # an account no wallet of the device has
        adv_spec = input_spec(third_root, adv_kind, 0, 0, second_root=third_root,
                              second_path=[0x80000000 + 86, 0x80000000 + 1, 0x80000000 + 0, 0, 0])

    # Construct funding transaction(s) and utxo fields for the adversarial input
    chain_val = 10_000
    witness_utxo = None
    non_witness_utxo = None
    funding_tx = None

    if scenario == "both_utxos_witness_larger":
        chain_val = 10_000
        funding_tx = make_funding_tx(adv_spec["spk"], 10_000, 0x11)
        non_witness_utxo = funding_tx
        witness_utxo = TransactionOutput(100_000, adv_spec["spk"])
    elif scenario == "both_utxos_non_witness_larger":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x12)
        non_witness_utxo = funding_tx
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "both_utxos_different_script":
        chain_val = 10_000
        other_spk = make_external_spk(0x77)
        funding_tx = make_funding_tx(other_spk, 10_000, 0x13)
        non_witness_utxo = funding_tx
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "witness_utxo_on_p2pkh":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x21)
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "witness_utxo_on_p2sh":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x22)
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "both_utxos_on_p2pkh_non_witness_larger":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x23)
        non_witness_utxo = funding_tx
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "wrong_non_witness_utxo_only_p2pkh":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x31)
        wrong_tx = make_funding_tx(adv_spec["spk"], 10_000, 0x99)
        non_witness_utxo = wrong_tx
    elif scenario == "wrong_non_witness_utxo_only_p2wpkh":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x32)
        wrong_tx = make_funding_tx(adv_spec["spk"], 10_000, 0x98)
        non_witness_utxo = wrong_tx
    elif scenario == "wrong_non_witness_utxo_with_witness_utxo":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x33)
        wrong_tx = make_funding_tx(adv_spec["spk"], 10_000, 0x97)
        non_witness_utxo = wrong_tx
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "fee_lied_witness_only_p2wpkh":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x41)
        witness_utxo = TransactionOutput(10_000, adv_spec["spk"])
    elif scenario == "fee_negative_witness_positive_chain":
        chain_val = 100_000
        funding_tx = make_funding_tx(adv_spec["spk"], 100_000, 0x42)
        non_witness_utxo = funding_tx
        witness_utxo = TransactionOutput(5_000, adv_spec["spk"])
    else:
        raise ValueError(scenario)

    vins = []
    vouts = []
    in_specs = []

    if ownership == "ours":
        vins.append(TransactionInput(funding_tx.txid(), 0, sequence=0xFFFFFFFF))
        vouts.append(TransactionOutput(9_000, make_external_spk(0x09)))
        in_specs.append((adv_spec, witness_utxo, non_witness_utxo))
    elif ownership == "foreign_with_ours":
        ours_spec = input_spec(ks.root, "p2wpkh", 1, 0)
        ours_funding = make_funding_tx(ours_spec["spk"], 10_000, 0x05)
        vins.append(TransactionInput(ours_funding.txid(), 0, sequence=0xFFFFFFFF))
        vins.append(TransactionInput(funding_tx.txid(), 0, sequence=0xFFFFFFFF))
        vouts.append(TransactionOutput(9_000, make_external_spk(0x09)))
        vouts.append(TransactionOutput(10_000, make_external_spk(0x0A)))
        in_specs.append((ours_spec, TransactionOutput(10_000, ours_spec["spk"]), ours_funding))
        in_specs.append((adv_spec, witness_utxo, non_witness_utxo))
    elif ownership == "foreign_only":
        vins.append(TransactionInput(funding_tx.txid(), 0, sequence=0xFFFFFFFF))
        vouts.append(TransactionOutput(9_000, make_external_spk(0x09)))
        in_specs.append((adv_spec, witness_utxo, non_witness_utxo))

    tx = Transaction(version=2, vin=vins, vout=vouts, locktime=0)
    psbt = PSBT(tx)
    for idx, (sp, w_utxo, nw_utxo) in enumerate(in_specs):
        psbt.inputs[idx].witness_utxo = w_utxo
        psbt.inputs[idx].non_witness_utxo = nw_utxo
        psbt.inputs[idx].redeem_script = sp["redeem"]
        psbt.inputs[idx].witness_script = sp["witness"]
        for pub, der in sp["derivs"].items():
            psbt.inputs[idx].bip32_derivations[pub] = der
        if sighash_val is not None:
            psbt.inputs[idx].sighash_type = sighash_val

    return psbt, chain_val


def verify_sig_commits(psbt_orig, signed_psbt, input_index, candidate_values):
    """Determine which sighash scheme and value (if any) the signature on input_index commits to."""
    inp_signed = signed_psbt.inputs[input_index]
    if not inp_signed.partial_sigs:
        return None
    pub = list(inp_signed.partial_sigs.keys())[0]
    sig_bytes = inp_signed.partial_sigs[pub]
    sh_byte = sig_bytes[-1]
    sig = ec.Signature.parse(sig_bytes[:-1])

    inp_orig = psbt_orig.inputs[input_index]
    # Determine the script_code
    utxo = inp_orig.witness_utxo or (inp_orig.non_witness_utxo.vout[inp_orig.vout] if inp_orig.non_witness_utxo else None)
    sc = inp_orig.witness_script or inp_orig.redeem_script or utxo.script_pubkey
    sc_segwit = script.p2pkh_from_p2wpkh(sc) if sc.script_type() == "p2wpkh" else sc

    # Check legacy sighash (commits to NO amount)
    h_leg = psbt_orig.tx.sighash_legacy(input_index, sc, sighash=sh_byte)
    if pub.verify(sig, h_leg):
        return {"scheme": "legacy", "sighash": sh_byte, "amount": None}

    # Check BIP-143 segwit sighash for each candidate value
    for label, val in candidate_values:
        h_seg = psbt_orig.tx.sighash_segwit(input_index, sc_segwit, val, sighash=sh_byte)
        if pub.verify(sig, h_seg):
            return {"scheme": "segwit_v0", "sighash": sh_byte, "amount": val, "amount_source": label}

    return {"scheme": "unknown", "sighash": sh_byte}


async def run_one(wapp, psbt_b64):
    captured = {"screen_shown": False, "title": None, "meta": None, "prompts": []}

    async def fake_show_screen(scr):
        if isinstance(scr, FakeTransactionScreen):
            captured["screen_shown"] = True
            captured["title"] = scr.title
            captured["meta"] = {
                "inputs": [dict(x) for x in scr.meta["inputs"]],
                "fee": scr.meta.get("fee"),
                "warnings": list(scr.meta.get("warnings", [])),
            }
            return True
        captured["prompts"].append((scr.title, scr.message))
        return True

    try:
        res_path = await wapp.manager.sign_psbt(BytesIO(psbt_b64.encode()), fake_show_screen, encoding=BASE64_STREAM)
        with open(res_path, "rb") as f:
            signed_b64 = f.read().decode().strip()
        return {"ok": True, "signed_b64": signed_b64, "captured": captured}
    except Exception as e:
        return {"ok": False, "error_class": type(e).__name__, "error_msg": str(e), "captured": captured}


def main():
    ks, wapp, other_root, tpub44, tpub45, other_fp, other_tpub45 = make_env()
    third_seed = bip39.mnemonic_to_seed("letter advice cage absurd amount doctor acoustic avoid letter advice cage above", "")
    third_root = bip32.HDKey.from_seed(third_seed)
    print("META_WALLETS", json.dumps({
        "fp": hexlify(ks.fingerprint).decode(),
        "tpub44": tpub44,
        "tpub45": tpub45,
        "other_fp": other_fp,
        "other_tpub45": other_tpub45,
    }))

    scenarios = [
        "both_utxos_witness_larger",
        "both_utxos_non_witness_larger",
        "both_utxos_different_script",
        "witness_utxo_on_p2pkh",
        "witness_utxo_on_p2sh",
        "both_utxos_on_p2pkh_non_witness_larger",
        "wrong_non_witness_utxo_only_p2pkh",
        "wrong_non_witness_utxo_only_p2wpkh",
        "wrong_non_witness_utxo_with_witness_utxo",
        "fee_lied_witness_only_p2wpkh",
        "fee_negative_witness_positive_chain",
    ]
    sighashes = [
        ("ALL", None),
        ("NONE", SIGHASH.NONE),
        ("SINGLE", SIGHASH.SINGLE),
        ("ALL|ACP", SIGHASH.ALL | SIGHASH.ANYONECANPAY),
        ("NONE|ACP", SIGHASH.NONE | SIGHASH.ANYONECANPAY),
        ("SINGLE|ACP", SIGHASH.SINGLE | SIGHASH.ANYONECANPAY),
    ]
    ownerships = ["ours", "foreign_with_ours"]

    rows = []
    for sc in scenarios:
        for own in ownerships:
            for sh_name, sh_val in sighashes:
                psbt, chain_val = build_psbt(ks, other_root, third_root, sc, own, sh_val)
                b64 = psbt.to_base64()
                res = asyncio.run(run_one(wapp, b64))
                row = {
                    "scenario": sc,
                    "ownership": own,
                    "sighash": sh_name,
                    "screen_shown": res["captured"]["screen_shown"],
                    "meta_inputs": res["captured"]["meta"]["inputs"] if res["captured"]["meta"] else None,
                    "meta_fee": res["captured"]["meta"]["fee"] if res["captured"]["meta"] else None,
                    "ok": res["ok"],
                    "b64": b64,
                }
                if res["ok"]:
                    signed_psbt = PSBT.from_base64(res["signed_b64"])
                    sig_counts = [len(inp.partial_sigs) for inp in signed_psbt.inputs]
                    row["sig_counts"] = sig_counts
                    # Verify what input 0 committed to
                    cands = [("10k", 10_000), ("100k", 100_000), ("5k", 5_000)]
                    row["sig0_commits"] = verify_sig_commits(psbt, signed_psbt, 0, cands)
                else:
                    row["error_class"] = res["error_class"]
                    row["error_msg"] = res["error_msg"]
                rows.append(row)

    # Also test foreign_only for ALL on every scenario
    for sc in scenarios:
        psbt, chain_val = build_psbt(ks, other_root, third_root, sc, "foreign_only", None)
        b64 = psbt.to_base64()
        res = asyncio.run(run_one(wapp, b64))
        row = {
            "scenario": sc,
            "ownership": "foreign_only",
            "sighash": "ALL",
            "screen_shown": res["captured"]["screen_shown"],
            "meta_inputs": res["captured"]["meta"]["inputs"] if res["captured"]["meta"] else None,
            "meta_fee": res["captured"]["meta"]["fee"] if res["captured"]["meta"] else None,
            "ok": res["ok"],
            "b64": b64,
        }
        if not res["ok"]:
            row["error_class"] = res["error_class"]
            row["error_msg"] = res["error_msg"]
        rows.append(row)

    # Print summary grouped by (scenario, ownership) checking if all sighashes gave same structural outcome
    by_key = {}
    for r in rows:
        key = (r["scenario"], r["ownership"])
        by_key.setdefault(key, []).append(r)

    for sc in scenarios:
        for own in ["ours", "foreign_with_ours", "foreign_only"]:
            group = by_key.get((sc, own), [])
            if not group:
                continue
            r0 = group[0]
            in_vals = [x["value"] for x in r0["meta_inputs"]] if r0["meta_inputs"] else None
            in_labels = [x["label"] for x in r0["meta_inputs"]] if r0["meta_inputs"] else None
            if r0["ok"]:
                # check sighash results across group
                commits = [(r["sighash"], r["sig0_commits"]) for r in group]
                schemes = set(c[1]["scheme"] if c[1] else None for c in commits)
                amounts = set(c[1].get("amount") if c[1] else None for c in commits)
                print("OK   %-42s %-18s shown=%s vals=%s labels=%s fee=%s sigs=%s schemes=%s amounts=%s" % (
                    sc, own, r0["screen_shown"], in_vals, in_labels, r0["meta_fee"], r0["sig_counts"], schemes, amounts
                ))
            else:
                errs = set((r["error_class"], r["error_msg"]) for r in group)
                print("ERR  %-42s %-18s shown=%s vals=%s labels=%s fee=%s errs=%s" % (
                    sc, own, r0["screen_shown"], in_vals, in_labels, r0["meta_fee"], errs
                ))

    with open("/tmp/opencode/psbt-reading/legacy_results.json", "w") as f:
        json.dump(rows, f)
    # one line per PSBT: what it is, what the legacy showed and answered, and its bytes
    with open("/tmp/opencode/psbt-reading/legacy_rows.tsv", "w") as f:
        for r in rows:
            if r["ok"]:
                outcome = "signed"
                error = ""
            elif r["screen_shown"]:
                outcome = "shown-then-refused"
                error = r["error_msg"].replace("\n", "\\n")
            else:
                outcome = "refused-before-panel"
                error = r["error_msg"].replace("\n", "\\n")
            values = ",".join(str(x.get("value")) for x in (r["meta_inputs"] or []))
            f.write("\t".join([
                r["scenario"], r["ownership"], r["sighash"],
                "shown" if r["screen_shown"] else "not-shown",
                values, str(r["meta_fee"]) if r["meta_fee"] is not None else "",
                outcome, error, r["b64"],
            ]) + "\n")
    print("TOTAL_ROWS", len(rows))


if __name__ == "__main__":
    main()
