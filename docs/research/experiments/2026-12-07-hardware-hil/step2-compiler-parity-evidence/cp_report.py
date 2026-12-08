#!/usr/bin/env python3
"""The compiler-parity report from its evidence: every number read from a file, none typed.

usage: cp_report.py <evidence directory> <template> <output>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IDS = "crawl.001 crawl.002 crawl.003 crawl.004 crawl.005 crawl.006 crawl.007 crawl.008 crawl.009".split()


def load(evidence: Path, name: str):
    return json.loads((evidence / name).read_text())


def counts(summary: dict, skipped_are_short: bool = False) -> dict:
    stories = summary["stories"]
    out = {"total": len(stories), "passed": summary["passed"], "skip": summary["skipped"], "equal": [], "differ": {}, "short": []}
    for sid, r in stories.items():
        diffs = r.get("trace_diffs")
        if skipped_are_short and r["ok"] == "skip":
            out["short"].append(sid)
        elif diffs == []:
            out["equal"].append(sid)
        elif diffs and all(d.endswith("but the baseline ended") for d in diffs):
            out["short"].append(sid)
        elif diffs:
            out["differ"][sid] = diffs
    assert summary["failed"] == 0 and summary["not_judged"] == 0, "a story failed or was not judged"
    assert out["passed"] + out["skip"] == out["total"], "stories missing from the summary's verdicts"
    assert len(out["equal"]) + len(out["differ"]) + len(out["short"]) == out["total"], "a story without a trace comparison"
    return out


def window(log: str, suite: str) -> str:
    start = re.search(r"^(\d\d):(\d\d):\d\d %s start" % suite, log, re.M)
    end = re.search(r"^(\d\d):(\d\d):\d\d %s rc=0" % suite, log, re.M)
    assert start and end, f"no window for the {suite} suite"
    return f"{start.group(1)}:{start.group(2)} to {end.group(1)}:{end.group(2)}"


def menu(trace: dict) -> str:
    rows = [s["buttons"] for s in trace["steps"] if s.get("title") == "Select wallet type to create"]
    assert len(rows) == 1, "the wallet-type menu is not once in the trace"
    return ", ".join(b for b in rows[0] if "Back" not in b)


def ran(log: str) -> str:
    n = re.search(r"^Ran (\d+) tests?", log, re.M)
    assert n and re.search(r"^OK$", log, re.M), "the test log does not end in OK"
    return n.group(1)


def main() -> None:
    evidence, template, output = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    builds = {b["build"]: b for b in load(evidence, "builds.json")}
    a_log = (evidence / "simulator-frozen-unfixed.log").read_text()
    b_log = (evidence / "simulator-frozen-fixed.log").read_text()
    s_log = (evidence / "board-fixed.log").read_text()
    a = {s: counts(load(evidence, f"simulator-frozen-unfixed-{s}.summary.json")) for s in ("recorded", "edges")}
    b = {s: counts(load(evidence, f"simulator-frozen-fixed-{s}.summary.json")) for s in ("recorded", "edges")}
    s = {s: counts(load(evidence, f"board-fixed-{s}.summary.json"), True) for s in ("recorded", "edges")}
    for run in (a, b, s):
        assert run["recorded"]["total"] == 38 and run["edges"]["total"] == 59, "not the two suites"
    ab = load(evidence, "compare-frozen-unfixed-vs-fixed.json")
    sim_a = load(evidence, "simulator-frozen-unfixed-recorded.summary.json")["simulator"]
    sim_b = load(evidence, "simulator-frozen-fixed-recorded.summary.json")["simulator"]
    board = load(evidence, "board-fixed-recorded.summary.json")
    assert sim_a["code"] == sim_b["code"] == "frozen"
    assert sim_a["binary"]["sha256"] == builds["unix-unfixed-frozen"]["sha256"]
    assert sim_b["binary"]["sha256"] == builds["unix-fixed-frozen"]["sha256"]
    assert board["identity"]["firmware"] == builds["S"]["firmware"] == board["image"]["firmware"]
    assert board["identity"]["tail_end"] == builds["S"]["tail_end"] == board["image"]["tail_end"]
    assert a["recorded"]["differ"] == {} and a["edges"]["differ"] == {}, "the frozen simulator differs from board L"
    assert "crawl.006" in a["recorded"]["equal"], "crawl.006 is not equal to board L on frozen bytecode"
    assert list(ab["differ"]) == ["crawl.006"] and ab["counts"]["equal"] == 96, "the patch changes more than crawl.006"
    (diff,) = ab["differ"]["crawl.006"]
    assert diff.startswith("step 14: buttons:"), diff
    assert list(b["recorded"]["differ"]) == ["crawl.006"] and b["edges"]["differ"] == {}, "fixed simulator vs board L"
    assert s["recorded"]["differ"] == {} and s["edges"]["differ"] == {}, "board S differs from the fixed simulator"
    assert "crawl.006" in s["recorded"]["equal"]
    traces = {name: load(evidence, f"traces/crawl.006.{name}.json") for name in
              ("source", "frozen-unfixed", "frozen-fixed", "board-l", "board-s")}
    orders = {name: menu(t) for name, t in traces.items()}
    assert orders["source"] == orders["frozen-fixed"] == orders["board-s"] == "Native Segwit, Nested Segwit, Legacy, Taproot"
    assert orders["frozen-unfixed"] == orders["board-l"] == "Native Segwit, Legacy, Taproot, Nested Segwit"
    rows = load(evidence, "compare-screens.json")
    same = [r for r in rows if r["same_screen"]]
    wallet = [r for r in same if r.get("title") == "Select wallet type to create"]
    assert len(wallet) == 1, "the wallet-type shot is not once"
    identical = [r for r in same if r["pct_any"] == 0]
    differing = [r for r in same if r["pct_any"] > 0]
    kinds = {
        "pin": [r for r in differing if r["shot"].split(".")[-1] == "PinScreen"],
        "words": [r for r in differing if r["shot"].split(".")[-1] == "NewMnemonicScreen"],
        "keys": [r for r in differing if r["shot"].split(".")[-1] in ("XPubScreen", "QRAlert")],
        "wallet": [r for r in differing if r["shot"].split(".")[-1] == "WalletScreen"],
        "settings": [r for r in differing if r.get("title") in ("Device settings", "Communication settings")],
        "sd": [r for r in differing if (r.get("title") or "").startswith("Export wallet") and r["shot"].split(".")[-1] == "Menu"],
        "about": [r for r in differing if r.get("title") == "About this device"],
    }
    assert sum(len(v) for v in kinds.values()) == len(differing), "a shot outside the kinds"
    assert len(wallet) == 1 and wallet[0]["pct_any"] == 0, "the wallet-type menu is not pixel-identical"
    assert len(kinds["settings"]) == 4 and len(kinds["sd"]) == 1 and len(kinds["about"]) == 1, "another count of known shots"
    boot = load(evidence, "compare-boot-on-vs-s.json")
    boot_same = [r for r in boot if r["same_screen"]]
    boot_identical = [r for r in boot_same if r["pct_any"] == 0]
    assert {r["shot"] for r in kinds["settings"]} <= {r["shot"] for r in boot_identical}, "boot.py not mirrored"
    other = [r["pct_any"] for r in differing]
    tests = {name: ran((evidence / f"legacy-{name}.log").read_text()) for name in
             ("unit-before", "unit-after", "native-before", "native-after")}
    compile_log = (evidence / "legacy-compileall.log").read_text()
    compiled = re.findall(r"^(?:.+?): (\d+) files under src and test, 0 failed$", compile_log, re.M)
    assert len(compiled) == 2 and compile_log.rstrip().endswith("exit status: 0"), "compileall: a file failed"
    integ_before = (evidence / "legacy-integration-unfixed.log").read_text()
    integ_after = (evidence / "legacy-integration-fixed.log").read_text()
    core_version = re.search(r"with Bitcoin Core (v[0-9.]+) on regtest", integ_after)
    assert core_version and core_version.group(0) in integ_before, "the two integration logs name another Core"
    integ = {"before": ran(integ_before), "after": ran(integ_after)}
    check = (evidence / "fix-wallet-type-order.check.txt").read_text()
    refs = re.findall(r"^(\S+)\s+([0-9a-f]{12})\n\s+applies$", check, re.M)
    assert len(refs) == 6, "the patch does not apply to the six refs"
    probe = (evidence / "wallet_type_order_probe.txt").read_text()
    probe_lines = [l for l in probe.splitlines() if "popped: list of pairs" in l]
    assert probe_lines and probe.rstrip().endswith("exit status: 0") and len(probe_lines) == 16
    orders_by_key = {}
    for line in probe_lines:
        key = line.split()[0]
        orders_by_key.setdefault(key, set()).add(re.search(r"list of pairs (\[[^\]]*\])", line).group(1))
    assert all(len(v) == 1 for v in orders_by_key.values()), "a probe line differs from the others"
    robot = (evidence / "robot-legacy-frozen-fixed.txt").read_text()
    summary_lines = re.findall(r"^\d+ tests, \d+ passed, \d+ failed$", robot, re.M)
    assert summary_lines and summary_lines[-1].endswith(", 0 failed") and ", 0 failed" in " ".join(summary_lines)
    assert not re.search(r"\d+ failed", " ".join(l for l in summary_lines[:-1])) or all(l.endswith(", 0 failed") for l in summary_lines)
    refused = (evidence / "robot-default-root-refused.txt").read_text()
    refused_lines = re.findall(r"^(\d+) tests, 0 passed, (\d+) failed$", refused, re.M)
    assert [int(n) for n, _ in refused_lines] == [int(m) for _, m in refused_lines] == [int(l.split(" tests, ")[0]) for l in summary_lines], "the refusal log names other suites"
    assert "newer than /root/src/specter-diy/bin/micropython_unix" in refused, "the default root was not refused for its binary"

    labels = {"zpub": "Native Segwit", "ypub": "Nested Segwit", "legacy": "Legacy", "taproot": "Taproot"}
    keys = {"case.zpub": ("zpub", "Single key, `m/84h`"), "case.taproot": ("taproot", "Single Taproot, `m/86h`"),
            "case.ypub": ("ypub", "Single Nested Segwit, `m/49h`")}
    section = None
    probe_orders = {}
    for line in probe.splitlines():
        if line.startswith("== "):
            section = "mpy" if ".mpy made by mpy-cross" in line else "source"
        elif "popped:" in line:
            key, rest = line.split(None, 1)
            forms = dict(re.findall(r"(list of pairs|dict literal) (\[[^\]]*\])", rest))
            order = probe_orders.setdefault((section, key), set())
            order.add(tuple(labels[k.strip("' ")] for k in forms["list of pairs"][1:-1].split(",")))
            order.add(("literal",) + tuple(labels[k.strip("' ")] for k in forms["dict literal"][1:-1].split(",")))
    assert all(len({o for o in v if o[0] != "literal"}) == 1 for v in probe_orders.values()), "the pairs form differs"
    cases_sim = {k: v["menu"] for k, v in load(evidence, "cases-simulator.json").items()}
    cases_board = {k: v["menu"] for k, v in load(evidence, "cases-board.json").items()}
    cases_cmp = load(evidence, "compare-cases.json")
    case_traces = [json.loads(p.read_text()) for p in sorted((evidence / "traces").glob("case.*.json"))]
    assert len(case_traces) == 6 and all(t["steps"] == case_traces[i ^ 1]["steps"] for i, t in enumerate(case_traces)), "the traces of a case differ"
    def version(target):
        """The first line of the About screen's text, as the target shows it."""
        for step in json.loads((evidence / "traces" / f"crawl.033.{target}.layout.json").read_text())["steps"]:
            if step.get("title") == "About this device":
                return next(w["text"].split("\n")[0] for w in step["widgets"] if str(w.get("text", "")).startswith("Firmware version"))
        raise AssertionError("no About screen")
    assert cases_cmp["counts"] == {"equal": 3, "differ": 0, "shorter_in_b": 0, "only_in_a": 0, "only_in_b": 0}, cases_cmp["counts"]
    table = []
    for sid, (key, name) in list(keys.items()) + [(None, ("legacy", "Legacy, `m/44h`: probe only"))]:
        after = next(o for o in probe_orders[("mpy", key)] if o[0] != "literal")
        after_source = next(o for o in probe_orders[("source", key)] if o[0] != "literal")
        before_mpy = (labels[key],) + next(o for o in probe_orders[("mpy", key)] if o[0] == "literal")[1:]
        before_src = (labels[key],) + next(o for o in probe_orders[("source", key)] if o[0] == "literal")[1:]
        assert after == after_source, f"{key}: the patch gives another order through mpy-cross"
        sim = ", ".join(cases_sim[sid]) if sid else ", ".join((labels[key],) + after)
        board_s = ", ".join(cases_board[sid]) if sid else "not run"
        if sid:
            assert tuple(cases_sim[sid]) == tuple(cases_board[sid]) == (labels[key],) + after, f"{sid}: the targets or the probe disagree"
        table.append(f"| {name} | {labels[key]} | {', '.join(before_src)} | {', '.join(before_mpy)} | {sim} | {board_s} |")
    same_before = [r for r in table if r.split(" | ")[3] == r.split(" | ")[4]]
    assert len(same_before) == 1 and "`m/49h`" in same_before[0], "the case the patch leaves alone is not the Nested Segwit key"
    master, v1105 = refs[:4], refs[4:]
    values = {
        "UNFIXED_BIN": builds["unix-unfixed-frozen"]["sha256"][:8], "FIXED_BIN": builds["unix-fixed-frozen"]["sha256"][:8],
        "IMAGE_S": builds["S"]["sha256"][:8], "IMAGE_R": builds["R"]["sha256"][:8], "S_BYTES": str(builds["S"]["bytes"]),
        "FIRMWARE_S": builds["S"]["firmware"][:16], "TAIL_S": builds["S"]["tail_end"],
        "A_REC_TIME": window(a_log, "recorded"), "A_EDGE_TIME": window(a_log, "edges"),
        "B_REC_TIME": window(b_log, "recorded"), "B_EDGE_TIME": window(b_log, "edges"),
        "S_REC_TIME": window(s_log, "recorded"), "S_EDGE_TIME": window(s_log, "edges"),
        "A_REC_TOTAL": str(a["recorded"]["total"]), "A_REC_PASS": str(a["recorded"]["passed"]),
        "A_REC_EQUAL": str(len(a["recorded"]["equal"])), "A_REC_SHORT": str(len(a["recorded"]["short"])),
        "A_REC_SHORT_IDS": ", ".join(a["recorded"]["short"]), "A_REC_DIFF": str(len(a["recorded"]["differ"])),
        "A_EDGE_TOTAL": str(a["edges"]["total"]), "A_EDGE_PASS": str(a["edges"]["passed"]),
        "A_EDGE_EQUAL": str(len(a["edges"]["equal"])), "A_EDGE_SHORT": str(len(a["edges"]["short"])),
        "A_EDGE_SHORT_IDS": ", ".join(a["edges"]["short"]), "A_EDGE_DIFF": str(len(a["edges"]["differ"])),
        "AB_DIFF_LIST": "one trace", "AB_DIFF_IDS": ", ".join(list(ab["differ"])), "AB_DIFF_STEP": ab["differ"]["crawl.006"][0].split(":")[0].split()[1],
        "AB_EQUAL": str(ab["counts"]["equal"]), "AB_TOTAL": str(sum(ab["counts"][k] for k in ("equal", "differ", "shorter_in_b"))),
        "B_REC_EQUAL": str(len(b["recorded"]["equal"])), "B_EDGE_EQUAL": str(len(b["edges"]["equal"])),
        "S_REC_TOTAL": str(s["recorded"]["total"]), "S_REC_PASS": str(s["recorded"]["passed"]),
        "S_REC_SKIP": str(s["recorded"]["skip"]), "S_REC_EQUAL": str(len(s["recorded"]["equal"])),
        "S_REC_DIFF": str(len(s["recorded"]["differ"])), "S_REC_SHORT": ", ".join(s["recorded"]["short"]),
        "S_EDGE_TOTAL": str(s["edges"]["total"]), "S_EDGE_PASS": str(s["edges"]["passed"]),
        "S_EDGE_SKIP": str(s["edges"]["skip"]), "S_EDGE_EQUAL": str(len(s["edges"]["equal"])),
        "S_EDGE_DIFF": str(len(s["edges"]["differ"])), "S_EDGE_SHORT": ", ".join(s["edges"]["short"]),
        "S_MENU": orders["board-s"], "MENU_SOURCE": orders["source"], "MENU_FROZEN_UNFIXED": orders["frozen-unfixed"],
        "MENU_BOARD_L": orders["board-l"], "MENU_FROZEN_FIXED": orders["frozen-fixed"],
        "PAIRS_SHOTS": str(len(rows)),
        "PAIRS_COMMON": str(len(same)), "PAIRS_IDENTICAL": str(len(identical)),
        "PAIRS_WALLET": f"{wallet[0]['pct_any']:.3f}", "PAIRS_OTHER": str(len(other)),
        "PAIRS_OTHER_RANGE": f"{min(other):.3f} to {max(other):.3f}" if other else "0.000",
        "PAIRS_SECRETS": str(len(kinds["pin"]) + len(kinds["words"]) + len(kinds["keys"]) + len(kinds["wallet"])),
        "PAIRS_PIN": str(len(kinds["pin"])), "PAIRS_WORDS": str(len(kinds["words"])), "PAIRS_KEYS": str(len(kinds["keys"])),
        "PAIRS_WALLETSCREEN": str(len(kinds["wallet"])), "BOOT_SETTINGS": str(len(kinds["settings"])),
        "BOOT_ON_IDENTICAL": str(len(boot_identical)), "BOOT_ON_COMMON": str(len(boot_same)),
        "PAIRS_SD": str(len(kinds["sd"])), "PAIRS_ABOUT": str(len(kinds["about"])),
        "TESTS_UNIT": tests["unit-before"], "TESTS_UNIT_AFTER": tests["unit-after"],
        "TESTS_NATIVE": tests["native-before"], "TESTS_NATIVE_AFTER": tests["native-after"],
        "COMPILE_BEFORE": compiled[0], "COMPILE_AFTER": compiled[1], "CORE_VERSION": core_version.group(1),
        "TESTS_INTEGRATION": integ["before"], "TESTS_INTEGRATION_AFTER": integ["after"],
        "ROBOT_LINE": "; ".join(summary_lines),
        "PROBE_ORDERS": str(len(probe_lines)),
        "CASE_TABLE": "\n".join(table), "CASES_EQUAL": str(cases_cmp["counts"]["equal"]),
        "CASES_TOTAL": str(sum(cases_cmp["counts"][k] for k in ("equal", "differ", "shorter_in_b"))),
        "A_TOTAL": str(a["recorded"]["total"] + a["edges"]["total"]
                                                                        - len(a["recorded"]["short"]) - len(a["edges"]["short"])),
        "VERSION_SIM": version("simulator-fixed"), "VERSION_BOARD": version("board-s"),
        "PATCH_REFS": ", ".join(f"`{r}` (`{c}`)" for r, c in master), "PATCH_1105_REFS": ", ".join(f"`{r}` (`{c}`)" for r, c in v1105),
    }
    values["AB_TOTAL"] = str(ab["counts"]["equal"] + len(ab["differ"]) + len(ab["shorter_in_b"]))
    text = template.read_text()
    left = sorted(set(re.findall(r"\{\{([A-Z_0-9]+)\}\}", text)) - set(values))
    assert not left, f"placeholders the generator does not fill: {left}"
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    assert not re.search(r"\{\{[A-Z_0-9]+\}\}", text), "a placeholder is left"
    output.write_text(text)
    print(f"{output}: {len(text.splitlines())} lines, {len(text.encode())} bytes; "
          + ", ".join(f"{k}={v}" for k, v in values.items() if k.startswith(("A_REC", "A_EDGE", "S_REC", "S_EDGE", "PAIRS", "ROBOT"))))


if __name__ == "__main__":
    main()
