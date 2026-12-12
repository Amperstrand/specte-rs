#!/usr/bin/env python3
"""What the cards of a run of the story suites hold: read by the DOS tools, checked here.

    SPECTER_LEGACY_ROOT=<the tree of the legacy> .venv/bin/python verify_run.py \
        --keep <where the console kept the cards> --suite recorded --out suite-recorded.json

A run of `tools/run_stories.py` against the loopback console with `--sd IMAGE --sd-keep DIR`
(`run_suites.sh`, in this directory, runs both suites) gives every story a device with a card
of its own: `DIR/images/0002.img` is the card of the first story of the suite, `0003.img` that
of the second, and so on. `0001.img` is the card of the connection that reads the identity of
the board before the first story: nothing is written on it. This script reads each card with `mdir`, `mtype` and `fsck.fat` (`rust/board/tools/sdcard.py`: never
the code of the port), and says of each:

- whether the card is clean (`fsck.fat -n`);
- what it holds: every file, with its size;
- for the stories that save, whether the file is the one the legacy names, alone, and whole in
  its form: the descriptor parses and its checksum is the one BIP-380 gives (`embit` of the
  legacy, under CPython), every extended key decodes (`embit`), with the depth and the index
  BIP-32 gives its derivation, and the mnemonic of BIP-85 is a mnemonic BIP-39 accepts.

The key of a story is made on the device (`Generate new key`), so the bytes cannot be known in
advance here: what a file holds is checked against its form and against the other files of the
same card, not against the key. That the bytes are the legacy's is judged where the key is the
test mnemonic, which is fixed: `rust/board/tools/test_sdcard.py` and the journey of the card
compare every byte with what the legacy's own functions write (`legacy_files.py`).

The words of a mnemonic the device derived are not written anywhere by this script: only
whether they are a valid mnemonic, and how many they are.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[3] / "rust" / "board" / "tools"
sys.path.insert(0, str(TOOLS))
import sdcard  # noqa: E402

# the stories that save, and the form of the name of their file
SAVES = {
    "crawl.013": ("wallet descriptor", re.compile(r"^Default\.json$")),
    "crawl.019": ("mnemonic of BIP-85", re.compile(r"^bip85-[0-9a-f]{8}-mnemonic-12-1\.txt$")),
    "crawl.020": ("one key", re.compile(r"^[0-9a-f]{8}-84h-1h-0h\.txt$")),
    "edge.007": ("one key", re.compile(r"^[0-9a-f]{8}-84h-1h-0h\.txt$")),
    "edge.036": ("every key of the account", re.compile(r"^specter-diy-[0-9a-f]{8}-0-all\.txt$")),
    # the stories of the ways back (#190, spec/stories/ways_back_v1.json): the key is made on
    # the device, the index is typed there, so the form of the name is all that is fixed
    "ways_back.bip85_mnemonic_saved": ("mnemonic of BIP-85", re.compile(r"^bip85-[0-9a-f]{8}-mnemonic-12-1\.txt$")),
    "ways_back.bip85_wif_saved": ("WIF of BIP-85", re.compile(r"^bip85-[0-9a-f]{8}-wif-1\.txt$")),
    "ways_back.bip85_xprv_saved": ("xprv of BIP-85", re.compile(r"^bip85-[0-9a-f]{8}-xprv-1\.txt$")),
    "ways_back.bip85_entropy_saved": ("entropy of BIP-85", re.compile(r"^bip85-[0-9a-f]{8}-hex-32-0\.txt$")),
    "ways_back.mnemonic_saved": ("mnemonic in plaintext", re.compile(r"^[a-z]+\.txt$")),
}
DERIVATIONS = ["84h", "86h", "49h", "44h", "48h", "48h"]
HARDENED = 0x80000000


def stories_of(keep: Path) -> list[str]:
    """The stories of the suite in the order they ran: that of the log of the run."""
    lines = (keep / "run.log").read_text(encoding="utf-8").splitlines()
    summary = next(json.loads(line) for line in reversed(lines) if line.startswith("{"))
    return list(summary["stories"]), summary


def check_file(kind: str, name: str, content: bytes, embit) -> list[str]:
    """What is wrong with a file for its form; empty when nothing is."""
    wrong = []
    try:
        if kind == "wallet descriptor":
            held = json.loads(content)
            if list(held) != ["descriptor", "label"] or held["label"] != "Default":
                wrong.append(f"the object is {list(held)}")
            descriptor = held["descriptor"]
            text, _, checksum = descriptor.partition("#")
            if embit.add_checksum(text) != descriptor:
                wrong.append("the checksum is not the one of BIP-380")
            parsed = embit.Descriptor.from_string(descriptor)
            if str(parsed.branch(0)) + "#" + checksum != descriptor:
                wrong.append("the descriptor is not the first branch of a wallet")
            key = re.search(r"\]([tT]pub[A-Za-z0-9]+|xpub[A-Za-z0-9]+)/0/\*", descriptor)
            if key is None:
                wrong.append("no account key in the descriptor")
            else:
                account = embit.bip32.HDKey.from_string(key.group(1))
                if (account.depth, account.child_number) != (3, HARDENED):
                    wrong.append(f"the account key is at depth {account.depth}, index {account.child_number}")
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
        elif kind == "one key":
            # the text of the screen of the legacy: the origin, then the key in the version
            # SLIP-132 gives its account type (src/apps/xpubs/screens.py:19-24)
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
            shown = re.fullmatch(r"\[([0-9a-f]{8})/84h/1h/0h\]([A-Za-z0-9]+)", content.decode("ascii"))
            if shown is None:
                wrong.append("not [fingerprint/84h/1h/0h]key")
            else:
                account = embit.bip32.HDKey.from_string(shown.group(2))
                if (account.depth, account.child_number, account.is_private) != (3, HARDENED, False):
                    wrong.append("not the public key of an account at depth 3")
                if not shown.group(2).startswith("vpub"):
                    wrong.append("not in the version of BIP-84 on testnet")
                if not name.startswith(shown.group(1)):
                    wrong.append("the fingerprint in the file is not the one in its name")
        elif kind == "every key of the account":
            lines = content.decode("ascii").splitlines()
            if len(lines) != 6 or not content.endswith(b"\n"):
                wrong.append(f"{len(lines)} lines")
            fingerprints = set()
            for line, derivation in zip(lines, DERIVATIONS):
                found = re.fullmatch(r"\[([0-9a-f]{8})/([0-9h/]+)\]([A-Za-z0-9]+)", line)
                if found is None:
                    wrong.append(f"a line is not [fingerprint/path]key: {line[:40]}")
                    continue
                fingerprints.add(found.group(1))
                path = found.group(2).split("/")
                key = embit.bip32.HDKey.from_string(found.group(3))
                if key.is_private or key.depth != len(path) or path[0] != derivation.split("h")[0] + "h":
                    wrong.append(f"the key of {found.group(2)} does not sit where the path says")
                last = int(path[-1].rstrip("h"))
                if key.child_number != (HARDENED if path[-1].endswith("h") else 0) + last:
                    wrong.append(f"the index of the key of {found.group(2)} is {key.child_number}")
            if len(fingerprints) != 1:
                wrong.append(f"{len(fingerprints)} fingerprints in one file")
        elif kind == "mnemonic of BIP-85":
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
            words = content.decode("ascii").split(" ")
            if len(words) != 12 or not embit.bip39.mnemonic_is_valid(" ".join(words)):
                wrong.append(f"{len(words)} words, and not a mnemonic BIP-39 accepts")
        elif kind == "WIF of BIP-85":
            # the first 32 bytes of the entropy of application 2' as a compressed key, with
            # the prefix of main whatever the network of the device (ec.py:129-139)
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
            key = embit.ec.PrivateKey.from_string(content.decode("ascii"))
            if not key.compressed:
                wrong.append("not compressed")
            if key.network is not embit.networks.NETWORKS["main"]:
                wrong.append("not the network of main")
        elif kind == "xprv of BIP-85":
            # the last 32 bytes of the entropy of application 32' are the key and the first
            # 32 its chain code, a master key (bip32.py:94-102)
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
            key = embit.bip32.HDKey.from_string(content.decode("ascii"))
            if (key.is_private, key.depth, key.child_number) != (True, 0, 0):
                wrong.append(f"not a master private key: private {key.is_private}, depth {key.depth}, index {key.child_number}")
            if key.version != embit.networks.NETWORKS["main"]["xprv"]:
                wrong.append("not the version of main")
        elif kind == "entropy of BIP-85":
            # lowercase hex (`hexlify(raw).decode()`, src/apps/bip85.py:168), 32 bytes here
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
            text = content.decode("ascii")
            if not re.fullmatch(r"[0-9a-f]{64}", text):
                wrong.append("not 64 characters of lowercase hex")
        elif kind == "mnemonic in plaintext":
            # the words, and the file is named after the first (src/keystore/ram.py:400-409)
            if content.endswith(b"\n"):
                wrong.append("a newline at the end, where the legacy writes none")
            words = content.decode("ascii").split(" ")
            if not embit.bip39.mnemonic_is_valid(" ".join(words)):
                wrong.append("not a mnemonic BIP-39 accepts")
            if name != words[0] + ".txt":
                wrong.append("the name of the file is not its first word")
    except Exception as error:  # a file that cannot be read as its form is the finding
        wrong.append(f"{type(error).__name__}: {error}")
    return wrong


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--keep", type=Path, required=True, help="where the console kept the cards: DIR/images and DIR/run.log")
    ap.add_argument("--suite", required=True, choices=["recorded", "edges", "wallet_types", "ways_back"])
    ap.add_argument("--out", type=Path, help="the report, as JSON")
    ap.add_argument("--listing", type=Path, help="the listing of every card by mdir, as text")
    args = ap.parse_args()
    import os

    import subprocess

    # the embit of the legacy, under CPython: its keys, its descriptors and its checksum
    root = Path(os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/specter-diy"))
    sys.path.insert(0, str(root / "f469-disco" / "libs" / "common" / "embit" / "src"))
    # the embit of the tree, never one installed on the host (the path is first, and a
    # module of another embit loaded already is dropped)
    for name in [n for n in sys.modules if n == "embit" or n.startswith("embit.")]:
        del sys.modules[name]
    from embit import bip32, bip39, ec, networks  # noqa: E402
    from embit.descriptor import Descriptor  # noqa: E402
    from embit.descriptor.checksum import add_checksum  # noqa: E402

    class Embit:
        pass

    embit = Embit()
    embit.bip32, embit.bip39, embit.ec, embit.networks = bip32, bip39, ec, networks
    embit.Descriptor, embit.add_checksum = Descriptor, add_checksum
    if not Path(bip32.__file__).resolve().is_relative_to(root.resolve()):
        print(f"embit was imported from {bip32.__file__}, not from the tree of the legacy", file=sys.stderr)
        return 2
    order, summary = stories_of(args.keep)
    report = {"suite": args.suite, "passed": summary.get("passed"), "failed": summary.get("failed"), "skipped": summary.get("skipped"),
              "board": summary.get("board"), "stories": []}
    listing = args.listing.open("w", encoding="utf-8") if args.listing else None
    bad = 0
    # the first card is that of the connection which reads the identity of the board: it
    # must be empty, and the first story has the next one
    first = args.keep / "images" / "0001.img"
    if first.is_file() and (sdcard.list_(first) or sdcard.fsck(first)[0]):
        report["the_card_of_the_identity_connection_is_not_empty"] = True
        bad += 1
    for at, story in enumerate(order, 2):
        image = args.keep / "images" / f"{at:04d}.img"
        entry = {"id": story, "card": image.name, "ok": summary["stories"][story].get("ok")}
        if not image.is_file():
            entry["error"] = "no card was kept for this story"
            bad += 1
            report["stories"].append(entry)
            continue
        said = subprocess.run(["mdir", "-i", str(image), "::/"], capture_output=True, text=True).stdout
        if listing is not None:
            listing.write(f"== {story} ({image.name})\n" + "\n".join(said.splitlines()[2:]) + "\n")
        held = sdcard.list_(image)
        code, _ = sdcard.fsck(image)
        entry.update(files=[(one.name, one.size) for one in held], fsck=code)
        kind, form = SAVES.get(story, (None, None))
        wrong = [] if code == 0 else [f"fsck.fat says {code}"]
        if kind is None:
            if held:
                wrong.append(f"the story saves nothing, and the card holds {[one.name for one in held]}")
        else:
            if len(held) != 1 or not form.match(held[0].name):
                wrong.append(f"the file of the legacy is not there alone: {[one.name for one in held]}")
            else:
                wrong += check_file(kind, held[0].name, sdcard.cat(image, held[0].name), embit)
        entry["wrong"] = wrong
        bad += bool(wrong)
        report["stories"].append(entry)
    if listing is not None:
        listing.close()
    report["cards_wrong"] = bad
    if args.out:
        args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    saved = [entry for entry in report["stories"] if entry["id"] in SAVES]
    print(f"{args.suite}: {report['passed']} passed, {report['skipped']} skipped, {report['failed']} failed of {len(order)}; "
          f"card present: {report['board']}; cards wrong: {bad}")
    for entry in saved:
        print(f"  {entry['id']}: {entry.get('files')} {'ok' if not entry.get('wrong') else entry['wrong']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
