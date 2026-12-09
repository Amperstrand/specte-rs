#!/usr/bin/env python3
"""The step-3 report from its evidence: every number read from a file, none typed.

usage: step3_report.py <evidence directory> <template> <output>

The evidence directory is this one; the parity report's evidence is read from its sibling
directory, the compiled spec and the stories from the checkout the directory sits in.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

GLYPH = re.compile(r"[\ue000-\uf8ff]\s*")
SIX = "crawl.001 crawl.006 crawl.009 crawl.033 edge.018 edge.008".split()
TARGETS = (("legacy_sim", "simulator"), ("spec", "spec model"), ("rust_sim", "Rust model"), ("serial", "board S"))
GATE = (
    ("compile_spec", "`compile_spec.py --check`", "the compiled spec is what `tools/compile_spec.py` gives"),
    ("gen_robot", "`gen_robot.py --check`", "the generated Robot suites are what `tools/gen_robot.py` gives"),
    ("port_map", "`port_map.py --check`", "the port map counts the spec"),
    ("coverage", "`coverage.py`", "what the stories fire in the spec"),
    ("validate_spec", "`validate_spec.py`", "every story replayed in the spec model"),
    ("robot_spec", "Robot, `spec`", "every generated story through the spec driver"),
    ("cargo_test", "`cargo test`", "the spec replayed in the Rust model"),
    ("cargo_build", "`cargo build -p specte-sim`", "the Rust simulator with the model"),
    ("robot_rust", "Robot, `rust_sim`", "every generated story through the Rust simulator"),
    ("robot_legacy", "Robot, `legacy_sim`", "every generated story through the legacy simulator"),
    ("gen_port_map", "`gen_port_map.py --check`", "the committed port map is what the evidence gives"),
)
KINDS = (
    ("PinScreen", "PIN screens", "RESID_PIN"),
    ("NewMnemonicScreen", "recovery phrase screens", "RESID_PHRASE"),
    ("WalletScreen", "wallet screens", "RESID_WALLET"),
    ("QRAlert", "the QR code", "RESID_QR"),
    ("XPubScreen", "master public key screens", "RESID_XPUB"),
    ("Alert", "the About screen", None),
)


def load(path: Path):
    return json.loads(path.read_text())


def exit_status(t: str) -> int:
    found = re.findall(r"^# exit status: (\d+)$", t, re.M)
    assert found, "no exit status line"
    return int(found[-1])


def tests_line(t: str) -> tuple[int, int, int]:
    found = re.findall(r"(\d+) tests, (\d+) passed, (\d+) failed", t)
    assert found, "no Robot count line"
    return tuple(int(x) for x in found[-1])  # type: ignore[return-value]


def passed_of(t: str, prefix: str) -> int:
    return len(re.findall(rf"^{re.escape(prefix)}\S+\s+PASS$", t, re.M))


def robot_passed(t: str, prefix: str) -> int:
    return len(re.findall(rf"^{re.escape(prefix)}\S+ :: .* \| PASS \|$", t, re.M))


def steps_of(doc) -> list:
    steps = doc["steps"] if isinstance(doc, dict) else doc
    return list(steps.values()) if isinstance(steps, dict) else list(steps)


def screens_of(doc) -> list[dict]:
    return [s for s in steps_of(doc) if isinstance(s, dict) and "screen" in s]


def texts(screen: dict) -> list[str]:
    return [GLYPH.sub("", b).strip() for b in screen["buttons"]]


def shot_map(path: Path) -> dict[str, dict]:
    rows = load(path)
    shots = {r["shot"]: r for r in rows}
    assert len(shots) == len(rows), "a shot twice"
    return shots


def identical(row: dict) -> bool:
    return row["same_screen"] and row["pct_any"] == 0


def about_text(path: Path) -> str:
    hits = [w["text"] for s in steps_of(load(path)) if s.get("title") == "About this device"
            for w in s.get("widgets", []) if w.get("text", "").startswith("Firmware version")]
    assert len(hits) == 1, f"one About text expected in {path}"
    return hits[0]


def readback_block(block: str) -> dict:
    out: dict = {}
    m = re.search(r"flash read: (\d+) bytes, its content ends at (0x[0-9a-f]+); image: (\d+) bytes \(0x[0-9a-f]+\.\.(0x[0-9a-f]+)\); "
                  r"backup: (\d+) bytes, its content ends at (0x[0-9a-f]+)", block)
    assert m, "the readback's first line"
    out.update(flash_bytes=int(m[1]), content_end=m[2], image_bytes=int(m[3]), image_end=m[4], backup_bytes=int(m[5]), backup_end=m[6])
    m = re.search(r"bytes inside the image's range that differ from the image: (\d+)(?:\n  from (0x[0-9a-f]+) to (0x[0-9a-f]+))?", block)
    assert m, "the differing bytes"
    out.update(differ=int(m[1]), differ_from=m[2], differ_to=m[3])
    m = re.search(r"blocks of 1024 bytes above the image that are not erased: (\d+)", block)
    assert m, "the blocks above the image"
    out["above"] = int(m[1])
    out["above_same"] = int((re.search(r"of these, blocks equal to the backup's: (\d+)", block) or ["", "0"])[1])
    return out


def added_lines(*diffs: str) -> str:
    return "\n".join(l for d in diffs for l in d.splitlines() if l.startswith("+") and not l.startswith("+++"))


def hex32(text: str) -> str:
    return f"0x{int(text, 16):08x}"


def result_line(name: str, t: str, added: str = "") -> str:
    if name.startswith("robot_"):
        n = tests_line(t)
        return f"{n[0]} tests, {n[1]} passed, {n[2]} failed"
    if name == "cargo_test":
        found = re.findall(r"^test result: (ok\. \d+ passed; \d+ failed)", t, re.M)
        assert found, "no test result line"
        return "; ".join(found)
    if name == "cargo_build":
        warnings = re.findall(r"^warning: (.+)$", t, re.M)
        names = re.findall(r"`([A-Za-z_][A-Za-z_0-9]*)`", "\n".join(warnings))
        assert names and not [n for n in names if n in added], "a warning names a line of this change"
        return f"built, exit status 0; {len(warnings)} warnings in its output, none on a line of this change"
    lines = [l for l in t.splitlines() if l.strip() and not l.startswith("#")]
    return lines[-1][:110] if lines else "no output"


def section(text: str) -> str:
    return text.split(":")[0] if ":" in text else " ".join(text.split()[:-1])


def clock_of(name: str) -> str:
    m = re.search(r"-(\d\d)(\d\d)(\d\d)\.bin$", name)
    return f"{m[1]}:{m[2]}"


def clock(t: str) -> int:
    h, m = t.split(":")[:2]
    return int(h) * 60 + int(m)


def span(times: list[str]) -> str:
    lo, hi = min(times, key=clock), max(times, key=clock)
    return f"{lo} to {hi}"


def main() -> None:
    ev = Path(sys.argv[1]).resolve()
    template = Path(sys.argv[2])
    output = Path(sys.argv[3])
    parity = ev.parent / "step2-compiler-parity-evidence"
    root = ev.parents[4]
    assert (root / "spec/stories/wallet_types_v1.json").is_file(), "the evidence directory is not where the checkout has it"

    # --- the simulator without a card, against the board
    sim = {"recorded": load(ev / "simulator-nocard-recorded.summary.json"), "edges": load(ev / "simulator-nocard-edges.summary.json")}
    board = {"recorded": load(parity / "board-fixed-recorded.summary.json"), "edges": load(parity / "board-fixed-edges.summary.json")}
    with_card = {"recorded": load(parity / "simulator-frozen-fixed-recorded.summary.json"), "edges": load(parity / "simulator-frozen-fixed-edges.summary.json")}
    assert all(s["simulator"]["sd"] == "absent" and s["failed"] == 0 and s["not_judged"] == 0 for s in sim.values()), "the simulator without a card"
    assert all(b["board"]["sd"] is False and b["failed"] == 0 for b in board.values()), "the board without a card"
    assert all(r["trace_diffs"] == [] for s in sim.values() for r in s["stories"].values() if r["ok"] is True), "a passing story's trace differs"
    table, cmp = [], load(ev / "compare-nocard-vs-board-s.json")
    skipped_all = []
    for name, label in (("recorded", "recorded"), ("edges", "edges")):
        s, b, c = sim[name], board[name], with_card[name]
        assert c["failed"] == 0 and c["skipped"] == 0 and "sd" not in c["simulator"], "the simulator with a card"
        skipped = sorted(sid for sid, r in s["stories"].items() if r["ok"] == "skip")
        skipped_all += skipped
        assert skipped == sorted(sid for sid, r in b["stories"].items() if r["ok"] == "skip"), "the two targets skip different stories"
        assert s["passed"] + len(skipped) == len(s["stories"]) == b["passed"] + len(skipped) == len(b["stories"]), "verdicts missing"
        assert all(b["stories"][sid]["steps_passed"] + 1 == s["stories"][sid]["skipped_at"] and c["stories"][sid]["ok"] is True
                   and any("but the baseline ended" in d for d in c["stories"][sid]["trace_diffs"]) for sid in skipped), "the five with a card"
        for sid in skipped:
            assert s["stories"][sid]["skipped_at"] == s["stories"][sid]["steps_passed"] + 1 == b["stories"][sid]["steps_passed"] + 1, sid
        equal = sum(1 for sid in cmp["equal"] if (sid.startswith("edge.") == (name == "edges")))
        assert equal == len(s["stories"]), "the trace comparison does not cover the suite"
        table.append(f"| {label} ({len(s['stories'])}) | {s['passed']} pass, {len(skipped)} skip | {b['passed']} pass, {len(skipped)} skip | "
                     + ", ".join(f"`{sid}` step {s['stories'][sid]['skipped_at']}" for sid in skipped) + f" | {equal} equal |")
    suite_total = sum(len(s["stories"]) for s in sim.values())
    board_equal = sum(1 for b in board.values() for r in b["stories"].values() if r["ok"] is True)
    board_short = sum(b["skipped"] for b in board.values())
    assert board_equal + board_short == suite_total and len(cmp["equal"]) == suite_total and not cmp["differ"] and not cmp["shorter_in_b"]
    binary = sim["recorded"]["simulator"]["binary"]
    assert sim["edges"]["simulator"]["binary"] == binary
    nocard_log = (ev / "simulator-nocard.log").read_text()
    t_traces = span(re.findall(r"^(\d\d:\d\d):\d\d (?:recorded start|edges rc=)", nocard_log, re.M))
    assert len(re.findall(r"^\S+\s+PASS .*\| trace = serial$", nocard_log, re.M)) == len(re.findall(r"^\S+\s+PASS ", nocard_log, re.M)) == sum(s["passed"] for s in sim.values())

    # --- the screenshots
    shots = {
        "none": shot_map(parity / "compare-screens.json"),
        "card": shot_map(ev / "compare-screens-sim-card-absent.json"),
        "boot": shot_map(ev / "compare-screens-sim-boot-only.json"),
        "both": shot_map(ev / "compare-screens-fidelity.json"),
    }
    names = sorted(shots["both"])
    assert all(sorted(m) == names for m in shots.values()), "the four comparisons do not cover the same captures"
    assert all(any(shot.startswith(sid + ".") for shot in names) for sid in SIX), "a story of the six is missing"
    assert all(shot.split(".")[0] + "." + shot.split(".")[1] in SIX for shot in names), "a capture of another story"
    count = {k: sum(1 for r in m.values() if identical(r)) for k, m in shots.items()}
    assert count["none"] <= count["card"] <= count["both"] and count["none"] <= count["boot"] <= count["both"], count
    card_flips = sorted(s for s in names if identical(shots["card"][s]) and not identical(shots["none"][s]))
    boot_flips = sorted(s for s in names if identical(shots["boot"][s]) and not identical(shots["none"][s]))
    assert not set(card_flips) & set(boot_flips), "a capture that both knobs change"
    assert count["both"] == count["none"] + len(card_flips) + len(boot_flips), "the knobs overlap"
    assert all(identical(shots["both"][s]) for s in card_flips + boot_flips), "a capture a knob made identical is not identical with both"
    pct = {s: shots["none"][s]["pct_any"] for flips in (card_flips, boot_flips) for s in flips}
    assert len({pct[s] for s in card_flips}) == 1 and len({pct[s] for s in boot_flips}) == 1, "the percentages before differ"
    resid = [s for s in names if not identical(shots["both"][s])]
    kinds = {label: [s for s in resid if s.rsplit(".", 1)[-1] == cls] for cls, label, _ in KINDS}
    assert sum(len(v) for v in kinds.values()) == len(resid), "a capture without a kind"
    about_shot = kinds["the About screen"]
    assert len(about_shot) == 1 and about_shot[0] == "crawl.033.05.step.Alert", about_shot
    assert set(resid) | set(card_flips) | set(boot_flips) == {s for s in names if not identical(shots["none"][s])}, "a capture without a kind in the other configurations"
    assert all(s.endswith(".step.Menu") for s in card_flips + boot_flips), "a capture made identical is not a menu"
    assert [shots["both"][s]["title"] for s in card_flips] == ["Export wallet Default"], card_flips
    assert {shots["both"][s]["title"] for s in boot_flips} == {"Device settings", "Communication settings"}, boot_flips
    assert {".".join(s.split(".")[:2]) for s in boot_flips} == {"crawl.033", "edge.018"} and card_flips[0].startswith("crawl.001."), "the menus the knobs change"
    about_run = (ev / "about-fidelity-run.txt").read_text()
    assert exit_status(about_run) == 0 and "what boot.py gives the device: bootloader_locked, build_type, version; no SD card" in about_run
    about_board = about_text(parity / "traces/crawl.033.board-s.layout.json")
    bs = about_board.split("\n\n")
    about_diff, about_none = [], []
    for label, path in (("both", ev / "traces/crawl.033.simulator-fidelity.layout.json"),
                        ("none", parity / "traces/crawl.033.simulator-fixed.layout.json")):
        ss = about_text(path).split("\n\n")
        assert len(bs) == len(ss) and len(bs) > 1, "the About texts have different shapes"
        diff = [(b, s) for b, s in zip(bs, ss) if b != s]
        assert all(section(b) == section(s) for b, s in diff), "sections of different names"
        assert all(b.startswith("Firmware version ") and s == "Firmware version unknown"
                   for b, s in diff if section(b) == "Firmware version"), "the version line"
        if label == "both":
            about_diff = diff
            assert {section(b) for b, _ in diff} == {"Firmware mode", "Read protection", "Write protection"}, diff
        else:
            about_none = diff
            assert {section(b) for b, _ in diff} == {"Firmware version", "Firmware mode", "Read protection", "Write protection", "Build type"}, diff
    pairs_log = (ev / "pairs-matrix.log").read_text()
    assert re.search(r"sim-card-absent pairs rc=0 6 of 6 stories PASS", pairs_log) and re.search(r"sim-boot-only pairs rc=0 6 of 6 stories PASS", pairs_log)
    t_shots = span(re.findall(r"^(\d\d:\d\d):\d\d sim-\S+ (?:start|compared)", pairs_log, re.M))
    both_log = (ev / "run-sim-fidelity.log").read_text()
    assert len(re.findall(r"^\S+\s+PASS \d+/\d+ steps", both_log, re.M)) == len(SIX) and both_log.rstrip().endswith("pairs rc=0")
    assert "compare-screens-fidelity.json, compare-fidelity-vs-board-s.txt" in both_log and (ev / "compare-fidelity-vs-board-s.txt").is_file()
    t_both = re.search(r"the file was last written 2026-12-08 (\d\d:\d\d):\d\d CET", both_log)[1]

    # --- the stories on the four targets
    stories = load(root / "spec/stories/wallet_types_v1.json")["stories"]
    ids = [s["id"] for s in stories]
    assert len(set(ids)) == len(stories) and all(i.startswith("wallet_type.") for i in ids)
    robot = {t: (ev / f"wallet-types.{t}.txt").read_text() for t in ("legacy_sim", "spec", "rust_sim")}
    first = load(ev / "board-wallet-types.summary.json")
    again = load(ev / "board-wallet-types-multisig.summary.json")
    assert all(first["identity"][k] == first["image"][k] for k in ("firmware", "head_end", "tail_end")), "the board is not the image"
    assert again["identity"] == first["identity"] and again["image"] == first["image"] and first["board"]["sd"] is False and again["board"]["sd"] is False
    assert first["passed"] + first["failed"] == len(first["stories"]) == len(ids) and again["passed"] == len(again["stories"])
    assert list(again["stories"]) == [i for i in ids if first["stories"][i]["ok"] is False]
    spec = load(root / "rust/model/spec.json")
    assert all(i in {s["id"] for s in spec["stories"]} for i in ids), "a story missing from the compiled spec"
    rows = []
    for story in stories:
        sid = story["id"]
        want = story["steps"][-1]["expect"]["buttons_exact"]
        title = story["steps"][-1]["expect"]["title"]
        assert title == "Select wallet type to create"
        for target, _ in TARGETS:
            screens = screens_of(load(ev / "traces" / f"{sid}.{target}.json"))
            assert screens[-1]["title"] == title and texts(screens[-1]) == want, f"{sid} on {target}"
            assert sum(1 for s in screens if s["title"] == title) == 1, f"the menu twice in {sid} on {target}"
        labels = [st.get("label") for st in story["steps"] if st["action"] == "click"]
        typed = [st["value"] for st in story["steps"] if st["action"] == "digits"]
        path = [l.rsplit("\n", 1)[-1] for l in labels if l and "\nm/" in l]
        if typed:
            key = f"`{typed[0]}` typed on the keyboard of the custom derivation screen"
        elif path:
            key = (f"\"Show more keys\", then `{path[0]}`" if "Show more keys" in labels else f"`{path[0]}`")
        else:
            key = f"\"{labels[-2]}\": the path the application gives it (`src/apps/xpubs/xpubs.py:38`), `m/48h/1h/0h/2h` on regtest"
        cells = ["PASS" if re.search(rf"^{re.escape(sid)}\s+PASS$", robot[t], re.M) else "FAIL" for t in ("legacy_sim", "spec", "rust_sim")]
        on_board = first["stories"][sid]
        if on_board["ok"] is True:
            assert on_board["trace_diffs"] == [] and again["stories"].get(sid) is None
            cells.append("PASS")
        else:
            rerun = again["stories"][sid]
            assert rerun["ok"] is True and rerun["trace_diffs"] == []
            cells.append("PASS on the second run")
        rows.append(f"| `{sid}` | {key} | {', '.join(want)} | " + " | ".join(cells) + " |")
        assert cells[:3] == ["PASS"] * 3 and cells[3].startswith("PASS"), f"{sid}: {cells}"
    assert all(passed_of(robot[t], "wallet_type.") == len(ids) for t in robot), "the Robot lines do not cover the stories"
    board_first = (ev / "board-wallet-types.log").read_text()
    board_again = (ev / "board-wallet-types-multisig.log").read_text()
    assert len(re.findall(r"^wallet_type\.\S+\s+PASS .*\| trace = legacy_sim$", board_first + board_again, re.M)) == len(ids)
    assert len(re.findall(r"^wallet_type\.\S+\s+PASS ", board_first + board_again, re.M)) == len(ids)
    failed = [i for i in ids if first["stories"][i]["ok"] is False]
    assert failed and all(re.search(rf"^{re.escape(i)} FAIL ", board_first, re.M) and re.search(rf"^{re.escape(i)} PASS ", board_again, re.M) for i in failed)
    rerun_times = [x for pair in re.findall(r"(\d\d:\d\d) to (\d\d:\d\d) CET", board_again) for x in pair]
    assert len(rerun_times) == 2
    t_board = span(re.findall(r"^(\d\d:\d\d):\d\d wallet_types (?:start|rc=)", board_first, re.M) + rerun_times)

    # --- before, and the gate's steps
    head = (ev / "model-at-head.validate_spec.txt").read_text()
    m = re.search(r"integrity errors: (\d+), stories failed: (\d+)/(\d+)", head)
    assert m and int(m[1]) == 0
    before_py, before_py_total = int(m[2]), int(m[3])
    assert len(re.findall(r"^story wallet_type\.\S+: FAIL$", head, re.M)) == before_py
    old = (ev / "wallet-types.rust_sim-before.txt").read_text()
    m = re.search(r"(\d+) passed, (\d+) failed, of (\d+) tests", old)
    assert m and int(m[1]) == 0 and int(m[3]) == len(ids)
    before_rust = int(m[2])
    placeholder = re.search(r"device shows \['([^']+)'", old)[1]
    assert passed_of(old, "wallet_type.") == 0 and len(re.findall(r"^wallet_type\.\S+\s+FAIL$", old, re.M)) == before_rust
    gate = {name: (ev / f"gate-{name}.txt").read_text() for name, _, _ in GATE}
    assert all(exit_status(gate[name]) == 0 for name, _, _ in GATE), {n: exit_status(gate[n]) for n in gate}
    m = re.search(r"integrity errors: (\d+), stories failed: (\d+)/(\d+)", gate["validate_spec"])
    assert m and int(m[1]) == 0 and int(m[2]) == 0 and int(m[3]) == len(spec["stories"])
    robot_lines = {t: tests_line(gate[f"robot_{t}"]) for t in ("spec", "rust", "legacy")}
    assert all(line == robot_lines["spec"] for line in robot_lines.values()), robot_lines
    robot_total = robot_lines["spec"][0]
    assert robot_total == robot_lines["spec"][1] and robot_lines["spec"][2] == 0
    for t in ("spec", "rust", "legacy"):
        assert robot_passed(gate[f"robot_{t}"], "wallet_type.") == len(ids) and " | FAIL |" not in gate[f"robot_{t}"]
    t_gate = span([t for name in gate for t in re.findall(r"^# 2026-12-08 (\d\d:\d\d):\d\d CET", gate[name], re.M)])
    before_map = (ev / "gen_port_map-before.txt").read_text()
    assert exit_status(before_map) == 1 and "port/map.json is not what the evidence gives" in before_map
    port_map = load(root / "port/map.json")
    m = re.search(r"^stories: (\d+), proven on every executor: (\d+)$", gate["gen_port_map"], re.M)
    assert m and int(m[1]) == port_map["evidence"]["stories"] == len(spec["stories"]) and int(m[2]) == port_map["evidence"]["proven_stories"] == robot_total
    lines = lambda text: sorted(l for l in text.splitlines() if re.match(r"^(stories: \d+, proven|states: |commands: |menus: |rows by status: )", l))
    assert lines(before_map) == lines(gate["gen_port_map"]) and len(lines(before_map)) == 5 and port_map["evidence"]["gate_run"] == "unknown"
    smoke = (ev / "smoke-card.txt").read_text()
    parts = re.split(r"^(?=# 2026-12-08 [\d:]+ CET SPECTER_LEGACY_SD=)", smoke, flags=re.M)[1:]
    runs = []
    for block in parts:
        head_line, _, body = block.partition("\n")
        m = re.match(r"# 2026-12-08 [\d:]+ CET SPECTER_LEGACY_SD=(\w+): .*--suite recorded (crawl\.\d+)", head_line)
        assert m, head_line
        runs.append((m[1], m[2], body, exit_status(block)))
    assert [(k, s) for k, s, _, _ in runs] == [("present", "crawl.013"), ("absent", "crawl.013"), ("absent", "crawl.006"), ("none", "crawl.006")], runs
    c013, c006 = sim["recorded"]["stories"]["crawl.013"], sim["recorded"]["stories"]["crawl.006"]
    assert re.search(rf"^crawl\.013 PASS {c013['steps_total']}/{c013['steps_total']} steps", runs[0][2], re.M) and runs[0][3] == 0 and "no SD card" not in runs[0][2]
    assert re.search(rf"^crawl\.013 SKIP {c013['steps_passed']}/{c013['steps_total']} steps\s+[\d.]+ s  step {c013['skipped_at']} needs an SD card; the target reports none$", runs[1][2], re.M)
    assert runs[1][3] == 0 and "; no SD card" in runs[1][2] and "simulator: no SD card; a story stops as skipped at its first step that needs one" in runs[1][2]
    assert re.search(rf"^crawl\.006 PASS {c006['steps_total']}/{c006['steps_total']} steps", runs[2][2], re.M) and runs[2][3] == 0
    assert "RuntimeError: SPECTER_LEGACY_SD must be present or absent, not 'none'" in runs[3][2] and runs[3][3] == 1
    gen = (ev / "gen-check.txt").read_text()
    diff_lines = [l for l in gen.splitlines() if re.match(r"^[<>]", l)]
    assert re.search(r"^3,4c3,4$", gen, re.M) and len(diff_lines) == 4 and "boot.py: identical" in gen, "the generated module differs in more than its header"
    assert all(l.startswith(("< Source:", "< (sha256", "> Source:", "> (sha256")) for l in diff_lines), diff_lines

    # --- the bench
    dirty = load_json_line(ev / "board-identity-after-flash-sh.txt")["identity"]
    assert dirty["firmware"] != first["image"]["firmware"] and int(dirty["tail_end"], 16) > int(first["image"]["tail_end"], 16)
    readback_txt = (ev / "flash-readback.txt").read_text()
    blocks = [readback_block(b) for b in re.split(r"^# flash_readback\.py .*$", readback_txt, flags=re.M)[1:]]
    assert len(blocks) == 2
    after_flash, morning = blocks
    assert after_flash["differ"] and after_flash["above"] > 0 and after_flash["above_same"] == after_flash["above"] - 1
    assert 0x08008000 <= int(after_flash["differ_from"], 16) and int(after_flash["differ_to"], 16) < 0x08020000, "the differing bytes outside the file system"
    assert int(after_flash["content_end"], 16) == int(dirty["tail_end"], 16) == int(after_flash["backup_end"], 16)
    assert morning["above"] == 0 and int(morning["backup_end"], 16) == int(first["image"]["tail_end"], 16)
    s_bytes = after_flash["image_bytes"]
    hexdump = (ev / "option-bytes.txt").read_text().split("00000000: ", 1)[1].split("  ")[0]
    regs = bytes.fromhex(hexdump.replace(" ", ""))
    optcr, optcr1 = int.from_bytes(regs[0:4], "little"), int.from_bytes(regs[4:8], "little")
    assert (optcr >> 16) & 0xFFF == 0xFFF and (optcr1 >> 16) & 0xFFF == 0xFFF and (optcr >> 8) & 0xFF == 0xAA, "a protected sector or readout protection"
    erase = (ev / "erase-experiment.txt").read_text()
    m = re.search(r"^sectors the command emptied: (.+?) \((0x[0-9a-f]+)\.\.(0x[0-9a-f]+)\)$", erase, re.M)
    emptied, erased_from, erased_to = m[1], m[2], m[3]
    kept = re.search(r"^sectors that kept their content: (.+)$", erase, re.M)[1]
    had = re.search(r"^sectors with content before: (.+)$", erase, re.M)[1]
    assert emptied == "0 to 11" and kept == "12 to 23" and had == "0 to 23" and (int(erased_to, 16) - int(erased_from, 16)) == 0x100000, (emptied, kept, had)
    assert "Mass erase completed successfully" in erase and "st-flash erase rc=0" in erase
    source = (ev / "erase-source.txt").read_text()
    assert "set_flash_cr_mer(sl, 1, BANK_1)" in source and "set_flash_cr_mer(sl, 1, BANK_2)" in source and "2 MiByte part with 4 x 16, 1 x 64, 7 x 128, 4 x 16, 1 x 64, 7 x 128." in source
    for line in ("  136                  err = stlink_fwrite_flash(sl, o.filename, o.addr);",
                 "  209            err = stlink_erase_flash_mass(sl);",
                 " 1486  int32_t stlink_write_flash(stlink_t *sl, stm32_addr_t addr, uint8_t *base, uint32_t len, uint8_t eraseonly) {",
                 " 1511    // Erase this section of the flash",
                 " 1512    if (stlink_erase_flash_section(sl, addr, len, true) < 0) {",
                 " 1230      addr += page_size;", " 1231    } while (addr < (base_addr + size));"):
        assert source.count(line) == 1, line
    starts = [int(m, 16) for m in re.findall(r"^\s*\d+\s+(0x[0-9a-f]+)\s+\d+K\s+\d+\s+\d+$", erase, re.M)]
    assert len(starts) == int(had.rsplit(" ", 1)[-1]) + 1 == 24 and starts[0] == 0x08000000, starts
    restore = (ev / "restore.txt").read_text()
    restore_first = (ev / "restore-first.txt").read_text()
    shas = re.findall(r"^readback sha256: ([0-9a-f]{64})$", restore, re.M)
    backup_sha = re.search(r"^backup sha256:\s+([0-9a-f]{64})$", restore, re.M)[1]
    first_sha = re.findall(r"\b([0-9a-f]{64})\b", restore_first)
    assert len(shas) == 1 and shas[0] == backup_sha and len(set(first_sha)) == 1 and first_sha[0] == backup_sha
    assert "** Verified OK **" in restore and "** Verified OK **" in restore_first and "released place f469-specter-film" in restore
    answer = re.search(r"^(\{\"url\": .*\"event\": \"identity\".*)$", restore, re.M)[1]
    rust_identity = json.loads(answer.split(', "status": ', 1)[0] + "}")["identity"]
    rust_bytes, rust_version, rust_renderer = rust_identity["image"]["bytes"], rust_identity["version"], rust_identity["renderer"]
    assert rust_bytes == int(after_flash["backup_end"], 16) - 0x08000000 and rust_identity["board"] == "STM32F469I-DISCO"
    assert len(re.findall(r"^\{\"url\": .*", restore, re.M)) == 1
    all_shas = re.findall(r"^([0-9a-f]{64})  (\S+)$", (ev / "bench-backups-sha256.txt").read_text(), re.M)
    assert dict((n, s) for s, n in all_shas)["f469-specte-rs-rust-port-2026-12-08-1835.bin"] == backup_sha
    same = sorted(n for s, n in all_shas if s == backup_sha and n.startswith("specte-before-"))
    others = sorted(n for s, n in all_shas if n.startswith("specte-before-"))
    assert same and len(others) > len(same)
    listing = (ev / "bench-backups.txt").read_text()
    img_sizes = sorted((int(sz), n) for sz, n in re.findall(r"^-rw[-xr-]{7} \d+ root root (\d+) \d{4}-\d\d-\d\d \d\d:\d\d (specter-hil-\S+\.bin)$", listing, re.M))
    assert len(img_sizes) == 20 and (s_bytes, "specter-hil-86e36c1b.bin") in img_sizes and len(listing.strip().splitlines()) == len(all_shas) + 2
    leftover = (ev / "leftover.txt").read_text()
    m = re.search(r"^the readback equals the image, byte for byte, from (0x[0-9a-f]+) to the image's end: (\d+) bytes$", leftover, re.M)
    leftover_from, leftover_bytes = m[1], int(m[2])
    x_range = re.search(r"blocks that are not all 0xFF\): (0x[0-9a-f]+\.\.0x[0-9a-f]+)$", leftover, re.M)[1]
    morning_sha = re.search(r"^readback: \d+ bytes, sha256 ([0-9a-f]{64})$", leftover, re.M)[1]
    build_r = re.search(r"^image: (\d+) bytes \(0x[0-9a-f]+\.\.0x[0-9a-f]+\), sha256 ([0-9a-f]{16})$", leftover, re.M)
    by_name = {n: s for s, n in all_shas}
    assert by_name["f469-specte-rs-rust-port-2026-12-08.bin"] == morning_sha
    assert [s for s, n in all_shas if s.startswith(build_r[2])] == [by_name["specter-hil-3380443c.bin"]], "build R's digest"
    assert int(build_r[1]) == [sz for sz, n in img_sizes if n == "specter-hil-3380443c.bin"][0]
    assert re.search(r"^strings with 'cargo/registry': readback (\d+), image 0$", leftover, re.M)[1] != "0"
    assert re.search(r"^strings with '\.rs': readback (\d+), image 0$", leftover, re.M)[1] != "0"
    assert int(x_range.split("..")[1], 16) <= int(leftover_from, 16) and int(leftover_from, 16) + leftover_bytes == 0x08000000 + int(build_r[1])
    assert int(morning["backup_end"], 16) < int(leftover_from, 16) + leftover_bytes and int(build_r[1]) == s_bytes
    behind = [s for s in starts if s >= int(x_range.split("..")[1], 16)]
    assert behind and behind[0] == int(leftover_from, 16), "the leftover does not start at a sector boundary behind the image"
    file_time = lambda name: re.search(rf"\d{{4}}-\d\d-\d\d \d\d:\d\d {re.escape(name)}$", listing, re.M)[0][:16]
    r_flashed, morning_read = file_time("specter-hil-3380443c.bin"), file_time("f469-specte-rs-rust-port-2026-12-08.bin")
    assert r_flashed < morning_read and re.search(rf"\d{{4}}-\d\d-\d\d \d\d:\d\d {re.escape('f469-specte-rs-rust-port-2026-12-08-1835.bin')}$", listing, re.M)
    seat = re.search(r"f469-specter-film\s+2026-12-08 (\d\d:\d\d):\d\d", (ev / "bench.txt").read_text())[1]
    for name, text in (("flash-now-1841.bin", readback_txt), ("flash-after-erase.bin", erase)):
        digest = re.search(rf"sha256 ([0-9a-f]{{64}}) \(kept in the scratch of the lane as {re.escape(name)}\)", text)[1]
        scratch = Path("/tmp/opencode/hil-spike") / name
        if scratch.is_file():
            assert hashlib.sha256(scratch.read_bytes()).hexdigest() == digest and scratch.stat().st_size == 2097152, name

    added = added_lines((ev / "model-change.diff").read_text(), (ev / "harness-change.diff").read_text())
    legacy = Path(os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/worktrees/specter-diy-hil-spike"))
    xpubs = (legacy / "src/apps/xpubs/xpubs.py").read_text().splitlines()
    assert xpubs[37].strip() == '("m/48h/%dh/%dh/2h" % (coin, self.account), "Multisig"),' and xpubs[310].strip().startswith("async def create_wallet(")
    flows = load(root / "spec/flows/keys.json")
    shown = [tr for tr in flows["transitions"] if tr.get("to") == "xpub.show"]
    assert len(shown) == 4 and all(tr["set"]["xpubs.recommended"] == "$recommended type" for tr in shown)
    platform = (legacy / "src/platform.py").read_text().splitlines()
    assert platform[220].startswith("def get_flash_write_protection_status")
    body = "\n".join(platform[220:249])
    assert "lower = (option_control >> 16) & 0xFFFF" in body and "upper = option_control_1 & 0xFFFF" in body and "if lower == 0xFFFF and upper == 0xFFFF:" in body
    assert added.count("recommended_type") and "typed_path" in added
    values = {
        "SUITE_TOTAL": str(suite_total), "N_REC": str(len(sim["recorded"]["stories"])), "N_EDGE": str(len(sim["edges"]["stories"])),
        "NOCARD_PASS": str(sum(s["passed"] for s in sim.values())),
        "TRACE_BEFORE_EQUAL": str(board_equal), "TRACE_BEFORE_SHORT": str(board_short),
        "CMP_EQUAL": str(len(cmp["equal"])), "CMP_DIFFER": str(len(cmp["differ"])),
        "CMP_SHORT": str(len(cmp["shorter_in_b"])), "CMP_ONLY": str(len(cmp["only_in_a"]) + len(cmp["only_in_b"])),
        "BIN": binary["sha256"][:8], "BIN_BUILT": binary["built"], "COMMIT": sim["recorded"]["simulator"]["application"]["commit"][:7],
        "T_TRACES": t_traces, "T_SHOTS": t_shots, "T_GATE": t_gate, "T_BOARD": t_board, "T_BOTH": t_both,
        "SHOTS_TOTAL": str(len(names)), "SHOTS_NONE": str(count["none"]), "SHOTS_CARD": str(count["card"]),
        "SHOTS_BOOT": str(count["boot"]), "SHOTS_BOTH": str(count["both"]),
        "CARD_FLIP_PCT": f"{shots['none'][card_flips[0]]['pct_any']:.3f}", "BOOT_FLIP_PCT": f"{shots['none'][boot_flips[0]]['pct_any']:.3f}",
        "RESID_DIFF": str(len(resid)),
        "ABOUT_PCT": f"{shots['both'][about_shot[0]]['pct_any']:.3f}", "ABOUT_N": str(len(about_diff)), "ABOUT_NONE": str(len(about_none)),
        "ABOUT_TABLE": "\n".join(["| Section | Board S | Simulator |", "|---|---|---|"]
                                 + [f"| {b.split(':')[0]} | {b.split(': ', 1)[1]} | {s.split(': ', 1)[1]} |" for b, s in about_diff]),
        "NOCARD_TABLE": "\n".join(["| Suite | Simulator, no card | Board S | Skipped at (step) | Traces |", "|---|---|---|---|---|"] + table
                                  + [f"| both ({suite_total}) | {sum(s['passed'] for s in sim.values())} pass, {sum(s['skipped'] for s in sim.values())} skip | "
                                     f"{sum(b['passed'] for b in board.values())} pass, {sum(b['skipped'] for b in board.values())} skip | | {len(cmp['equal'])} equal |"]),
        "SHOTS_TABLE": "\n".join([
            "| Configuration of the simulator | Identical captures of the " + str(len(names)) + " | Captures the knobs add |",
            "|---|---|---|",
            f"| neither knob (the comparison of the parity report) | {count['none']} | — |",
            f"| `SPECTER_LEGACY_SD=absent` | {count['card']} | {', '.join(f'`{s}`' for s in card_flips)} ({len(card_flips)}) |",
            f"| `SPECTER_LEGACY_BOOT=<boot.py of the device>` | {count['boot']} | {', '.join(f'`{s}`' for s in boot_flips)} ({len(boot_flips)}) |",
            f"| both | {count['both']} | the {len(card_flips) + len(boot_flips)} above |",
        ]),
        "W_COUNT": str(len(ids)),
        "W_TABLE": "\n".join(["| Story | The key | The menu, whole (`buttons_exact`) | `legacy_sim` | `spec` | `rust_sim` | Board S |", "|---|---|---|---|---|---|---|"] + rows),
        "W_BEFORE_PY": str(before_py), "W_BEFORE_PY_TOTAL": str(before_py_total), "W_BEFORE_RUST": str(before_rust),
        "RECOMMENDED_PLACEHOLDER": placeholder,
        "SPEC_STATES": str(len(spec["states"])), "SPEC_TRANSITIONS": str(len(spec["transitions"])), "SPEC_STORIES": str(len(spec["stories"])),
        "ROBOT_TOTAL": str(robot_total), "ROBOT_SPEC": f"{robot_lines['spec'][0]} tests, {robot_lines['spec'][1]} passed, {robot_lines['spec'][2]} failed",
        "ROBOT_RUST": f"{robot_lines['rust'][0]} tests, {robot_lines['rust'][1]} passed, {robot_lines['rust'][2]} failed",
        "ROBOT_LEGACY": f"{robot_lines['legacy'][0]} tests, {robot_lines['legacy'][1]} passed, {robot_lines['legacy'][2]} failed",
        "BOARD_RESULT": f"{sum(1 for s in first['stories'].values() if s['ok'] is True)} of the {len(ids)} in the first run, the fourth in its second",
        "GATE_TABLE": "\n".join(["| Step | Exit status | What it said |", "|---|---|---|"]
                                + [f"| {label} | {exit_status(gate[name])} | {result_line(name, gate[name], added)} |" for name, label, _ in GATE]),
        "MAP_STORIES": str(port_map["evidence"]["stories"]), "MAP_PROVEN": str(port_map["evidence"]["proven_stories"]),
        "MAP_GATE_RUN": str(port_map["evidence"]["gate_run"]),
        "FW_S": first["image"]["firmware"], "TAIL_S": hex32(first["image"]["tail_end"]), "FW_DIRTY": dirty["firmware"], "TAIL_DIRTY": hex32(dirty["tail_end"]),
        "S_BYTES": f"{s_bytes:,}", "FS_DIFF_BYTES": f"{after_flash['differ']:,}", "FS_DIFF_RANGE": f"{after_flash['differ_from']} to {after_flash['differ_to']}",
        "LEFT_BLOCKS": str(after_flash["above"]), "LEFT_SAME": str(after_flash["above_same"]),
        "OPTCR": f"0x{optcr:08X}", "OPTCR1": f"0x{optcr1:08X}",
        "EMPTIED": emptied, "KEPT": kept, "ERASED_FROM": erased_from, "ERASED_TO": f"0x{int(erased_to, 16) - 1:08x}",
        "SEAT_ACQUIRED": seat, "RUST_SHA": backup_sha[:8] + "…", "RESTORED_SHA": first_sha[0][:8] + "…", "RESTORED_SHA_2": shas[0][:8] + "…",
        "RUST_BYTES": f"{rust_bytes:,}", "RUST_END": after_flash["backup_end"], "RUST_VERSION": rust_version, "RUST_RENDERER": rust_renderer,
        "RUST_CRC32": rust_identity["image"]["crc32"],
        "SAME_BACKUPS": ", ".join(f"`{n}`" for n in same), "OTHER_BACKUPS": str(len(others)),
        "OTHER_FIRST": clock_of(others[0]), "OTHER_LAST": clock_of(others[-1]),
        "IMG_MIN": f"{min(sz for sz, _ in img_sizes):,}", "IMG_MAX": f"{max(sz for sz, _ in img_sizes):,}", "IMG_COUNT": str(len(img_sizes)),
        "MORNING_SHA": morning_sha[:8] + "…", "BUILD_R": build_r[2][:8], "LEFTOVER_FROM": leftover_from, "LEFTOVER_BYTES": f"{leftover_bytes:,}",
        "X_RANGE": x_range, "N_SECTORS": str(int(had.rsplit(" ", 1)[-1]) + 1), "R_FLASHED": r_flashed, "MORNING_READ": morning_read,
        "SECTOR_BEHIND": str(starts.index(int(leftover_from, 16))),
    }
    values["RESID"] = ", ".join(f"{label} ({len(v)})" for cls, label, _ in KINDS if (v := kinds[label]))
    for cls, label, name in KINDS:
        if name:
            values[name] = str(len(kinds[label]))
    size = render(template, output, values)
    print(f"{output}: {size[0]} lines, {size[1]} bytes; "
          + ", ".join(f"{k}={v}" for k, v in values.items() if k in ("SHOTS_NONE", "SHOTS_CARD", "SHOTS_BOOT", "SHOTS_BOTH", "RESID_DIFF", "ABOUT_N",
                                                                     "W_BEFORE_PY", "W_BEFORE_RUST", "ROBOT_TOTAL", "CMP_EQUAL", "T_TRACES", "T_SHOTS", "T_GATE", "T_BOARD")))
    if len(sys.argv) == 6:
        merge_note(Path(sys.argv[4]), Path(sys.argv[5]), len(ids), added, root)


def render(template: Path, output: Path, values: dict) -> tuple[int, int]:
    text = template.read_text()
    values = {k: v for k, v in values.items() if "{{" + k + "}}" in text}
    left = sorted(set(re.findall(r"\{\{([A-Z_0-9]+)\}\}", text)) - set(values))
    assert not left, f"placeholders the generator does not fill: {left}"
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    assert not re.search(r"\{\{[A-Z_0-9]+\}\}", text), "a placeholder is left"
    output.write_text(text)
    return len(text.splitlines()), len(text.encode())


def merge_note(ev: Path, output: Path, w_count: int, added: str, root: Path) -> None:
    """The note of the merge of main (2026-12-09), from merge-main-2026-12-09-evidence/."""
    read = lambda name: (ev / name).read_text()
    git = read("merge.txt")
    main_ahead = int(re.search(r"commits of main the lane did not have\n(\d+)\n", git)[1])
    assert main_ahead > 0
    conflicts = re.search(r"the conflicts git names before the merge \(the tree line first\)\n(.*?)\n\n", git, re.S)[1].splitlines()
    assert len(conflicts) == 6 and all("/" in c for c in conflicts)
    auto = re.findall(r"^Auto-merging (\S+)$", git, re.M)
    assert set(conflicts) <= set(auto) and len(auto) == len(set(auto))
    assert sorted(set(auto) - set(conflicts)) == ["README.md", "rust/model/spec.json", "rust/model/src/lib.rs", "spec/flows/keys.json"], auto
    same = re.findall(r"^(\S+) SAME$", re.search(r"\(SAME = one base for the three-way merge\)\n(.*?)\n\n", git, re.S)[1], re.M)
    assert sorted(same) == sorted(conflicts), "the base is not one for every file"
    hunks = {p: int(n) for p, n in re.findall(r"^(\S+) (\d+)$", re.search(r"conflict hunks left\n(.*?)\n\n", git, re.S)[1], re.M)}
    assert sorted(hunks) == sorted(conflicts), "a file without a merge"
    hand = {p: n for p, n in hunks.items() if n}
    assert hand == {"python/specter_harness/serial_board.py": 1, "tools/run_stories.py": 3}, hand
    rule = re.search(r"-S'nothing reads the expectation' 6586e9a -- rust/model/tests/stories\.rs[^\n]*\n(\w{7}) ", git)
    assert rule and rule[1] == "9b4e8ad", "the rule's commit on main"
    tail = git.split("-S'buttons_exact' 6586e9a -- rust/model/tests/stories.rs", 1)[1]
    assert "never read the key on main" in tail and tail.count("\n") == 1, "the file read the key on main"

    log = read("progress.log")
    gate_tree = re.search(r"^# tree (\w{7,})$", log, re.M)[1]
    merged = subprocess.run(["git", "log", "-1", "--format=%s", gate_tree], cwd=root, capture_output=True, text=True, check=True).stdout
    assert merged.startswith("merge: main ("), "the gate ran on a tree that is not a merge of main"
    progress = [l for l in log.splitlines() if not l.startswith("#")]
    assert len(progress) == 7 and all(l.endswith("# exit status: 0") for l in progress[:-1]) and progress[-1].endswith("all steps done")
    rows = ["| Step | Exit status | What it said |", "|---|---|---|"]
    for name, label, _ in GATE:
        t = read(f"{name}.txt")
        assert exit_status(t) == 0, name
        if name == "cargo_test":
            found = re.findall(r"^test result: (ok|FAILED)\. (\d+) passed; (\d+) failed", t, re.M)
            assert found and all(f[0] == "ok" and f[2] == "0" for f in found)
            said = f"{len(found)} suites, {sum(int(f[1]) for f in found)} tests, 0 failed"
        else:
            said = result_line(name, t, added)
        rows.append(f"| {label} | 0 | {said} |")

    before = read("cargo_test-before-the-fix.txt")
    assert len(re.findall(r'^\s+- wallet_type\.\S+ step \d+: nothing reads the expectation "buttons_exact"$', before, re.M)) == w_count
    assert len(re.findall(r"^\s+- \S+ step \d+: ", before, re.M)) == w_count and "test result: FAILED" in before and exit_status(before) == 101
    mutation = read("cargo_test-mutation.txt")
    assert len(re.findall(r"^\s+- wallet_type\.\S+ step \d+: ", mutation, re.M)) == 1
    assert re.search(r'^\s+- wallet_type\.taproot_recommended step 7: buttons: expected \[String\("Taproot"\)', mutation, re.M)
    assert "test result: FAILED" in mutation and exit_status(mutation) == 101

    refused = read("robot_default_root.txt")
    assert tests_line(refused) == (4, 0, 4) and exit_status(refused) == 4
    assert refused.count("newer than /root/src/specter-diy/bin/micropython_unix, so its frozen application is not what the tree builds") == 4
    newer = read("default_root_newer_sources.txt")
    n_newer = int(re.search(r"^(\d+) files of /root/src/specter-diy newer than the binary:$", newer, re.M)[1])
    assert len(re.findall(r"^  src/\S+  \d{4}-\d\d-\d\d \d\d:\d\d$", newer, re.M)) == n_newer
    built = re.search(r"^binary: /root/src/specter-diy/bin/micropython_unix, \d+ bytes, built (\d{4}-\d\d-\d\d \d\d:\d\d)$", newer, re.M)[1]

    stories = read("stories_wallet_types.txt")
    assert len(re.findall(r"^wallet_type\.\S+ PASS ", stories, re.M)) == w_count and exit_status(stories) == 0
    nocard = json.loads(next(l for l in read("stories_recorded_nocard.txt").splitlines() if l.startswith("{")))
    skipped = sorted(k for k, v in nocard["stories"].items() if v["ok"] == "skip")
    assert skipped == ["crawl.013", "crawl.019", "crawl.020"] and nocard["failed"] == 0 and nocard["simulator"]["sd"] == "absent"
    assert nocard["passed"] + nocard["skipped"] == len(nocard["stories"]) and nocard["skipped"] == len(skipped)
    board = read("stories_board_refused.txt")
    assert exit_status(board) == 2 and len(re.findall(r"^  - ", board, re.M)) == 3 and "nothing was sent to any board" in board

    rc = lambda text: int(re.findall(r"^(?:# exit status: |rc=)(\d+)$", text, re.M)[-1])
    crash = read("loopback-image-before-the-fix.txt")
    assert crash.count("TypeError: 'NoneType' object is not subscriptable") == 1 and rc(crash) == 1
    nofile = read("loopback-image-nofile.txt")
    assert rc(nofile) == 2 and len(re.findall(r"^  - ", nofile, re.M)) == 1 and "nothing was sent to any board" in nofile
    assert "gives no identity to compare with" in nofile
    port = read("loopback-image-port.txt")
    assert rc(port) == 2 and "it runs no legacy bundle that --image could name" in port and not re.findall(r"^  - ", port, re.M)
    loop = read("loopback-spec-recorded.txt")
    run = json.loads(next(l for l in loop.splitlines() if l.startswith("{")))
    assert run["target"] == "serial" and run["failed"] == 0 and run["identity"]["firmware"] is None and exit_status(loop) == 0
    assert run["passed"] + run["skipped"] == len(run["stories"]) == len(nocard["stories"])
    assert sorted(k for k, v in run["stories"].items() if v["ok"] == "skip") == skipped
    assert len(re.findall(r"^crawl\.\S+ (?:PASS|SKIP) ", loop, re.M)) == len(run["stories"])
    fix = subprocess.run(["git", "log", "-1", "--format=%h %s", "--", "tools/run_stories.py"], cwd=root, capture_output=True,
                         text=True, check=True).stdout
    assert fix.split(" ", 1)[1].startswith("tools: run_stories.py says what it met"), fix

    values = {
        "MAIN_AHEAD": str(main_ahead), "CONFLICT_FILES": str(len(conflicts)), "HAND_FILES": str(len(hand)), "W_COUNT": str(w_count),
        "DEFAULT_ROOT_NEWER": str(n_newer), "DEFAULT_ROOT_BUILT": built,
        "MERGE_GATE_TABLE": "\n".join(rows),
        "NOCARD_PASSED": str(nocard["passed"]), "NOCARD_SKIPPED": str(nocard["skipped"]),
        "FIX_COMMIT": fix.split(" ", 1)[0], "LOOPBACK_PASS": str(run["passed"]), "LOOPBACK_SKIP": str(run["skipped"]),
        "GATE_TREE": gate_tree, "MAIN_AT_GATE": re.search(r"^merge: main \(([0-9a-f]+)\)", merged)[1],
    }
    size = render(ev / "merge-main-template.md", output, values)
    print(f"{output}: {size[0]} lines, {size[1]} bytes; "
          + ", ".join(f"{k}={v}" for k, v in values.items() if k not in ("MERGE_GATE_TABLE",)))


def load_json_line(path: Path) -> dict:
    for line in path.read_text().splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise AssertionError(f"no JSON line in {path}")


if __name__ == "__main__":
    main()
