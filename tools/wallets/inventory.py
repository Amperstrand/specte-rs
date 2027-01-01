"""The catalogue of a wallet, written from its upstream tree, or the tree checked against it.

``build(wallet, root)`` runs the wallet's profile over the upstream at ``root``; ``check`` builds
it again and compares it with the file on the tree: the pin the checkout is at, the digest of the
tree, and every record by id (added, removed, changed).

Where the upstream is: ``--upstream-root``, else ``SPECTE_UPSTREAM_ROOT``, else
``~/.cache/specte-rs/upstreams/<wallet>`` (read once per host, docs/wallets.md).
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalogue  # noqa: E402
from profiles import krux, seedsigner, specter  # noqa: E402

PROFILES = {"krux": krux, "seedsigner": seedsigner, "specter": specter}   # by the profile a card names
DEFAULT_ROOT = Path.home() / ".cache" / "specte-rs" / "upstreams"


class UpstreamMissing(Exception):
    pass


def upstream_root(wallet: str, override: str | Path | None = None) -> Path:
    import os

    root = Path(override or os.environ.get("SPECTE_UPSTREAM_ROOT") or DEFAULT_ROOT)
    path = root / wallet
    if not (path.exists() and (path / "src").is_dir()):
        raise UpstreamMissing(
            f"the upstream of {wallet} is not at {path}: give --upstream-root DIR (DIR/{wallet}/src), or fetch it once per "
            f"host: git clone <repository of its card> {path} && git -C {path} checkout --detach <commit of its card>")
    return path


def tree_identity(root: Path, sources: str) -> dict:
    """What the tree is, without a path of the host: a digest over every file of ``sources``, and
    what git says of it when it is a checkout (an exported tree has no git: ``git_head`` is null)."""
    base = Path(root) / sources
    h = hashlib.sha256()
    files = 0
    for f in sorted(p for p in base.rglob("*") if p.is_file()):
        if "__pycache__" in f.parts or f.suffix in (".pyc",):
            continue
        h.update(f.relative_to(root).as_posix().encode())
        h.update(b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
        files += 1
    head, clean = None, None
    if (Path(root) / ".git").exists():
        try:
            head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
            status = subprocess.run(["git", "--no-optional-locks", "-C", str(root), "status", "--porcelain"], capture_output=True,
                                    text=True, check=True).stdout
            clean = not status.strip()
        except (subprocess.CalledProcessError, OSError):
            pass
    return {"tree_digest": h.hexdigest()[:16], "tree_files": files, "git_head": head, "git_clean": clean}


def build(wallet: str, root: Path, cards: dict | None = None) -> dict:
    cards = cards or catalogue.load_cards()
    card = cards["wallets"][wallet]
    profile = PROFILES[card["profile"]]
    return profile.build(Path(root), card, tree_identity(Path(root), card["sources"]))


def write(cat: dict) -> Path:
    path = catalogue.catalogue_path(cat["wallet"])
    catalogue.dump(path, cat)
    return path


def check(wallet: str, root: Path, cards: dict | None = None) -> tuple[bool, list[str]]:
    """The catalogue on the tree against the tree it was made from."""
    cards = cards or catalogue.load_cards()
    lines: list[str] = []
    path = catalogue.catalogue_path(wallet)
    if not path.exists():
        return False, [f"{wallet}: no catalogue at {path.relative_to(catalogue.ROOT)}"]
    filed = json_load(path)
    problems = catalogue.validate(filed, cards)
    lines += problems
    fresh = build(wallet, root, cards)
    card = cards["wallets"][wallet]
    head = fresh["upstream"].get("git_head")
    if head is not None and head != card["commit"]:
        lines.append(f"{wallet}: the checkout is at {head}, the card names {card['commit']}")
    if fresh["upstream"]["git_clean"] is False:
        lines.append(f"{wallet}: the checkout has uncommitted changes")
    if filed.get("upstream", {}).get("tree_digest") != fresh["upstream"]["tree_digest"]:
        lines.append(f"{wallet}: the tree digest changed: {filed.get('upstream', {}).get('tree_digest')} -> {fresh['upstream']['tree_digest']}")
    d = catalogue.diff(filed, fresh)
    for name, part in d.items():
        for kind in ("added", "removed", "changed"):
            for rid in part[kind]:
                lines.append(f"{wallet}: {name} {kind}: {rid}")
    return not lines, lines


def json_load(path: Path) -> dict:
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))
