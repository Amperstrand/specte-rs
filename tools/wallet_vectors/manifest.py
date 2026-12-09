#!/usr/bin/env python3
"""Count the vectors under vectors/ and write vectors/manifest.json.

  python3 tools/wallet_vectors/manifest.py [--root vectors]

Every JSON file with a `vectors` list is read (manifest.json itself is skipped, it has
none). The manifest carries the counts per kind, per source and per kind and source, the
SHA-256 of every file, and it fails when two vectors share an id.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def name_of(vector):
    source = vector["source"]
    return f"{source['repo']}@{source['commit'][:12]}:{source['path']}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default="vectors", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()

    per_kind = Counter()
    per_source = Counter()
    per_kind_source = Counter()
    per_pass = Counter()
    files = []
    ids = Counter()
    for path in sorted(root.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        vectors = data.get("vectors")
        if vectors is None:
            continue
        kinds = Counter()
        sources = Counter()
        for vector in vectors:
            kind = vector["kind"]
            source = name_of(vector)
            per_kind[kind] += 1
            per_source[source] += 1
            per_kind_source[(kind, source)] += 1
            per_pass[path.relative_to(root).parts[0]] += 1
            kinds[kind] += 1
            sources[source] += 1
            ids[vector["id"]] += 1
        files.append(
            {
                "path": str(path.relative_to(root)),
                "vectors": len(vectors),
                "kinds": dict(sorted(kinds.items())),
                "sources": dict(sorted(sources.items())),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    duplicates = sorted(vid for vid, count in ids.items() if count > 1)
    if duplicates:
        sys.exit(f"duplicate vector ids: {duplicates}")
    if not files:
        sys.exit(f"no vector file under {root}")

    manifest = {
        "schema": 1,
        "total": sum(per_kind.values()),
        "with_reject": sum(1 for f in files for _ in [0]) and None,
        "per_pass": dict(sorted(per_pass.items())),
        "per_kind": dict(sorted(per_kind.items())),
        "per_source": dict(sorted(per_source.items())),
        "per_kind_and_source": [
            {"kind": kind, "source": source, "count": count}
            for (kind, source), count in sorted(per_kind_source.items())
        ],
        "files": files,
    }
    rejects = Counter()
    for entry in files:
        for vector in json.loads((root / entry["path"]).read_text(encoding="utf-8"))["vectors"]:
            if "reject" in vector["compare"]:
                rejects[entry["path"]] += 1
    manifest["with_reject"] = sum(rejects.values())
    out = root / "manifest.json"
    out.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(
        f"{out}: {manifest['total']} vectors in {len(files)} files, "
        f"{manifest['with_reject']} of them reject vectors"
    )
    for kind, count in manifest["per_kind"].items():
        print(f"  {kind}: {count}")


if __name__ == "__main__":
    main()
