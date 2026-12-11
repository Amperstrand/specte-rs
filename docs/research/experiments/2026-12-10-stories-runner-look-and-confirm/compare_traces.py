"""The traces of the three suites on the loopback (fixed tool) against those of the board."""
import glob, json, sys
from pathlib import Path
sys.path.insert(0, "python")
from specter_harness.device import diff_traces

mine, board = Path(sys.argv[1]), Path(sys.argv[2])
tot = same = 0
diffs = []
for suite in ("recorded", "edges", "wallet_types"):
    for path in sorted(glob.glob(str(mine / suite / "shard-*" / "traces" / "*.serial.json"))):
        sid = json.load(open(path))["id"]
        other = board / suite / "traces" / f"{sid}.serial.json"
        a = json.load(open(path))["steps"]
        b = json.load(open(other))["steps"]
        tot += 1
        if a == b:
            same += 1
        else:
            d = diff_traces(a, b)
            diffs.append((suite, sid, len(d), [str(x)[:110] for x in d[:2]]))
print(f"{tot} stories with a trace of the board; {same} identical step for step (JSON equal)")
for d in diffs:
    print("  DIFFERS", d)
