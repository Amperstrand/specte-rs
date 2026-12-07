#!/usr/bin/env python3
"""Bitcoin Core against the signatures of the crate and of the legacy (Part 09b, step 2).

One private regtest node answers two questions: the legacy's own `BitcoinCore`
(`test/integration/util/controller.py`, used read-only) in a fresh network namespace; the shared
node is never touched. Every PSBT is built with embit, the library of the legacy, over real
coins; Core is the only judge (`finalizepsbt`, then `testmempoolaccept` of the transaction).

1. The crate: every form of the slice against every sighash type. Core must finalize what the
   crate signed (`complete: true`), the transaction the crate extracts must be the one Core
   builds and must be accepted by the mempool; one transaction per form is broadcast and mined.
2. SIGHASH_SINGLE, legacy against crate, without assuming who is right. The legacy's signer
   (`PSBTView.sign_input`, the function behind the sign command of the device) signs the named
   inputs, the crate the others, and Core judges; lane by lane, input by input. The same for
   every call the recorder keeps in `single_deviation_calls.json`: the transaction layout of
   that call over real coins, the legacy on the input of the call, the crate on the rest.

    cargo build -p specte-wallet-vectors --bin psbt_jobs
    tools/wallet_vectors/core_check.py            (re-runs itself through tools/netns-exec)

Needs the `requests` module (the venv of the legacy tests) and `bitcoind` in PATH or in the
environment variable SPECTE_BITCOIND. The version that ran is printed and written.
"""

import base64
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
TESTBED = Path(os.environ.get("SPECTE_TESTBED", "/root/src/worktrees/specter-diy-testbed"))
sys.path.insert(1, str(TESTBED / "f469-disco/libs/common/embit/src"))
JOBS = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "rust/target")) / "debug" / "psbt_jobs"
RESULT = Path(os.environ.get("SPECTE_CORE_CHECK_OUT", "/tmp/opencode/specter-wallet/core_check.json"))
SINGLE = Path(
    os.environ.get("SPECTE_SINGLE_CASES", "/tmp/opencode/specter-wallet/legacy_run/single_deviation_calls.json")
)
MNEMONIC = " ".join(["abandon"] * 11 + ["about"])  # the public test vector of BIP-84
FORMS = [
    "pkh",
    "wpkh",
    "sh(wpkh)",
    "wsh(multi)",
    "sh(multi)",
    "sh(wsh(multi))",
    "wsh(sortedmulti)",
    "sh(sortedmulti)",
    "sh(wsh(sortedmulti))",
]
TYPES = {"ALL": 1, "NONE": 2, "SINGLE": 3, "ALL|ACP": 0x81, "NONE|ACP": 0x82, "SINGLE|ACP": 0x83, "DEFAULT": None}
REFUSED = "SINGLE without output"  # the row where the crate may refuse: no output of the input's index
COIN = 10000000  # 0.1 per funding output
SPEND, FEE = 5000000, 5000


class Jobs:
    """The `psbt_jobs` binary: one JSON object per line in, one out (`error` and `class` on failure)."""

    def __init__(self):
        self.process = subprocess.Popen([str(JOBS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def __call__(self, **job):
        self.process.stdin.write(json.dumps(job) + "\n")
        self.process.stdin.flush()
        answer = json.loads(self.process.stdout.readline())
        if "error" in answer:
            raise RuntimeError("%s (%s)" % (answer["error"], answer.get("class")))
        return answer


def start_node():
    """The legacy's node controller: a disposable regtest node on the loopback of this namespace."""
    bindir = tempfile.mkdtemp(prefix="specte-core-check-bin-")
    os.symlink(os.environ.get("SPECTE_BITCOIND", shutil.which("bitcoind")), os.path.join(bindir, "bitcoind"))
    os.environ["PATH"] = bindir + os.pathsep + os.environ["PATH"]
    os.environ.update(
        BTC_RPC_USER="bitcoin",
        BTC_RPC_PASSWORD=secrets.token_urlsafe(32),
        BTC_RPC_HOST="127.0.0.1",
        BTC_RPC_PORT="18778",
        BTC_RPC_PROTOCOL="http",
    )
    sys.path.insert(0, str(TESTBED / "test/integration"))  # the legacy: `from util.controller import sim, core`
    import util.controller as controller  # noqa: E402  (read-only use of the legacy's test helper)
    legacy_probe = controller.has_legacy_wallets

    def version_probe(bitcoind, datadir):
        """The legacy's probe reads `Bitcoin Core version v27.1.0` in the answer to `-version`;
        Core 32.1 answers `Bitcoin Core daemon version v32.1.0 bitcoind`. Same question, both
        lines read. A probe that fails still raises."""
        try:
            return legacy_probe(bitcoind, datadir)
        except RuntimeError:
            probe = subprocess.run([bitcoind, "-datadir=%s" % datadir, "-version"], capture_output=True, text=True)
            match = re.search(r"Bitcoin Core daemon version v(\d+)\.", probe.stdout)
            if probe.returncode != 0 or match is None:
                raise
            return int(match.group(1)) <= 27

    controller.has_legacy_wallets = version_probe

    legacy_multi = controller.BitcoinRPC.multi
    legacy_wallet = controller.BitcoinRPC.wallet
    wallet_name = "core-check"

    def multi(self, calls, **kwargs):
        """Core 32.1 leaves `error` out of a JSON-RPC reply that has none; 27.1.0 writes
        `"error": null`. The legacy reads the member in every reply, so it is put back. The
        legacy also funds a wallet of an empty name, which Core 32.1 refuses (`Wallet name
        cannot be empty`): on both versions that name is `wallet_name`."""
        calls = [
            ("createwallet", wallet_name, *call[2:]) if call[:2] == ("createwallet", "") else call for call in calls
        ]
        replies = legacy_multi(self, calls, **kwargs)
        for reply in replies:
            reply.setdefault("error", None)
        return replies

    def wallet(self, name=""):
        return legacy_wallet(self, name or wallet_name)

    controller.BitcoinRPC.multi = multi
    controller.BitcoinRPC.wallet = wallet

    core = controller.BitcoinCore()
    core.start(tempfile.mkdtemp(prefix="specte-core-check-"))
    return core


def b64(raw):
    return base64.b64encode(raw).decode()


def psbt(forms, coins, types, outputs):
    """An unsigned PSBT spending `coins`, built with embit as a coordinator would attach the scripts
    (`forms[i]` is the form of `coins[i]`)."""
    from embit import ec
    from embit.psbt import PSBT, DerivationPath
    from embit.script import Script
    from embit.transaction import Transaction, TransactionInput, TransactionOutput

    vin = [TransactionInput(bytes.fromhex(coin["txid"]), coin["vout"]) for coin in coins]
    vout = [TransactionOutput(value, Script.from_address(address)) for address, value in outputs]
    psbt = PSBT(Transaction(version=2, vin=vin, vout=vout, locktime=0))
    for i, coin in enumerate(coins):
        form, scope = forms[i], psbt.inputs[i]
        redeem = form["redeem_script"]
        segwit = bool(form["witness_script"]) or (
            redeem is not None and Script(bytes.fromhex(redeem)).script_type() in ("p2wpkh", "p2wsh")
        )
        scope.non_witness_utxo = coin["tx"]
        if segwit:
            scope.witness_utxo = TransactionOutput(coin["value"], Script(bytes.fromhex(form["script_pubkey"])))
        if redeem:
            scope.redeem_script = Script(bytes.fromhex(redeem))
        if form["witness_script"]:
            scope.witness_script = Script(bytes.fromhex(form["witness_script"]))
        if types[i] is not None:
            scope.sighash_type = types[i]
        scope.bip32_derivations = {
            ec.PublicKey.parse(bytes.fromhex(pubkey)): DerivationPath(bytes.fromhex(derivation[0]), [0, derivation[1]])
            for pubkey, derivation in zip(form["pubkeys"], form["derivations"])
        }
    return b64(psbt.serialize())


def funding_tx(rpc, txid):
    """The transaction of `sendtoaddress`: a wallet transaction, so the node finds it without -txindex."""
    from embit.transaction import Transaction

    return Transaction.from_string(rpc.gettransaction(txid)["hex"])


def coins_of(rpc, form, txids):
    """The funding outputs: transaction, index and amount for each address of the form."""
    from embit.script import Script

    coins = []
    for index, txid in enumerate(txids):
        tx = funding_tx(rpc, txid)
        wanted = Script.from_address(form[index]["address"])
        vout, output = next((vout, out) for vout, out in enumerate(tx.vout) if out.script_pubkey == wanted)
        coins.append({"txid": txid, "vout": vout, "value": output.value, "tx": tx})
    return coins


def read_compact(raw, position):
    """A compact size at `position` (the encoding of the records the device answers with)."""
    first = raw[position]
    position += 1
    if first < 0xFD:
        return first, position
    width = {0xFD: 2, 0xFE: 4, 0xFF: 8}[first]
    return int.from_bytes(raw[position : position + width], "little"), position + width


def legacy_sign(unsigned, inputs, keys):
    """The legacy's signatures: `PSBTView.sign_input`, the function behind the sign command of the
    device, called the way the recorder calls it (no sighash argument: the PSBT decides). They are
    read from the stream the device hands to the host, records of `0x02 || pubkey` and
    `DER signature || sighash byte`. Returns {input: {pubkey hex: signature hex}}."""
    from embit import bip32, ec
    from embit.psbtview import PSBTView

    view = PSBTView.view(io.BytesIO(base64.b64decode(unsigned)))
    signatures = {}
    for index in inputs:
        stream = io.BytesIO()
        for key in keys:
            root = ec.PrivateKey.from_wif(key["wif"]) if "wif" in key else bip32.HDKey.from_base58(key["key"])
            view.sign_input(index, root, stream, None)
        raw, position, found = stream.getvalue(), 0, {}
        while position < len(raw):
            length, position = read_compact(raw, position)
            record = raw[position : position + length]
            position += length
            length, position = read_compact(raw, position)
            found[record[1:].hex()] = raw[position : position + length].hex()
            position += length
        signatures[index] = found
    return signatures


def merge(text, signatures):
    """The legacy's signatures into the PSBT, as the host merges the answer of the device; where
    both signed the same pubkey the legacy's signature stands."""
    from embit import ec
    from embit.psbt import PSBT

    psbt = PSBT.from_base64(text)
    for index, made in signatures.items():
        for pubkey, signature in made.items():
            psbt.inputs[index].partial_sigs[ec.PublicKey.parse(bytes.fromhex(pubkey))] = bytes.fromhex(signature)
    return b64(psbt.serialize())


def accept(rpc, tx):
    """`testmempoolaccept` of one transaction: Core's script and policy verdict, raw."""
    answer = rpc.testmempoolaccept([tx])[0]
    return {"allowed": bool(answer["allowed"]), "reject": answer.get("reject-reason")}


def judge(rpc, text):
    """Core on a signed PSBT: `finalizepsbt` (its finalizer verifies every signature it uses and
    leaves an input alone whose signature fails) and, once complete, `testmempoolaccept`."""
    finalized = rpc.finalizepsbt(text)
    row = {"complete": bool(finalized.get("complete"))}
    if row["complete"]:
        row.update(accept(rpc, finalized["hex"]), hex=finalized["hex"])
    return row


def pushes(raw):
    """The data pushes of a scriptSig as Core builds them (OP_0 and pushes only)."""
    items, position = [], 0
    while position < len(raw):
        opcode = raw[position]
        position += 1
        if opcode == 0:
            items.append(b"")
        elif opcode <= 75:
            items.append(raw[position : position + opcode])
            position += opcode
        else:
            width = {76: 1, 77: 2, 78: 4}[opcode]
            length = int.from_bytes(raw[position : position + width], "little")
            position += width
            items.append(raw[position : position + length])
            position += length
    return items


def script_of(items):
    """A scriptSig from data pushes."""
    out = b""
    for item in items:
        out += b"\x00" if not item else (bytes([len(item)]) + item if len(item) <= 75 else b"\x4c" + bytes([len(item)]) + item)
    return out


def with_signatures(tx_hex, crate_signed, signatures):
    """The transaction Core built from the crate's PSBT, with the legacy's signatures in place of
    the crate's for the same public keys (the scriptSig and witness items are replaced one by one)."""
    from embit.psbt import PSBT
    from embit.script import Script
    from embit.transaction import Transaction, Witness

    tx = Transaction.from_string(tx_hex)
    psbt = PSBT.from_base64(crate_signed)
    replaced = 0
    for index, made in signatures.items():
        crate = {pub.sec().hex(): sig.hex() for pub, sig in psbt.inputs[index].partial_sigs.items()}
        exchange = {crate[pubkey]: bytes.fromhex(signature) for pubkey, signature in made.items() if pubkey in crate}
        vin = tx.vin[index]
        items = pushes(vin.script_sig.data)
        replaced += sum(item.hex() in exchange for item in items)
        vin.script_sig = Script(script_of([exchange.get(item.hex(), item) for item in items]))
        replaced += sum(item.hex() in exchange for item in vin.witness.items)
        vin.witness = Witness([exchange.get(item.hex(), item) for item in vin.witness.items])
    return tx.serialize().hex(), replaced


def union(texts):
    """One PSBT from parts that signed different inputs."""
    from embit.psbt import PSBT

    psbt = PSBT.from_base64(texts[0])
    for text in texts[1:]:
        for index, scope in enumerate(PSBT.from_base64(text).inputs):
            psbt.inputs[index].partial_sigs.update(scope.partial_sigs)
    return b64(psbt.serialize())


def lanes_for(count, index=None):
    """Which inputs the legacy signs; the crate signs the others."""
    if index is None:
        return [("legacy input 0", [0])] + [("legacy input %d" % i, [i]) for i in range(1, count)] + [
            ("legacy everywhere", list(range(count)))
        ]
    return [("legacy at input %d" % index, [index])]


def both_ways(rpc, jobs, unsigned, full, reference, legacy_keys, lanes):
    """Each lane: the legacy signs the inputs of the lane; its signatures stand over the crate's
    for the same public keys (`full` is the crate on every input). Two answers from Core:
    `finalizepsbt` on the merged PSBT, and `testmempoolaccept` on the transaction Core built
    from `full` with the legacy's signatures put into it. `replaced` is how many of the
    crate's signatures the legacy's took the place of in that transaction."""
    rows = {}
    for name, mine in lanes:
        try:
            made = legacy_sign(unsigned, mine, legacy_keys)
            row = dict(judge(rpc, merge(full, made)), signatures=sum(len(sigs) for sigs in made.values()))
            if row["signatures"] and reference.get("complete"):
                tx, replaced = with_signatures(reference["hex"], full, made)
                row["replaced"] = replaced
                if replaced:
                    row["in_transaction"] = accept(rpc, tx)
            rows[name] = row
        except RuntimeError as error:
            rows[name] = {"error": str(error)[:300]}
    return rows


def unsigned_inputs(text):
    from embit.psbt import PSBT

    return len(PSBT.from_base64(text).inputs)


def check(rpc, jobs, forms, coins, types, outputs, signers, legacy_keys, label):
    """One PSBT of the form: the crate alone (Core must agree with its finalization and accept its
    transaction), then the legacy lane by lane."""
    row = {"form": forms[0]["form"], "type": label, "types": types}
    unsigned = psbt(forms, coins, types, outputs)
    signed = {}
    try:
        signed = jobs(cmd="sign", psbt=unsigned, keys=signers)
        row["crate"] = judge(rpc, signed["psbt"])
        finalized = jobs(cmd="finalize", psbt=signed["psbt"])
        crate_tx = jobs(cmd="extract", psbt=finalized["psbt"])["tx"]
        row.update(signatures=signed["signed"], finalized=finalized["psbt"])
        row["crate"]["equal"] = row["crate"].get("hex") == crate_tx
        row["crate"]["own_finalized_accepted"] = accept(rpc, crate_tx)
    except RuntimeError as error:
        row["crate"] = {"error": str(error)[:300]}
    row["legacy"] = both_ways(rpc, jobs, unsigned, signed.get("psbt"), row["crate"], legacy_keys, lanes_for(len(coins)))
    return row


def single_check(rpc, jobs, case, roots):
    """A call the recorder kept: the transaction layout of the legacy call over real coins (same
    scripts, key paths, sighash types, outputs and amounts; only the prevouts are new), the legacy
    on the input of the call, the crate on the rest."""
    from embit.networks import NETWORKS
    from embit.psbt import PSBT
    from embit.transaction import Transaction, TransactionInput, TransactionOutput

    original = PSBT.from_base64(case["given"]["psbt_base64"])
    index = case["given"]["input"]
    txids = [
        rpc.sendtoaddress(scope.utxo.script_pubkey.address(NETWORKS["regtest"]), scope.utxo.value / 100000000)
        for scope in original.inputs
    ]
    rpc.mine(1)
    coins = []
    for scope, txid in zip(original.inputs, txids):
        funding = funding_tx(rpc, txid)
        vout, output = next((vout, out) for vout, out in enumerate(funding.vout) if out.script_pubkey == scope.utxo.script_pubkey)
        coins.append((txid, vout, funding, output.value))
    psbt = PSBT(
        Transaction(
            version=original.tx.version,
            vin=[TransactionInput(bytes.fromhex(txid), vout) for txid, vout, _, _ in coins],
            vout=original.tx.vout,
            locktime=original.tx.locktime,
        )
    )
    for scope, old, (_, _, funding, value) in zip(psbt.inputs, original.inputs, coins):
        if old.non_witness_utxo is not None:
            scope.non_witness_utxo = funding
        if old.witness_utxo is not None:
            scope.witness_utxo = TransactionOutput(value, old.utxo.script_pubkey)
        scope.redeem_script, scope.witness_script = old.redeem_script, old.witness_script
        scope.bip32_derivations, scope.sighash_type = old.bip32_derivations, old.sighash_type
    unsigned = b64(psbt.serialize())
    keys = case["given"]["keys"]
    row = {
        "reason": case["reason"],
        "tags": case["tags"],
        "input": index,
        "layout": "%d inputs, %d outputs, sighash %s" % (len(psbt.inputs), len(psbt.tx.vout), sorted({scope.sighash_type for scope in psbt.inputs})),
        "recorded": case["signatures"],
        "legacy": {},
    }
    # the crate's reference transaction must use the legacy's key: on an input of the wallet
    # the crate signs with the wallet's root and the first cosigner only (the second cosigner
    # could let Core skip the legacy's key in a 2-of-3), on a foreign input with both cosigners
    from embit import bip32

    fingerprint = bip32.HDKey.from_base58(roots["root"]).my_fingerprint
    own = [i for i, old in enumerate(original.inputs) if any(d.fingerprint == fingerprint for d in old.bip32_derivations.values())]
    rest = [i for i in range(len(coins)) if i not in own]
    try:
        parts = [jobs(cmd="sign", psbt=unsigned, keys=[roots["root"], roots["cosigner"]], inputs=own)["psbt"]]
        if rest:
            parts.append(jobs(cmd="sign", psbt=unsigned, keys=[roots["cosigner"], roots["outsider"]], inputs=rest)["psbt"])
        full = union(parts)
        row["crate"] = judge(rpc, full)
    except RuntimeError as error:
        row["crate"] = {"error": str(error)[:300]}
        full = None
    lanes = lanes_for(len(coins), index)
    if "key" in keys[0]:
        lanes.append(("legacy everywhere", list(range(len(coins)))))
    row["legacy"] = both_ways(rpc, jobs, unsigned, full, row["crate"], keys, lanes)
    return row


def said(verdict):
    """One line of what Core said about a lane."""
    if "error" in verdict:
        return "no transaction: %s" % verdict["error"]
    if not verdict.get("signatures"):
        return "the legacy made no signature"
    if "in_transaction" not in verdict:
        return "no transaction of the crate to put it in"
    in_transaction = verdict["in_transaction"]
    put = "in the transaction: allowed" if in_transaction["allowed"] else "in the transaction: rejected (%s)" % in_transaction["reject"]
    return "finalizepsbt: %s; %s" % ("complete" if verdict["complete"] else "incomplete", put)


def lane_kind(verdict):
    if "error" in verdict or not verdict.get("signatures") or "in_transaction" not in verdict:
        return "no verdict"
    return "allowed" if verdict["in_transaction"]["allowed"] else "rejected"


def main():
    if "--inside" not in sys.argv:
        os.execv(str(ROOT / "tools/netns-exec"), ["netns-exec", sys.executable, __file__, "--inside"])
    started = time.time()
    jobs = Jobs()
    accounts = jobs(cmd="accounts", mnemonic=MNEMONIC, coin=1)["accounts"]
    core = start_node()
    rpc = core.rpc
    version = rpc.getnetworkinfo()["subversion"]
    print("node:", version, flush=True)
    rows, singles = [], []
    try:
        forms = []
        for name in FORMS:
            at = [jobs(cmd="address", form=name, xpubs=[a["xpub"] for a in accounts], index=i) for i in (0, 1)]
            for item in at:
                item["form"] = name
            forms.append(at)
        txids = [rpc.sendtoaddress(at[i]["address"], COIN / 100000000) for at in forms for i in (0, 1)]
        rpc.mine(1)
        destination = rpc.getnewaddress()
        outputs = [(destination, SPEND), (rpc.getnewaddress(), 2 * COIN - SPEND - FEE)]
        signers = [accounts[0]["xprv"], accounts[1]["xprv"], accounts[2]["xprv"]]
        legacy_keys = [{"key": xprv} for xprv in signers]
        for at in forms:
            coins = coins_of(rpc, at, txids[:2])
            txids = txids[2:]
            for label, sighash in TYPES.items():
                rows.append(check(rpc, jobs, at, coins, [sighash, sighash], outputs, signers, legacy_keys, label))
            rows.append(check(rpc, jobs, at, coins, [1, 3], [(destination, 2 * COIN - FEE)], signers, legacy_keys, REFUSED))
            row = check(rpc, jobs, at, coins, [1, 1], outputs, signers, legacy_keys, "broadcast")
            try:
                row["txid"] = rpc.sendrawtransaction(row["crate"]["hex"])
            except Exception as error:
                row["txid"] = None
                row["broadcast_error"] = str(error)[:300]
            rows.append(row)
        rpc.mine(1)
        if SINGLE.exists():
            cases = json.loads(SINGLE.read_text())
            for case in cases["cases"]:
                singles.append(single_check(rpc, jobs, case, cases["roots"]))
    finally:
        core.shutdown()

    def crate_ok(row):
        return bool(
            row["crate"].get("allowed")
            and row["crate"].get("equal")
            and row["crate"].get("own_finalized_accepted", {}).get("allowed")
            and row["signatures"] > 0
        )

    legacy_lanes = [(row, name, verdict) for row in rows for name, verdict in row["legacy"].items()]
    kinds = Counter((row["type"], name, lane_kind(verdict)) for row, name, verdict in legacy_lanes)
    rejected = Counter(
        (row["form"], row["type"], name, verdict["in_transaction"]["reject"])
        for row, name, verdict in legacy_lanes
        if lane_kind(verdict) == "rejected"
    )
    single_lanes = [(row, name, verdict) for row in singles for name, verdict in row["legacy"].items()]
    summary = {
        "version": version,
        "rows": len(rows),
        "crate_ok": sum(crate_ok(row) for row in rows),
        "crate_complete": sum(bool(row["crate"].get("complete")) for row in rows),
        "crate_equal": sum(bool(row["crate"].get("equal")) for row in rows),
        "crate_refused": sum("error" in row["crate"] for row in rows),
        "crate_finalizer_incomplete": sum(row["crate"].get("complete") is False for row in rows),
        "single_without_output": "%d of %d rows signed by the crate and accepted" % (sum(crate_ok(row) for row in rows if row["type"] == REFUSED), sum(row["type"] == REFUSED for row in rows)),
        "broadcast": sum(bool(row.get("txid")) for row in rows),
        "legacy_lanes": len(legacy_lanes),
        "legacy_allowed": sum(lane_kind(verdict) == "allowed" for _, _, verdict in legacy_lanes),
        "legacy_rejected": sum(lane_kind(verdict) == "rejected" for _, _, verdict in legacy_lanes),
        "legacy_no_verdict": sum(lane_kind(verdict) == "no verdict" for _, _, verdict in legacy_lanes),
        "legacy_finalizer_incomplete": sum(verdict.get("complete") is False for _, _, verdict in legacy_lanes),
        "single_cases": len(singles),
        "single_allowed": sum(lane_kind(verdict) == "allowed" for _, _, verdict in single_lanes),
        "single_rejected": sum(lane_kind(verdict) == "rejected" for _, _, verdict in single_lanes),
        "seconds": round(time.time() - started, 1),
    }
    for row in rows:
        row["crate"].pop("hex", None)
        for verdict in row["legacy"].values():
            verdict.pop("hex", None)
    for row in singles:
        row["crate"].pop("hex", None)
        for verdict in row["legacy"].values():
            verdict.pop("hex", None)
    RESULT.write_text(json.dumps({"summary": summary, "rows": rows, "single_cases": singles}, indent=1, default=str))
    print(json.dumps(summary))
    print("crate, per form: ok / refused (no transaction) / FAILED")
    for name in FORMS:
        mine = [row for row in rows if row["form"] == name]
        print(
            "  %-22s %d / %d / %d"
            % (name, sum(crate_ok(row) for row in mine), sum("error" in row["crate"] for row in mine), sum(not crate_ok(row) and "error" not in row["crate"] for row in mine))
        )
        if any(not crate_ok(row) for row in mine):
            for row in mine:
                if not crate_ok(row):
                    print("      %s: %s" % (row["type"], json.dumps(row["crate"])[:400]))
    print("legacy lanes, Core's verdict on the transaction with the legacy's signature (allowed / total):")
    for kind in list(TYPES) + [REFUSED, "broadcast"]:
        cells = []
        for lane in ("legacy input 0", "legacy input 1", "legacy everywhere"):
            total = sum(kinds[(kind, lane, state)] for state in ("allowed", "rejected", "no verdict"))
            cells.append("%s %d/%d" % (lane, kinds[(kind, lane, "allowed")], total))
        print("  %-20s %s" % (kind, "   ".join(cells)))
    print("legacy lanes Core rejected (form, type, lane): reason")
    for (form, kind, lane, reason), count in sorted(rejected.items()):
        print("  %-22s %-20s %-18s x%d %s" % (form, kind, lane, count, reason))
    print("SIGHASH_SINGLE calls of the recorder, their layout over real coins:")
    for row in singles:
        form = next((tag for tag in row["tags"] if "(" in tag or tag in FORMS), "?")
        print(
            "  %-16s %-34s input %d, %s | crate on every input: %s"
            % (form, row["reason"], row["input"], row["layout"], "allowed" if row["crate"].get("allowed") else json.dumps(row["crate"])[:200])
        )
        for name, verdict in row["legacy"].items():
            print("      %-22s %s" % (name, said(verdict)))
    if "error" in row["crate"]:
        full = None
    return 0 if summary["crate_ok"] == summary["rows"] and summary["broadcast"] == len(FORMS) else 1


if __name__ == "__main__":
    sys.exit(main())
