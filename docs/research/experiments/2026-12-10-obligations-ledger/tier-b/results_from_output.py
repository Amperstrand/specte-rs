#!/usr/bin/env python3
"""`results.json` of tier B from the output.xml of the Robot runs (the obligations ledger, #145).

  .venv/bin/python docs/research/experiments/2026-12-10-obligations-ledger/tier-b/results_from_output.py \\
      generated build/obligations/robot-tier-b-generated/output.xml \\
      nightly build/obligations/robot-tier-b-nightly/output.xml

`output.xml` is not kept in the tree (850 KB each). What the ledger reads is kept: for each
suite the verdict of every story (`by_test`), and what the run counted. A count is the number
of times the harness logged the message that stands for it (`python/specter_harness/keywords.py`):
a device started, a signed PSBT whose partial signatures match the legacy vector, a comparison
skipped because the answer was the placeholder.

The verdicts are those of the tests. They are held to the statistics of the run, and to the
`--check` of tools/obligations.py, which reads this file: a record is believed for what it
judges, never for what it sums up.

The exit code is 0 when the file was written, whatever the verdicts were.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent / "results.json"
COUNTED = OrderedDict([
    ("devices_started", "Starting device target="),
    ("psbt_signatures_match", "PSBT partial signatures match the legacy vector"),
    ("psbt_comparison_skipped", "spec model cannot sign: PSBT signature comparison skipped"),
])


def read(suite: str, path: Path) -> OrderedDict:
    text = path.read_text(encoding="utf-8")
    root = ET.fromstring(text)
    by_test = OrderedDict()
    starts, elapsed = [], []
    for test in root.iter("test"):
        status = test.find("status")
        if status is None or status.get("status") not in ("PASS", "FAIL", "SKIP"):
            raise SystemExit(f"{path}: the test {test.get('name')!r} has no verdict")
        if test.get("name") in by_test:
            raise SystemExit(f"{path}: two tests are named {test.get('name')!r}")
        by_test[test.get("name")] = status.get("status")
        starts.append(status.get("start"))
        elapsed.append(status.get("elapsed"))
    total = root.find("./statistics/total/stat")
    said = dict(tests=len(by_test), passed=sum(v == "PASS" for v in by_test.values()),
                failed=sum(v == "FAIL" for v in by_test.values()), skipped=sum(v == "SKIP" for v in by_test.values()))
    if total is not None:
        for name, attr in (("passed", "pass"), ("failed", "fail"), ("skipped", "skip")):
            if int(total.get(attr)) != said[name]:
                raise SystemExit(f"{path}: it says {total.get(attr)} {attr}, and judges {said[name]} so")
    out = OrderedDict([("generated", root.get("generated"))])
    out.update(said)
    out["first_start"], out["last_elapsed"] = (starts[0] if starts else None), (elapsed[-1] if elapsed else None)
    for name, message in COUNTED.items():
        out[name] = len(re.findall(r"<msg [^>]*>" + re.escape(message), text))
    out["by_test"] = by_test
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 2 or len(argv) % 2:
        print(__doc__)
        return 2
    out = OrderedDict([
        ("$comment", "Read from the output.xml of the two Robot runs of tier B (not kept: 850 KB each) by "
                     "results_from_output.py beside this file; the traces of every story are kept beside it too.")])
    for name, file in zip(argv[::2], argv[1::2]):
        out[name] = read(name, (ROOT / file))
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for name in out:
        if name != "$comment":
            print(f"{name}: {out[name]['passed']} passed, {out[name]['failed']} failed, {out[name]['skipped']} skipped; "
                  + ", ".join(f"{k} {out[name][k]}" for k in COUNTED))
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
