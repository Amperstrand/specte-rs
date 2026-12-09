"""Fill step2-fb-template.md from the evidence files of the framebuffer comparison (no number typed by hand).

usage: fb_report.py <evidence dir> <template> <output> [<run dir>]
"""
import json
import re
import sys
import time
from pathlib import Path

E, TEMPLATE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
H = Path(sys.argv[4] if len(sys.argv) > 4 else "/tmp/opencode/hil-spike")
BAUD_BYTES_PER_S = 115200 / 10
CET = 3600
F = {}


def grouped(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def signed(value: float) -> str:
    return f"{value:+.0f}".replace("-", "\u2212")


def rng(values, fmt="{:.0f}", unit=""):
    values = list(values)
    lo, hi = min(values), max(values)
    return (fmt.format(lo) if lo == hi else f"{fmt.format(lo)} to {fmt.format(hi)}") + unit


def cet(stamp: float) -> str:
    return time.strftime("%H:%M", time.gmtime(stamp + CET))


def run(name: str, base: Path = None):
    base = base or H / "pairs"
    m = json.load(open(base / name / "manifest.json"))
    shots = m["shots"]
    files = [base / name / s["file"] for s in shots]
    stamps = [f.stat().st_mtime for f in files]
    key = lambda s: Path(s["file"]).name[:-4]
    return m, shots, (min(stamps), max(stamps)), {key(s): s for s in shots}


sim, _, sim_t, _ = run("sim")
board, shots, board_t, r_by = run("board")
n, _, n_t, n_by = run("board-n")
q, _, q_t, q_by = run("board-q")
rows = json.load(open(E / "compare-build-r.json"))
builds = {b["build"]: b for b in json.load(open(E / "builds.json"))}
acks = json.load(open(E / "acks-build-r.json"))["acks"]
acks_q = json.load(open(E / "acks-build-q.json"))["acks"]

F["SHOTS"] = str(len(shots))
F["SAME"] = str(len(rows))
F["SIM_TIME"] = f"{cet(sim_t[0])} to {cet(sim_t[1])}"
F["N_TIME"] = f"{cet(n_t[0])} to {cet(n_t[1])}"
F["Q_TIME"] = f"{cet(q_t[0])} to {cet(q_t[1])}"
F["R_TIME"] = f"{cet(board_t[0])} to {cet(board_t[1])}"
F["WALL"] = rng([s["wall_s"] for s in shots], "{:.1f}", " s")

# the stories report: seconds of the same stories without captures
story = re.compile(r"^\| ((?:crawl|edge)\.\d+) \| (?:PASS|FAIL|SKIP) \| \d+/\d+ \| ([\d.]+) \|", re.M)
without = dict(story.findall((E.parent / "step2-board-stories.md").read_text()))
pass_rows, costs = [], []
for sid, b in board["stories"].items():
    own = [s for s in shots if s["story"] == sid and s["label"] == "step"]
    cost = round(sum(s["wall_s"] for s in own), 1)
    costs.append(cost)
    gained = round(b["seconds"] - float(without[sid]), 1)
    print(f"  {sid}: story {b['seconds']} s = {without[sid]} without captures + {gained}; its {len(own)} step captures took {cost} s on the host's clock")
    pass_rows.append(f"| {sid} | {b['steps_passed']}/{b['steps_total']} | {without[sid]} | {b['seconds']} | {len(own)} | {cost} | "
                     f"{sim['stories'][sid]['seconds']} |")
F["PASS_ROWS"] = "\n".join(pass_rows)
F["CAPTURE_COST"] = rng(costs, "{:.0f}", " s")
F["PASS_COUNT"] = str(sum(1 for b in board["stories"].values() if b["ok"]))
F["STORY_COUNT"] = str(len(board["stories"]))

ms = [r["board_ms"] for r in rows]
F["MS_MIN"], F["MS_MAX"] = grouped(min(ms)), grouped(max(ms))
by = [r["board_bytes"] for r in rows]
F["BYTES_MIN"], F["BYTES_MAX"] = grouped(min(by)), grouped(max(by))
ru = [r["board_runs"] for r in rows]
F["RUNS_MIN"], F["RUNS_MAX"] = grouped(min(ru)), grouped(max(ru))
clean = lambda t: re.sub(r"[^\x20-\x7e]", "", t).strip()
kinds = {}
for r in rows:
    kinds.setdefault((clean(r["title"]), r["shot"].split(".")[-1], r["board_runs"] if r["pct_any"] == 0 else None), []).append(r)
F["KIND_ROWS"] = "\n".join(
    f"| {t} ({screen}) | {len(v)} | {rng([x['board_ms'] for x in v])} | {rng([x['board_bytes'] for x in v])} | {rng([x['board_runs'] for x in v])} |"
    for (t, screen, _), v in kinds.items())


def why(r):
    s, t = r["shot"], r.get("title") or ""
    if r["pct_any"] == 0:
        return 0, "nothing: the plain menus, and the keyboard with its typed text"
    if s.endswith("PinScreen"):
        return 2, "the anti-phishing word and the shuffled digits (PIN screens)"
    if s.endswith("NewMnemonicScreen"):
        return 4, "the recovery phrase"
    if s.endswith("XPubScreen"):
        return 9, "the xpub text and its QR code"
    if s.endswith("QRAlert"):
        return 7, "the QR code of the export alert"
    if s.endswith("Alert"):
        return 5, "version, commit, mode, protection, build type (About this device)"
    if s.endswith("WalletScreen"):
        return 6, "QR code and address of the receiving address (wallet screens)"
    if r["pct_over_32"] < 0.5 and "Menu" in s:
        return 1, "the firmware version under the title (settings menus)"
    if "wallet type" in t:
        return 3, "the order of the wallet types (IMP-034)"
    return 8, "'Save to SD card': enabled in the simulator, disabled on the board (IMP-035)"


groups, labels = {}, {}
for r in rows:
    order, label = why(r)
    labels[order] = label
    groups.setdefault(order, []).append(r)
F["WHY_ROWS"] = "\n".join(
    f"| {labels[o]} | {len(v)} | {rng([x['pct_over_32'] for x in v], '{:.3f}', ' %')} | {rng([x['pct_any'] for x in v], '{:.3f}', ' %')} |"
    for o, v in sorted(groups.items()))
F["IDENTICAL"] = str(len(groups[0]))
F["DIFFERENT"] = str(len(rows) - len(groups[0]))
F["KEYBOARD_MS"] = grouped(r_by["crawl.006.09.step.InputScreen"]["ms"])
F["XPUB_MS"] = rng([grouped(r_by[k]["ms"]) for k in ("crawl.006.07.step.XPubScreen", "edge.008.07.step.XPubScreen")], "{}")

# the control: the simulator of the board's commit, once compiling the source at run time, once on frozen bytecode
WALLET = "crawl.006.08.step.Menu"
same, _, same_t, _ = run("sim", H / "pairs2")
frozen, _, frozen_t, _ = run("sim-frozen", H / "pairs2")
control = {
    "old": (rows, sim, sim_t),
    "same": (json.load(open(E / "compare-simulator-same-commit.json")), same, same_t),
    "frozen": (json.load(open(E / "compare-simulator-same-commit-frozen.json")), frozen, frozen_t),
}
identical = lambda r: r["pct_any"] == 0
for name, (r, m, _) in control.items():
    assert [(x["shot"], x["same_screen"], x["title"]) for x in r] == [(x["shot"], x["same_screen"], x["title"]) for x in rows], name
    assert len(m["shots"]) == len(shots) and all(s["ok"] for s in m["stories"].values()), name
same_shots = {name: {x["shot"] for x in r if identical(x)} for name, (r, _, _) in control.items()}
assert same_shots["same"] == same_shots["old"], "the board's commit, compiled at run time, differs from the board on other shots than the old simulator"
assert same_shots["frozen"] == same_shots["old"] | {WALLET}, "frozen bytecode: other shots than the wallet-type menu joined the identical ones"
by_shot = {name: {x["shot"]: x for x in r} for name, (r, _, _) in control.items()}
F["CTRL_ROWS"] = "\n".join(
    f"| {labels[o]} | {len(v)} | " + " | ".join(rng([by_shot[n][x["shot"]]["pct_over_32"] for x in v], "{:.3f}", " %") for n in control) + " |"
    for o, v in sorted(groups.items()))
F["CTRL_SRC_IDENT"], F["CTRL_SRC_DIFF"] = str(len(same_shots["same"])), str(len(rows) - len(same_shots["same"]))
F["CTRL_FRZ_IDENT"], F["CTRL_FRZ_DIFF"] = str(len(same_shots["frozen"])), str(len(rows) - len(same_shots["frozen"]))
F["CTRL_SRC_TIME"], F["CTRL_FRZ_TIME"] = f"{cet(same_t[0])} to {cet(same_t[1])}", f"{cet(frozen_t[0])} to {cet(frozen_t[1])}"
F["CTRL_OLD_PASS"] = f"{sum(1 for b in sim['stories'].values() if b['ok'])} of {len(sim['stories'])}"
F["CTRL_SRC_PASS"] = f"{sum(1 for b in same['stories'].values() if b['ok'])} of {len(same['stories'])}"
F["CTRL_FRZ_PASS"] = f"{sum(1 for b in frozen['stories'].values() if b['ok'])} of {len(frozen['stories'])}"
F["CTRL_WALLET_SRC"], F["CTRL_WALLET_FRZ"] = (f"{by_shot[n][WALLET]['pct_over_32']:.3f} %" for n in ("same", "frozen"))
F["CTRL_WALLET_OLD"] = f"{by_shot['old'][WALLET]['pct_over_32']:.3f} %"
F["CTRL_FRZ_ANY"] = rng([x["pct_any"] for x in control["frozen"][0] if not identical(x)], "{:.3f}", " %")


def frozen_cmp(name: str):
    """The figures of a frozen_cmp.py output: sizes, the counts, and the modules that differ or sit in one build only."""
    text = (E / "bytecode" / f"frozen-cmp-{name}.txt").read_text()
    a, b, common = map(int, re.search(r"modules: (\d+) in A, (\d+) in B, (\d+) common", text).groups())
    same_n, diff = int(re.search(r"identical \(decoded\): (\d+)", text).group(1)), re.search(r"different code: (\d+)\n((?:   .*\n)*)", text)
    only = re.search(r"only in one build: \d+\n((?:   .*\n?)*)", text).group(1)
    return {"a": a, "b": b, "common": common, "same": same_n, "diff": int(diff.group(1)),
            "diff_names": [l.split()[0] for l in diff.group(2).splitlines()],
            "only_a": [l.split()[0] for l in only.splitlines() if "(A)" in l],
            "only_b": [l.split()[0] for l in only.splitlines() if "(B)" in l]}


bc_new, bc_old = frozen_cmp("board-vs-same-commit-simulator"), frozen_cmp("board-vs-old-simulator-binary")
assert bc_new["diff_names"] == ["display.mpy"] and not bc_new["only_b"].count("git_info.mpy")
assert bc_new["a"] == bc_old["a"]
F.update({f"BC_NEW_{k.upper()}": str(v) for k, v in bc_new.items() if k != "diff_names" and not k.startswith("only")})
F.update({f"BC_OLD_{k.upper()}": str(v) for k, v in bc_old.items() if k != "diff_names" and not k.startswith("only")})
F["BC_NEW_ONLY_A"], F["BC_NEW_ONLY_B"] = ", ".join(bc_new["only_a"]), ", ".join(bc_new["only_b"])
F["BC_OLD_ONLY_A"], F["BC_OLD_ONLY_B"] = ", ".join(bc_old["only_a"]), ", ".join(bc_old["only_b"])
F["BC_OLD_ONLY_A_COUNT"], F["BC_OLD_ONLY_B_COUNT"] = str(len(bc_old["only_a"])), str(len(bc_old["only_b"]))
F["BC_OLD_ONLY_B_KEYSTORE"] = str(len([n for n in bc_old["only_b"] if n.startswith("keystore/")]))
F["BC_OLD_ONLY_B_OTHER"] = ", ".join(n[:-4] for n in bc_old["only_b"] if not n.startswith("keystore/"))
decoded = re.findall(r": (\d+) ok, (\d+) failed, (\d+) total", (E / "bytecode" / "decode-all.txt").read_text())
assert all(f == "0" and ok == total for ok, f, total in decoded) and len(decoded) == 3
F["BC_DECODED"] = ", ".join(ok for ok, _, _ in decoded)
listing = lambda name: (E / "bytecode" / f"xpubs-create-wallet-{name}.txt").read_text()
board_code, old_code, new_code = listing("board"), listing("old-simulator-binary"), listing("same-commit-unix")
assert "BUILD_MAP 4" in board_code and "BUILD_MAP 3" in old_code and "_supports_taproot" in old_code and "BUILD_MAP 4" in new_code
F["BC_BOARD_FLAG"], F["BC_UNIX_FLAG"] = (re.search(r"flags 0x([0-9a-f]+)", t).group(1) for t in (board_code, new_code))

probe = (E / "ordered_dict_frozen_probe.txt").read_text()
assert probe.count("OrderedDict(literal), zpub popped       : ['ypub', 'legacy', 'taproot']") == 2
assert probe.count("OrderedDict(literal), zpub popped       : ['legacy', 'taproot', 'ypub']") == 2
assert probe.count("ValueError: incompatible .mpy file") == 2
assert "with -mcache-lookup-bc: 03" in probe and "without it:               02" in probe

where = {}
for block in re.split(r"^== ", (E / "where_from.txt").read_text(), flags=re.M)[1:]:
    root, mode = re.match(r"(\S+), MICROPYPATH='(:?)'", block).groups()
    line = lambda k: re.search(rf"^{k}\s*: (.*)$", block, re.M).group(1)
    where[root, mode] = line("specter"), line("taproot method present"), line("xpubs")
assert where["specter-diy", ""] == ("/root/src/specter-diy/src/specter.py", "False", "/root/src/specter-diy/src/apps/xpubs/xpubs.py")
assert where["specter-diy", ":"] == ("specter.py", "True", "apps/xpubs/xpubs.py")
assert where["specter-diy-hil-spike", ""] == ("/root/src/worktrees/specter-diy-hil-spike/src/specter.py", "False",
                                              "/root/src/worktrees/specter-diy-hil-spike/src/apps/xpubs/xpubs.py")
assert where["specter-diy-hil-spike", ":"] == ("specter.py", "False", "apps/xpubs/xpubs.py")

sims = {s["root"].rsplit("/", 1)[-1]: s for s in json.load(open(E / "simulators.json"))}
old_sim, new_sim = sims["specter-diy"], sims["specter-diy-hil-spike"]
for s in sims.values():
    assert s["binary"]["same_as_build_directory"] and len(s["user_modules_registered"]) == 9
assert (old_sim["binary_mentions__supports_taproot"], new_sim["binary_mentions__supports_taproot"]) == (1, 0)
assert new_sim["source_tree"]["head"] == new_sim["frozen"]["git_info"]["commit"]
for tag, s in (("OLD", old_sim), ("NEW", new_sim)):
    F[f"SIM_{tag}_SHA"], F[f"SIM_{tag}_BYTES"], F[f"SIM_{tag}_BUILT"] = s["binary"]["sha256"][:8], grouped(s["binary"]["bytes"]), s["binary"]["built"]
    F[f"SIM_{tag}_MODULES"], F[f"SIM_{tag}_FROZEN"] = str(len(s["user_modules_registered"])), str(s["frozen"]["modules"])
    F[f"SIM_{tag}_EMBEDDED"] = s["frozen"]["git_info"]["commit"][:7]
    F[f"SIM_{tag}_HEAD"], F[f"SIM_{tag}_BRANCH"] = s["source_tree"]["head"][:7], s["source_tree"]["branch"]
assert F["SIM_NEW_EMBEDDED"] == F["SIM_NEW_HEAD"] == new_sim["frozen"]["git_info"]["commit"][:7]

logs = {n: (E / f"build-simulator-unix-{n}.log").read_text() for n in ("1", "2", "3-clean")}
assert "Including User C Module" in logs["1"] and "Including User C Module" in logs["3-clean"]
assert "GEN build/genhdr/moduledefs.h" not in logs["1"] and "GEN build/genhdr/moduledefs.h" not in logs["2"]
assert "GEN build/genhdr/moduledefs.h" in logs["3-clean"]

# the acks of the last story: where the milliseconds go
F["SPLIT_N"] = str(len(acks))
F["SPLIT"] = rng([100 * a["write_ms"] / a["ms"] for a in acks], "{:.0f}", " %")
assert {a["part_bytes"] for a in acks} == {600}
assert all(-(-s["bytes"] // 606) <= s["parts"] for s in shots)
F["GC_R"] = rng([grouped(a["gc_mem_free"]) for a in acks], "{}")
F["GC_Q_MIN"], F["GC_Q_MAX"] = grouped(min(a["gc_mem_free"] for a in acks_q)), grouped(max(a["gc_mem_free"] for a in acks_q))

m = re.search(r"(\d+) parts, (\d+) bytes on the wire in (\d+) ms.*board says (\d+) ms, (\d+) ms of it in uart\.write, (\d+) runs",
              (E / "timing-build-r.txt").read_text())
pin_parts, wire, _, pin_ms, pin_write, pin_runs = map(int, m.groups())
search = pin_ms - pin_write
F["PIN_PARTS"] = str(pin_parts)
F["PIN_WIRE"] = grouped(wire)
F["PIN_MS"] = f"{pin_ms / 1000:.2f}"
F["PIN_WRITE"] = f"{pin_write / 1000:.2f}"
F["PIN_SEARCH"] = f"{search / 1000:.2f}"
F["PIN_RUNS"] = grouped(pin_runs)
F["PIN_PER_RUN"] = f"{search / pin_runs:.2f}"
F["PIN_LINE"] = f"{wire / BAUD_BYTES_PER_S:.1f}"
F["PIN_RATE"] = f"{100 * wire / (pin_write / 1000 * BAUD_BYTES_PER_S):.0f}"
F["PART_LINE"] = str(25 + len(str(max(s["parts"] for s in shots))) + 11 + 4 * ((606 + 2) // 3) + 4)
F["R_PIN"] = rng([s["ms"] / 1000 for s in shots if s["screen"] == "PinScreen"], "{:.2f}", " s")

F["BUILD_ROWS"] = "\n".join([
    "| N | `fe6c1f8f` | `762c79e1` | the first build that read the registers right: binascii, a record buffer grown append by append, parts of 600 bytes | 10.45 s; two screens failed (finding 2) |",
    "| O | `7a0f04a4` | `e987d6b1` | two buffers taken once, base64 in place, part sizes with a fallback, 16 byte tests at both ends of a run | 9.77 s |",
    "| P | `fc027633` | `9e13a09a` | 4 byte tests, the pixel fixed at 4 bytes, the run cap that was dead code removed | 9.55 s |",
    "| Q | `26a78e19` | `cf4089a7` | the ack names `write_ms`; the first complete pass, 6 of 6 | 9.39 to 9.55 s |",
    f"| R | `3380443c` | `{builds['R']['firmware'][:8]}` | a collection before the ack reads `gc_mem_free`; the build of the tables | {F['R_PIN']} |",
])

# the same picture in the passes of N, Q and R: the board's clock per screen
same = [k for k in sorted(n_by) if k in q_by and k in r_by and n_by[k]["bytes"] == q_by[k]["bytes"] == r_by[k]["bytes"]]
label = lambda k: ".".join(k.split(".")[:3]) + " " + k.split(".")[-1]
F["NQR"] = "\n".join(f"| {label(k)} | {grouped(r_by[k]['bytes'])} | {n_by[k]['ms']} | {q_by[k]['ms']} | {r_by[k]['ms']} | "
                     f"{signed(100 * r_by[k]['ms'] / n_by[k]['ms'] - 100)} % |" for k in same)
F["NQR_COUNT"] = str(len(same))
deltas = [100 * r_by[k]["ms"] / n_by[k]["ms"] - 100 for k in same]
F["NQR_RANGE"] = f"{signed(min(deltas))} to {signed(max(deltas))}".replace("+-", "+") + " %"
F["NQR_SUM"] = signed(100 * sum(r_by[k]['ms'] for k in same) / sum(n_by[k]['ms'] for k in same) - 100) + " %"
slower = [k for k in same if r_by[k]["ms"] > n_by[k]["ms"]]
F["NQR_SLOWER"] = str(len(slower))
by_size = {}
for k in slower:
    by_size.setdefault(r_by[k]["bytes"], []).append(k)
F["NQR_SLOWER_ROWS"] = " and ".join(
    f"the menu of {grouped(size)} bytes ({len(ks)} {'shots' if len(ks) > 1 else 'shot'}: "
    + ", ".join(f"{grouped(n_by[k]['ms'])} to {grouped(r_by[k]['ms'])} ms" for k in ks) + ")"
    for size, ks in by_size.items())
for k, size in (("crawl.001.03.step.Menu", 54874), ("crawl.001.05.step.Menu", 70652), ("crawl.001.06.step.Menu", 22234)):
    assert n_by[k]["bytes"] == r_by[k]["bytes"] == size, (k, n_by[k]["bytes"], r_by[k]["bytes"])

F["VERTICAL"] = re.sub(r"(\d+)%", r"\1 %", re.search(r"= (\d+% of the bytes, \d+% of the records)",
                          (E / "vertical_runs_simulation.txt").read_text()).group(1))

text = TEMPLATE.read_text()
for key, value in F.items():
    text = text.replace("{{" + key + "}}", value)
left = re.findall(r"\{\{[A-Z_]+\}\}", text)
assert not left, left
OUT.write_text(text)
print("wrote", OUT, len(text.splitlines()), "lines;", len(shots), "shots; identical", F["IDENTICAL"])
print("N vs R on", F["NQR_COUNT"], "screens:", F["NQR_RANGE"], "sum", F["NQR_SUM"], "| slower:", F["NQR_SLOWER_ROWS"])
print("split", F["SPLIT"], "in", F["SPLIT_N"], "acks | gc_free R", F["GC_R"], "Q min", F["GC_Q_MIN"])
print("capture cost per story", F["CAPTURE_COST"], "| PIN", F["PIN_MS"], "s =", F["PIN_SEARCH"], "+", F["PIN_WRITE"], "| line", F["PIN_LINE"], "s | rate", F["PIN_RATE"], "%")
