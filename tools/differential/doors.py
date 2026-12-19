"""Which requests of a host never reach the two doors of a mnemonic on the device.

The doors are asked by `Specter.process_host_request` (src/specter.py:679-729): the USB
host hands it every request but an empty one, and it asks the apps of the device first.
Only a request no app claims falls to `maybe_import_mnemonic` (:650-677), the import door;
a `bip39:` one is the backup app's (src/apps/backup.py).

What claims a request is restated here from the source at `fa39eb7`, so that the generator
of the two kinds (`orchestrator.py`) makes none such and the oracle (`mp_oracle.py`) is
not asked one: its stand-in Specter holds the backup app alone.

The MicroPython of the oracle reads this module too: no syntax it has not.
"""

# the `prefixes` of the apps (src/apps/__init__.py names the apps): the first word of the
# request when there is one (`get_prefix`, src/app.py:36-46)
PREFIXED = {
    b"getrandom": "getrandom",
    b"fingerprint": "xpubs",
    b"xpub": "xpubs",
    b"getlabel": "label",
    b"setlabel": "label",
    b"signmessage": "signmessage",
    b"slip77": "blindingkeys",
    b"addwallet": "wallets",
    b"sign": "wallets",
    b"showaddr": "wallets",
    b"listwallets": "wallets",
    b"addasset": "wallets",
    b"dumpassets": "wallets",
}

# what the wallets app reads in a request without a command word (`parse_stream`,
# src/apps/wallets/manager.py:170-203): a marker in its first 40 bytes, unless what
# stands beside it is there; and how the compatibility app knows its files
# (`can_process`, src/apps/compatibility.py:88-100): their first 16 bytes
SHAPES = [
    (b"UR:BYTES/", None),
    (b"psbt\xff", None),
    (b"cHNi", None),
    (b"&", b"?"),
    (b"tr(", b"?"),
    (b"wsh(", b"?"),
    (b"sh(", b"?"),
    (b"bitcoin:", None),
    (b"BITCOIN:", None),
    (b"index=", None),
]
STARTS = (b"{", b"#", b"Name:")

# the USB host answers an empty request itself, an empty line, and asks no app
# (`process_command`, src/hosts/usb.py:70-73)
EMPTY_REQUEST = "the USB host"


def claimed_elsewhere(request: bytes):
    """What answers the request before a door of a mnemonic could: the name of the app of
    the device that claims it, `EMPTY_REQUEST` for an empty request, or None where the
    request is a door's."""
    if not request:
        return EMPTY_REQUEST
    twenty = request[:20]
    if b" " in twenty:
        prefix = twenty.split(b" ")[0]
    elif len(twenty) < 20:
        prefix = twenty
    else:
        prefix = None
    head = request[:40]
    # the compatibility app asks no prefix: the first 16 bytes say it
    for start in STARTS:
        if head[:16].startswith(start):
            return "compatibility"
    # with a first word that is no command, the wallets app claims nothing more
    # (`parse_stream` returns before it reads the shape)
    if prefix is not None:
        return PREFIXED.get(prefix)
    for marker, beside in SHAPES:
        if marker in head and (beside is None or beside not in head):
            return "wallets"
    return None
