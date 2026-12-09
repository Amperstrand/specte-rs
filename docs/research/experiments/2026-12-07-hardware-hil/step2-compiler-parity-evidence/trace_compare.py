#!/usr/bin/env python3
"""Compare the story traces of two runs story by story, with the diff of the harness itself.

usage: trace_compare.py <traces dir of run A> <traces dir of run B> <output.json> [<story id>...]

Both directories come from tools/run_stories.py --out <dir>. A story's verdict is "equal", or
"differ" with the harness's differences, or "shorter in B" when B's trace ends earlier (a story
the board skipped at its first step that needs an SD card) and A goes on from there.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "python"))
from specter_harness.device import diff_traces  # noqa: E402


def traces(directory: Path) -> dict[str, tuple[str, list]]:
    out = {}
    for path in sorted(directory.glob("*.json")):
        if path.name.endswith(".layout.json"):
            continue
        data = json.loads(path.read_text())
        out[data["id"]] = (data["target"], data["steps"])
    return out


def main() -> None:
    a_dir, b_dir, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    wanted = set(sys.argv[4:])
    a, b = traces(a_dir), traces(b_dir)
    result = {"a": str(a_dir), "b": str(b_dir), "equal": [], "differ": {}, "shorter_in_b": {}, "only_in_a": [], "only_in_b": []}
    for sid in sorted(a):
        if wanted and sid not in wanted:
            continue
        if sid not in b:
            result["only_in_a"].append(sid)
            continue
        diffs = diff_traces(a[sid][1], b[sid][1])
        if not diffs:
            result["equal"].append(sid)
        elif len(b[sid][1]) < len(a[sid][1]) and all(d.endswith("but the baseline ended") for d in diffs):
            result["shorter_in_b"][sid] = {"steps_a": len(a[sid][1]), "steps_b": len(b[sid][1])}
        else:
            result["differ"][sid] = diffs
    result["only_in_b"] = sorted(set(b) - set(a))
    counts = {k: len(result[k]) for k in ("equal", "differ", "shorter_in_b", "only_in_a", "only_in_b")}
    result["counts"] = counts
    out_path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(f"A {a_dir.name}: {len(a)} traces, target {next(iter(a.values()))[0] if a else '-'}; "
          f"B {b_dir.name}: {len(b)} traces, target {next(iter(b.values()))[0] if b else '-'}")
    print("equal %d, differ %d %s, shorter in B %d %s, only in A %s, only in B %s" % (
        counts["equal"], counts["differ"], list(result["differ"]), counts["shorter_in_b"],
        list(result["shorter_in_b"]), result["only_in_a"], result["only_in_b"]))


if __name__ == "__main__":
    main()
