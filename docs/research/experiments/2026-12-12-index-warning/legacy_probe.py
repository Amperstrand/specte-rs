"""What the legacy Specter-DIY says of an output derived beyond the gap of its wallet.

Runs the wallets app of the legacy itself, ``WalletManager.sign_psbt``, on the interpreter
of the legacy built for a host (``bin/micropython_unix``), with its two screens stood in by
fakes: a prompt answers yes, and the transaction screen keeps what the legacy put on it and
answers what the probe says. For every PSBT of the table this is written: what the legacy
said of every output (its label and its warnings), what it answered once the user confirmed,
and the gaps of every wallet after that.

The gaps are read back by the legacy alone, with a review of an output derived far beyond
any index the wallet used: its warning carries the last used index the wallet keeps. Those
reviews are cancelled, and a cancelled review moves nothing. They are checked here against
the gaps the wallets hold.

The legacy is read only, at ``fa39eb7``. Every PSBT is synthetic: the test mnemonic of the
stories, a second account of it, a wallet of another mnemonic the device cannot sign for,
and outputs to addresses no key of the tests can spend. Run, from a scratch directory:

    cp <this directory>/legacy_probe.py .
    /root/src/specter-diy/bin/micropython_unix -X heapsize=64M legacy_probe.py > legacy_probe.out

Writes ``legacy_rows.tsv``: a first line with the PSBTs the gaps are read with, then one
line per PSBT of the table (the case, the step, the answer, the outputs of the confirmation
as one JSON value, the gaps of every wallet as one JSON value, the PSBT).
"""

import sys
import json
from io import BytesIO
from binascii import hexlify

SPECTER = "/root/src/specter-diy"
sys.path.append(SPECTER + "/src")
sys.path.append(SPECTER + "/f469-disco/libs/common")
sys.path.insert(1, SPECTER + "/f469-disco/libs/common/embit/src")
sys.path.append(SPECTER + "/f469-disco/libs/unix")

import asyncio
import gc
import platform
from app import BaseApp
from keystore.ram import RAMKeyStore
from apps.wallets import App as WalletsApp
import apps.wallets.manager as wallet_manager
from apps.wallets.manager import BASE64_STREAM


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
from embit import bip32, bip39, ec, script  # noqa: E402
from embit.psbt import PSBT, DerivationPath  # noqa: E402
from embit.transaction import Transaction, TransactionInput, TransactionOutput  # noqa: E402
from embit.networks import NETWORKS  # noqa: E402

STORAGE = "/tmp/opencode/index-warning/legacy/storage"
MNEMONIC = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
FOREIGN_MNEMONIC = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong"
NET = NETWORKS["regtest"]
GAP_LIMIT = 20  # Wallet.GAP_LIMIT, src/apps/wallets/wallet.py:26
FAR = 1000  # the index the gaps are read at: beyond any the wallets of the table use
OUTSIDE = 40_000  # what every transaction pays to an address nobody of the tests can spend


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


def account_key(root, account):
    """The public account key, in the version of the network, as the keystore of the legacy gives it."""
    return root.derive([0x80000000 + step for step in account]).to_public().to_base58(NET["xpub"])


def make_env():
    """A keystore with the test mnemonic and the wallets app of the legacy, with nothing stored: the wallet it makes with a new key, and two the probe adds as the host adds them (``add_wallet``): a second account of the device, and a wallet of another seed the device cannot sign for."""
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
    wapp.manager.add_wallet(wapp.manager.parse_wallet("Second&wpkh([%s/84h/1h/1h]%s/{0,1}/*)" % (fp, account_key(ks.root, [84, 1, 1]))))
    watch_root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(FOREIGN_MNEMONIC, ""))
    watch_fp = hexlify(watch_root.my_fingerprint).decode()
    wapp.manager.add_wallet(wapp.manager.parse_wallet("Watch&wpkh([%s/84h/1h/0h]%s/{0,1}/*)" % (watch_fp, account_key(watch_root, [84, 1, 0]))))

    first = wapp.manager.wallets[0].name
    wallets = {
        first: (ks.root, [84, 1, 0], fp),
        "Second": (ks.root, [84, 1, 1], fp),
        "Watch": (watch_root, [84, 1, 0], watch_fp),
    }
    meta = {"fingerprint": fp, "first_wallet": first, "first_account_key": account_key(ks.root, [84, 1, 0]),
            "second_account_key": account_key(ks.root, [84, 1, 1]),
            "watch_fingerprint": watch_fp, "watch_account_key": account_key(watch_root, [84, 1, 0])}
    return ks, wapp, wallets, meta


def address(root, account, branch, index):
    """An address of an account of a key: what it pays to, and the derivation a host sends with it."""
    path = [0x80000000 + step for step in account] + [branch, index]
    pub = root.derive(path).get_public_key()
    return {"spk": script.p2wpkh(pub), "pub": pub, "der": DerivationPath(root.my_fingerprint, path)}


def build(wallets, nonce, inputs, outputs):
    """A PSBT as a host sends it: every input funded with a witness utxo and named with its derivation, nothing signed. ``inputs`` are ``(wallet, branch, index, value)``; ``outputs`` are ``(wallet, branch, index, value, derived)`` after a payment of ``OUTSIDE`` to an address nobody of the tests can spend, ``derived`` saying whether the host sends the derivation of the wallet it pays."""
    vin = [TransactionInput(bytes([nonce]) * 32, at, sequence=0xFFFFFFFF) for at in range(len(inputs))]
    vout = [TransactionOutput(OUTSIDE, script.p2wpkh(ec.PrivateKey(bytes([0x09] * 32)).get_public_key()))]
    for wallet, branch, index, value, _ in outputs:
        root, account, _ = wallets[wallet]
        vout.append(TransactionOutput(value, address(root, account, branch, index)["spk"]))
    psbt = PSBT(Transaction(version=2, vin=vin, vout=vout, locktime=0))
    for at, (wallet, branch, index, value) in enumerate(inputs):
        root, account, _ = wallets[wallet]
        mine = address(root, account, branch, index)
        psbt.inputs[at].witness_utxo = TransactionOutput(value, mine["spk"])
        psbt.inputs[at].bip32_derivations[mine["pub"]] = mine["der"]
    for at, (wallet, branch, index, value, derived) in enumerate(outputs):
        if derived:
            root, account, _ = wallets[wallet]
            mine = address(root, account, branch, index)
            psbt.outputs[at + 1].bip32_derivations[mine["pub"]] = mine["der"]
    # the legacy does not look at the sign of the fee and signs a transaction that pays more
    # than it spends: that divergence is not of this table (the PSBT reading tables it), so
    # every transaction here has a fee, and the probe checks it itself
    fee = sum(value for _, _, _, value in inputs) - sum(out.value for out in vout)
    assert fee > 0, "a transaction that pays more than it spends is not of this table: fee %d" % fee
    return psbt.to_base64()


async def run(wapp, psbt, confirm):
    """``sign_psbt`` of the legacy on one PSBT: what it put on its confirmation, and what it answered. ``confirm`` is what the user says on the confirmation."""
    kept = {"shown": False, "outputs": [], "warnings": []}

    async def show_screen(scr):
        if isinstance(scr, FakeTransactionScreen):
            kept["shown"] = True
            kept["outputs"] = [{"label": out.get("label", ""), "change": bool(out.get("change")),
                                "warnings": list(out.get("warnings", []))} for out in scr.meta["outputs"]]
            kept["warnings"] = list(scr.meta.get("warnings", []))
            return confirm
        return True

    try:
        signed = await wapp.manager.sign_psbt(BytesIO(psbt.encode()), show_screen, encoding=BASE64_STREAM)
        if signed is None:
            return dict(outcome="cancelled", **kept)
        with open(signed, "rb") as f:
            return dict(outcome="signed", answer=f.read().decode(), **kept)
    except Exception as error:
        return dict(outcome=str(error), **kept)


async def read_and_confirm(wapp, psbt):
    return await run(wapp, psbt, True)


async def read_and_cancel(wapp, psbt):
    return await run(wapp, psbt, False)


def measure(wallets, wapp):
    """The gaps of every wallet, read by the legacy alone: a cancelled review of an output of the wallet derived at ``FAR`` on a branch, paid from its other branch (which raises nothing on the branch read: manager.py:920-933). The warning carries ``allowed - GAP_LIMIT`` (manager.py:618-619)."""
    gaps = {}
    for name in wallets:
        kept = []
        for branch in (0, 1):
            psbt = build(wallets, 0xF0, [(name, 1 - branch, 0, 100_000)], [(name, branch, FAR, 59_000, True)])
            res = asyncio.run(read_and_cancel(wapp, psbt))
            lines = [w for w in res["outputs"][1]["warnings"] if w.startswith("Derivation index is by ")]
            assert res["outcome"] == "cancelled" and len(lines) == 1, (name, branch, res)
            kept.append(int(lines[0].split("last known used index ")[1].rstrip("!")) + GAP_LIMIT)
        gaps[name] = kept
    return gaps


# The table. D, S and W are the wallet the legacy makes, the second account of the device,
# and the wallet the device cannot sign for. In a case the PSBTs run in order on one device.
D, S, W = "Default", "Second", "Watch"
CASES = [
    ("within-the-gap", [
        ([(D, 0, 0, 100_000)], [(D, 0, 0, 59_000, True)]),
    ]),
    ("at-the-gap", [
        ([(D, 0, 0, 100_000)], [(D, 0, 20, 59_000, True)]),
    ]),
    ("beyond-the-gap", [
        ([(D, 0, 0, 100_000)], [(D, 0, 21, 59_000, True)]),
    ]),
    ("far-beyond", [
        ([(D, 0, 0, 100_000)], [(D, 0, 100, 59_000, True)]),
    ]),
    ("change-at-the-gap", [
        ([(D, 0, 0, 100_000)], [(D, 1, 20, 59_000, True)]),
    ]),
    ("raised-by-its-inputs", [
        ([(D, 0, 5, 100_000)], [(D, 0, 25, 19_000, True), (D, 0, 26, 40_000, True)]),
    ]),
    ("raised-on-its-branch-alone", [
        ([(D, 0, 5, 100_000)], [(D, 1, 20, 59_000, True)]),
    ]),
    ("two-branches", [
        ([(D, 0, 3, 50_000), (D, 1, 7, 50_000)],
         [(D, 0, 23, 14_000, True), (D, 0, 24, 15_000, True), (D, 1, 27, 14_000, True), (D, 1, 28, 16_000, True)]),
    ]),
    ("after-the-signature", [
        ([(D, 0, 0, 100_000)], [(D, 0, 100, 59_000, True)]),
        ([(D, 0, 0, 100_000)], [(D, 0, 100, 19_000, True), (D, 0, 120, 20_000, True), (D, 0, 121, 20_000, True)]),
        ([(D, 0, 0, 100_000)], [(D, 0, 141, 30_000, True), (D, 0, 142, 29_000, True)]),
        ([(D, 0, 0, 100_000)], [(D, 1, 30, 59_000, True)]),
        ([(D, 0, 0, 100_000)], [(D, 1, 30, 20_000, True), (D, 1, 50, 20_000, True), (D, 1, 51, 19_000, True)]),
    ]),
    ("a-wallet-that-does-not-spend-keeps-its-gaps", [
        ([(D, 0, 0, 100_000)], [(S, 0, 30, 59_000, True)]),
        ([(S, 0, 0, 100_000)], [(S, 0, 30, 59_000, True)]),
        ([(S, 0, 0, 100_000)], [(S, 0, 30, 19_000, True), (S, 0, 50, 20_000, True), (S, 0, 51, 20_000, True)]),
    ]),
    ("no-derivation-on-the-output", [
        ([(D, 0, 0, 100_000)], [(D, 0, 100, 59_000, False)]),
    ]),
    ("a-wallet-that-signs-nothing", [
        ([(W, 0, 0, 100_000)], [(W, 0, 100, 59_000, True)]),
        ([(W, 0, 0, 100_000)], [(W, 0, 100, 19_000, True), (W, 0, 120, 20_000, True), (W, 0, 121, 20_000, True)]),
    ]),
]


def main():
    ks, wapp, wallets, meta = make_env()
    print("META", json.dumps(meta))
    assert list(wallets) == [D, S, W], list(wallets)
    # the PSBTs the gaps are read with are the same for every case: they depend on the wallets alone
    with_open = {}
    for name in wallets:
        with_open[name] = [build(wallets, 0xF0, [(name, 1 - branch, 0, 100_000)], [(name, branch, FAR, 59_000, True)]) for branch in (0, 1)]
    rows = []
    total = 0
    agreed = 0
    for case, steps in CASES:
        ks, wapp, wallets, _ = make_env()
        for step, (inputs, outputs) in enumerate(steps):
            psbt = build(wallets, 0x10 + step, inputs, outputs)
            res = asyncio.run(read_and_confirm(wapp, psbt))
            assert res["shown"], (case, step, res)
            gaps = measure(wallets, wapp)
            held = {w.name: list(w.gaps) for w in wapp.manager.wallets}
            agreed += gaps == held
            total += 1
            rows.append((case, step, res, gaps, psbt))
            print("%-44s %d %-9s %s" % (case, step, "signed" if res["outcome"] == "signed" else "refused", json.dumps(res["outputs"])))
            print("%-44s   gaps %s" % ("", json.dumps(gaps)))
            if res["outcome"] != "signed":
                print("%-44s   answered: %s" % ("", res["outcome"].replace("\n", "\\n")))
            gc.collect()
    print("TOTAL", total)
    # the gaps the cancelled reviews read are the gaps the wallets hold
    print("GAPS_READ_BACK_AGREE %d of %d" % (agreed, total))
    assert agreed == total, (agreed, total)
    with open("legacy_rows.tsv", "w") as f:
        f.write("\t".join(["measure", "", "", "", json.dumps(with_open), ""]) + "\n")
        for case, step, res, gaps, psbt in rows:
            f.write("\t".join([case, str(step), res["outcome"].replace("\n", "\\n"), json.dumps(res["outputs"]), json.dumps(gaps), psbt]) + "\n")


main()
