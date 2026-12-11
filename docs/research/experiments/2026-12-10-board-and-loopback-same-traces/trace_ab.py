"""trace_ab.py: the traces of the three story suites on the board against the traces of the same
suites on the loopback of the second host, story by story, from the files as the two runs wrote
them (tools/run_stories.py --out <dir>/traces/<story>.serial.json: every action and every screen
observed after it, volatile text masked).

    .venv/bin/python docs/research/experiments/2026-12-10-board-and-loopback-same-traces/trace_ab.py \\
        <board run dir> <loopback evidence dir> <out json>

Two readings per story: the step lists equal (actions and screens), and the differences the
comparator of the harness finds (specter_harness.device.diff_traces: the screens). Four controls
on the first story of `recorded`, so that a comparator that reads nothing cannot pass: another
story's trace on the other side, one button changed, the screens of the menu removed (each must
give differences), and one action's label changed (the comparator reads screens only, so this one
gives none: that is why the step lists are also compared).
"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, "python")
sys.path.insert(0, "tools")
from specter_harness.device import diff_traces  # noqa: E402

PAIRS = {"recorded": "stories-recorded", "edges": "stories-edges", "wallet_types": "stories-wallet_types"}


def load(folder: Path, sid: str) -> list:
    return json.loads((folder / f"{sid}.serial.json").read_text())["steps"]


def main() -> int:
    board, other, out = (Path(a) for a in sys.argv[1:4])
    res: dict = {"board": str(board), "loopback": str(other), "suites": {}, "stories": {}, "controls": {}}
    first = None
    for suite, folder in PAIRS.items():
        bt, ot = board / suite / "traces", other / folder / "traces"
        names_b = sorted(p.name.rsplit(".", 2)[0] for p in bt.glob("*.serial.json"))
        names_o = sorted(p.name.rsplit(".", 2)[0] for p in ot.glob("*.serial.json"))
        counts = {"board_traces": len(names_b), "loopback_traces": len(names_o),
                  "only_board": sorted(set(names_b) - set(names_o)),
                  "only_loopback": sorted(set(names_o) - set(names_b)),
                  "stories_equal": 0, "stories_differ": 0, "steps": 0, "actions": 0, "screens": 0,
                  "screens_differing": 0}
        for sid in sorted(set(names_b) & set(names_o)):
            a, b = load(bt, sid), load(ot, sid)
            diffs = diff_traces(a, b)
            entry = {"suite": suite, "board_steps": len(a), "loopback_steps": len(b),
                     "steps_equal": a == b, "differences": diffs}
            res["stories"][sid] = entry
            counts["stories_equal" if a == b else "stories_differ"] += 1
            counts["steps"] += len(a)
            counts["actions"] += sum(1 for x in a if x.get("step") == "action")
            counts["screens"] += sum(1 for x in a if "screen" in x)
            counts["screens_differing"] += len(diffs)
            if first is None:
                first = (a, b, bt, names_b)
        res["suites"][suite] = counts
    if first is not None:
        a, b, bt, names = first
        other_story = load(bt, names[5])
        one_button = copy.deepcopy(b)
        for step in one_button:
            if step.get("buttons"):
                step["buttons"] = ["CHANGED"] + step["buttons"][1:]
                break
        no_menu = [step for step in b if step.get("screen") != "Menu"]
        one_action = copy.deepcopy(b)
        for step in one_action:
            if step.get("step") == "action" and "text" in step:
                step["text"] = "CHANGED"
                break
        res["controls"] = {"story": names[0], "another story on the other side": len(diff_traces(a, other_story)),
                           "one button changed": len(diff_traces(a, one_button)),
                           "screens of the menu removed": len(diff_traces(a, no_menu)),
                           "one action changed (the comparator reads screens only)": len(diff_traces(a, one_action)),
                           "that action changed: the step lists differ": a != one_action}
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    for suite, counts in res["suites"].items():
        print(suite, counts)
    print("controls", res["controls"])
    equal = sum(s["stories_equal"] for s in res["suites"].values())
    differ = sum(s["stories_differ"] for s in res["suites"].values())
    print(f"stories: {equal} with the step lists equal, {differ} differing")
    return 0 if equal and not differ else 1


if __name__ == "__main__":
    sys.exit(main())
