"""The cache of what was measured: the facts of a screen, under the digest of all they were computed from.

Comparing 1,700 screens is ten minutes of measures on images; when the tooling changes and
the captures do not, a second comparison measures the same screens again for nothing. So
the facts of a screen (the pixels, the elements, the colours, the legibility, the meanings)
are kept under a key made of the two captures, their snapshots, the two of the repeat, the
policy and the code that measures. The class, the findings and the record are made every
time from the facts: a change of the classifier or of the policy's words costs nothing.

Nothing in the cache is invalidated: a key names its value, and what changed has another
key. What no run names any more is removed by `prune`.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "facts/1"
CODE = ("metrics.py", "semantics.py", "compare.py", "tree.py")     # what makes the facts a cache entry holds
LIBRARIES = ("numpy", "pixelmatch", "scikit-image", "scipy", "Pillow")
_DIGEST: dict = {}


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def thresholds(policy_doc: dict) -> dict:
    """The policy without its words: the `why` of a key does not change a measure."""
    def strip(node):
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k != "why" and not k.startswith("why_")}
        if isinstance(node, list):
            return [strip(v) for v in node]
        return node

    return strip(policy_doc)


def tool_digest() -> str:
    """The code that measures, and the libraries it measures with."""
    if "tool" not in _DIGEST:
        h = hashlib.sha256()
        for name in CODE:
            h.update((ROOT / "tools" / "visual" / name).read_bytes())
        for lib in LIBRARIES:
            try:
                h.update(f"{lib}={metadata.version(lib)}".encode())
            except metadata.PackageNotFoundError:
                h.update(f"{lib}=?".encode())
        _DIGEST["tool"] = h.hexdigest()
    return _DIGEST["tool"]


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class FactsCache:
    """`<build>/visual/cache/facts/<two letters>/<key>.json`; `None` as a directory switches it off."""

    def __init__(self, root: Path | None):
        self.root = Path(root) if root else None
        self.reads = True                                   # a run that trusts nothing of it reads nothing (and still writes)
        self.hits = 0
        self.misses = 0

    def key(self, *parts) -> str:
        return digest([VERSION, tool_digest(), *parts])

    def get(self, key: str) -> dict | None:
        if self.root is None or not self.reads:
            return None
        path = self.root / key[:2] / f"{key}.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text())
        except ValueError:
            path.unlink(missing_ok=True)
            return None

    def put(self, key: str, value: dict) -> None:
        if self.root is None:
            return
        path = self.root / key[:2] / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)


def prune(root: Path, keep: set[str]) -> dict:
    """Remove what no run names; says how much."""
    removed, kept = 0, 0
    for path in sorted(Path(root).glob("*/[0-9a-f]*.json")):
        if path.stem in keep:
            kept += 1
        else:
            path.unlink()
            removed += 1
    return {"kept": kept, "removed": removed}
