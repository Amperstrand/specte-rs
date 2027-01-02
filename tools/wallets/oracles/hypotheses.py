"""The hypotheses: what the explorer offers where the upstream has a scan open.

An exploration by journeys tries the inputs a state *offers* — its rows and the device's
buttons — so it never shows a scan anything but a way out: in the first batch 13 of 14 signing
candidates were unreached because nothing fed a PSBT to an open camera. This module adds, at
every state where a scan is open, a few prepared frames (``frames.py``): each a named hypothesis
about what the upstream does with it — the review screens, the refusal and its reason — which is
the security evidence the lane exists to produce. Where a seed can be entered, it adds the test
phrase and another public phrase as ``mnemonic``.

A candidate is a console command with a ``_why``: ``{"cmd": "scan", "frame": <text>, "_why":
"F1-wpkh"}``. The explorer records ``_why`` on the edge (``"why"``) and strips it before the
command is sent.

Which frames a scan is offered depends on what the scan is for — the *kind* of the scan:

- SeedSigner names its scans (the oracle's ``symbol`` is ``<View>.<Screen>.scan``:
  ``ScanPSBTView``, ``ScanSeedQRView``, ``ScanWalletDescriptorView``, ``ScanAddressView``, or the
  catch-all ``ScanView``);
- Krux's scans all look alike (one ``QRCodeCapture.qr_capture_loop``), so the kind is read from
  the journey: the last row the user chose that names a purpose ("PSBT", "Message", "Wallet
  Descriptor", "Scan Address", "QR Code" under the loader).

The frames are tried in a fixed order per kind, the first the most valuable (a valid PSBT for
the loaded key first), at most ``--frames-per-state`` a state. A passphrase scan is offered
nothing: what it reads becomes a secret of the wallet.
"""

from __future__ import annotations

# the rows and views that open a scan, by kind; the LAST match in the journey wins
KINDS = (
    ("psbt", ("psbt", "transaction")),
    ("policy", ("descriptor", "multisig setup", "wallet policy")),
    ("message", ("message",)),
    ("address", ("address", "addr")),
    ("passphrase", ("passphrase",)),
    ("seed", ("seedqr", "seed qr", "load a seed", "scan a seed", "qr code", "load mnemonic", "mnemonic")),
)
VIEWS = {"psbt": ("ScanPSBTView",), "policy": ("ScanWalletDescriptorView", "VerifyMultisigWalletDescriptorView"),
         "address": ("ScanAddressView", "AddressVerificationStartView"), "seed": ("ScanSeedQRView",)}

ORDER = {
    "psbt": ("F1-wpkh", "F2-other", "F3-garbage", "F4-highfee", "F5-truncated", "F4-no-utxo", "F1-pkh", "F4-unverified",
             "F7-seedqr", "F6-policy"),
    "seed": ("F7-seedqr", "F9-words", "F7-seedqr-other", "F7-compact", "F9-words-other", "F3-garbage", "F1-wpkh",
             "F6-policy"),
    "policy": ("F6-policy", "F3-garbage", "F1-wpkh", "F7-seedqr", "F8-signmessage", "F2-other"),
    "message": ("F8-signmessage", "F3-garbage", "F1-wpkh", "F7-seedqr", "F6-policy", "F2-other"),
    "address": ("F3-garbage", "F1-wpkh", "F7-seedqr", "F6-policy", "F8-signmessage", "F2-other"),
    "generic": ("F1-wpkh", "F7-seedqr", "F6-policy", "F8-signmessage", "F3-garbage", "F2-other"),
    "passphrase": (),
}
DEFAULT_PER_STATE = 6
# the frames that are a seed, tried as `mnemonic` where a seed is entered (the oracle enters it by the upstream's own way)
WORDS = (("F9-words",), ("F9-words-other",))


def scan_open(obs: dict) -> bool:
    """A capture waiting for the camera: both oracles mark it ``oracle.poll == "camera"``."""
    o = obs.get("oracle")
    return isinstance(o, dict) and o.get("poll") == "camera"


def scan_kind(obs: dict, st: dict | None) -> str:
    """What the open scan is for (see the module)."""
    sym = str((obs.get("oracle") or {}).get("symbol") or "")
    for kind, views in VIEWS.items():
        if any(("." + v + ".") in sym or sym.startswith(v + ".") for v in views):
            return kind
    journey = (st or {}).get("journey") or []
    for cmd in reversed([c for c in journey if isinstance(c, dict) and c.get("cmd") == "click"]):
        text = str(cmd.get("text") or "").lower()
        for kind, words in KINDS:
            if any(w in text for w in words):
                return kind
    return "generic"


def seed_entry(obs: dict) -> bool:
    """A menu where a seed is entered: Krux's loader (its "QR Code" row), SeedSigner's "Load a seed"."""
    o = obs.get("oracle") or {}
    sym, items = str(o.get("symbol") or ""), [str(i).lower() for i in (o.get("items") or [])]
    if "MnemonicLoader" in sym and any("qr code" in i for i in items):
        return True
    return "LoadSeedView" in sym and any("scan a seedqr" in i or "enter 12-word seed" in i for i in items)


def load(wallet: str, corpus: dict, per_state: int = DEFAULT_PER_STATE):
    """``extra(obs, st) -> list[cmd]`` for ``wallet`` on the frame corpus; ``extra.takes_state``
    tells the explorer the hook wants the state (its journey), not the observation alone."""
    by_id = {f["id"]: f for f in corpus.get("frames", [])}
    per_state = max(0, int(per_state))

    def extra(obs: dict, st: dict | None = None) -> list[dict]:
        out: list[dict] = []
        if scan_open(obs):
            kind = scan_kind(obs, st)
            offered = [by_id[fid] for fid in ORDER.get(kind, ORDER["generic"]) if fid in by_id]   # what the corpus holds,
            for f in offered[:per_state]:                                                       # in its order, then the cap
                out.append({"cmd": "scan", "frame": f["text"], "_why": f["id"]})
        elif seed_entry(obs):
            for group in WORDS:
                f = by_id.get(group[0])
                if f is not None:
                    out.append({"cmd": "mnemonic", "value": f["text"], "_why": f["id"]})
        return out

    extra.takes_state = True
    extra.wallet = wallet
    return extra
