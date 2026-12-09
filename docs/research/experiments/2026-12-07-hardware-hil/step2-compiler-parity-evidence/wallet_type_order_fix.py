#!/usr/bin/env python3
"""The wallet-type order of the legacy application, made the same on every MicroPython build.

`create_wallet` (src/apps/xpubs/xpubs.py) fills an OrderedDict from a dict literal and lists what
is left after the recommended type is popped. The order of that list depends on the compiler:
the literal's order where the OrderedDict constructor is a special case of the compiler (the unix
build, MICROPY_PY_COLLECTIONS_ORDEREDDICT), the hash table's order where it is not (bin/mpy-cross,
the board). A list of pairs has one order everywhere.

usage: wallet_type_order_fix.py <legacy repo> [--apply <worktree>] [--out <dir>]

For every lineage of the repository that has the literal (named in LINEAGES) the patch is
written to <out>, and checked to apply to the file of that lineage's commit with `patch
--dry-run`. --apply changes the file of the worktree in place (nothing is committed).
"""

from __future__ import annotations

import argparse
import difflib
import subprocess
import tempfile
from pathlib import Path

FILE = "src/apps/xpubs/xpubs.py"

LITERAL = '''        descriptors = OrderedDict({
            "zpub": ("wpkh(%s%s/{0,1}/*)" % (prefix, xpub), "Native Segwit"),
            "ypub": ("sh(wpkh(%s%s/{0,1}/*))" % (prefix, xpub), "Nested Segwit"),
            "legacy": ("pkh(%s%s/{0,1}/*)" % (prefix, xpub), "Legacy"),
            "taproot": ("tr(%s%s/{0,1}/*)" % (prefix, xpub), "Taproot"),
            # multisig is not supported yet - requires cosigners app
        })
'''
PAIRS = '''        descriptors = OrderedDict([
            ("zpub", ("wpkh(%s%s/{0,1}/*)" % (prefix, xpub), "Native Segwit")),
            ("ypub", ("sh(wpkh(%s%s/{0,1}/*))" % (prefix, xpub), "Nested Segwit")),
            ("legacy", ("pkh(%s%s/{0,1}/*)" % (prefix, xpub), "Legacy")),
            ("taproot", ("tr(%s%s/{0,1}/*)" % (prefix, xpub), "Taproot")),
            # multisig is not supported yet - requires cosigners app
        ])
'''
LITERAL_1105 = '''        descriptors = OrderedDict({
            "zpub": ("wpkh(%s%s/{0,1}/*)" % (prefix, xpub), "Native Segwit"),
            "ypub": ("sh(wpkh(%s%s/{0,1}/*))" % (prefix, xpub), "Nested Segwit"),
            "legacy": ("pkh(%s%s/{0,1}/*)" % (prefix, xpub), "Legacy"),
            # multisig is not supported yet - requires cosigners app
        })
'''
PAIRS_1105 = '''        descriptors = OrderedDict([
            ("zpub", ("wpkh(%s%s/{0,1}/*)" % (prefix, xpub), "Native Segwit")),
            ("ypub", ("sh(wpkh(%s%s/{0,1}/*))" % (prefix, xpub), "Nested Segwit")),
            ("legacy", ("pkh(%s%s/{0,1}/*)" % (prefix, xpub), "Legacy")),
            # multisig is not supported yet - requires cosigners app
        ])
'''
LINEAGES = {
    "master": (LITERAL, PAIRS, ["origin/master", "amperstrand/master", "docs/roadmap", "hil-spike/trace-console"]),
    "v1.10.5": (LITERAL_1105, PAIRS_1105, ["rebase-upstream-v1.10.5", "feature/hil"]),
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def fixed(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"the literal is not there once: found {text.count(old)}")
    return text.replace(old, new)


def dry_run(original: str, patch: str) -> None:
    """`patch --dry-run` of the patch on the original file, in an empty directory."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / FILE).parent.mkdir(parents=True)
        (root / FILE).write_text(original)
        r = subprocess.run(["patch", "-p1", "--dry-run", "--forward"], input=patch, cwd=tmp,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"the patch does not apply: {r.stdout}\n{r.stderr}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("repo", type=Path)
    ap.add_argument("--apply", type=Path, help="worktree whose file is changed in place")
    ap.add_argument("--out", type=Path, default=Path("."))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (old, new, refs) in LINEAGES.items():
        first = None
        for ref in refs:
            original = git(args.repo, "show", f"{ref}:{FILE}")
            after = fixed(original, old, new)
            patch = "".join(difflib.unified_diff(original.splitlines(True), after.splitlines(True),
                                                 f"a/{FILE}", f"b/{FILE}"))
            dry_run(original, patch)
            if first is None:
                first = patch
            elif patch != first:
                raise SystemExit(f"the patch of {ref} differs from the one of {refs[0]}")
            print(f"{ref:24} {git(args.repo, 'rev-parse', '--short=12', ref)}  applies")
        path = args.out / f"fix-wallet-type-order{'-v1.10.5' if name != 'master' else ''}.patch"
        path.write_text(first)
        print(f"wrote {path} ({len(first.splitlines())} lines)")
    if args.apply is not None:
        target = args.apply / FILE
        text = target.read_text()
        for old, new, _ in LINEAGES.values():
            if old in text:
                target.write_text(fixed(text, old, new))
                print(f"applied to {target}")
                break
        else:
            raise SystemExit(f"the literal is not in {target}")


if __name__ == "__main__":
    main()
