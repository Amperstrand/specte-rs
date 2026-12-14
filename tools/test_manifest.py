#!/usr/bin/env python3
"""What tools/manifest.py reads, on small files written for the purpose.

  .venv/bin/python tools/test_manifest.py

The files have what the real ones have: the log of a gate with its Robot outputs, the
`image.json` of a build, a `journey.json` of the board and one of the loopback, the
`commands.json` of the host's table, the `board.json` of the worker, and the log of a run of
the story suites on the board and on the simulator. Two little checkouts of git and a little
legacy tree stand for the trees a manifest is checked against.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import manifest  # noqa: E402

START = "2026-12-10T16:42:25.356612"
PIN = "8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf"
BINARY = "0" * 64
SHA = "f" * 64
COUNTS = ("tests", "passed", "failed", "skipped", "other")


def robot(target: str, statuses: list[str], start=START) -> str:
    """The output of a Robot suite whose every test starts a device of `target`."""
    tests = "".join(
        f'<test id="t{n}" name="story.{n}"><kw name="Start Device"><msg level="INFO">'
        f'Starting device target={target} network=regtest</msg></kw>'
        f'<status status="{status}" start="{start}" elapsed="0.5"></status></test>'
        for n, status in enumerate(statuses))
    return ('<robot generator="Robot 7.5.1 (Python 3.12.3 on linux)"><suite name="Generated" id="s1">'
            f'<status status="PASS" start="{start}" elapsed="1.0"></status>{tests}</suite></robot>')


def gate_log(steps: list[tuple[str, str]], shape=(132, 274, 108), legacy=None,
             mode="all", extra_steps: list[tuple[str, str]] | None = None) -> str:
    """The log of a gate: when it ran, what it counted of the spec, the line of its legacy map,
    its Robot steps with the summary lines of each, and its result."""
    text = f"gate run mode={mode} at=2026-12-10T16:42:24+01:00\n\n== compiled spec is up to date\n"
    text += f"stories: {shape[0]}\ntransitions: 123/{shape[1]} fired\nstates: 75/{shape[2]} seen\n\n"
    if legacy is not None:
        text += "== legacy map is what the tree gives\n"
        text += f"legacy {legacy}: 47 UX items -> ported 6, stubbed 30, specified 5, hardware-only 0, missing 6\n\n"
    for heading, body in extra_steps or []:
        text += f"== {heading}\n"
        if body:
            text += f"{body}\n"
        text += "\n"
    for target, summary in steps:
        text += f"== Robot: target={target}\n{summary}\n\n"
    return text + "== port map rows are what this gate run proves\n== gate result: PASS\n"


def image(commit: str, tree: str, lock: str, channel="1.100.1") -> dict:
    return {"commit": commit, "tree": tree, "differs": [], "toolchain": "rustc 1.100.1 (20ddd0171 2026-11-25)",
            "lock": lock, "built": "2026-12-10T15:15:25Z", "pin": {"channel": channel},
            "image": {"bytes": 1631612, "crc32": "0xe0a60e60", "sha256": SHA},
            "cargo": "cargo 1.100.1 (3acc79c0c 2026-11-05)"}


LOOPBACK_STEP = "== Loopback: the device application on the host replays what the spec model and the legacy simulator judged (4 loopbacks at once, the real wallet, a fresh card in each)"
# the table the tool of the step prints, shortened to its last row: the row the gate judges
LOOPBACK_TABLE = ("file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs\n"
                  "TOTAL                          72        72       0       0        72      72      0      0   208.3")
# the two Robot executors of the gate since 2026-12-13: it runs no leg of rust_sim
EXECUTORS = (("spec", "spec"), ("legacy", "legacy_sim"))
FW_STEP = "rust/board: the firmware checks for its target, the default image with the wallet"
FW_STEP_TWO_IMAGES = "rust/board: the firmware checks for its target, with and without the wallet"
HOST_TESTS_STEP = "rust/board: the host tests of the board workspace (card, device, render)"


def with_loopback(log: str, body: str) -> str:
    """The log of a gate with the step of the loopback where the gate has it: after the Robot
    steps and before the port map. `body` is what the step wrote under its heading."""
    return log.replace("== port map rows are what this gate run proves",
                       f"{LOOPBACK_STEP}\n{body}\n\n== port map rows are what this gate run proves", 1)


IDENTITY = {"board": "STM32F469I-DISCO", "chip": "1E0036000D50315239353020", "crypto": "specte-wallet",
            "entropy": "stm32-rng", "image": {"bytes": 1631612, "crc32": "0xe0b03a60"}, "spec": PIN, "wallet": True}
EXPECTED = {"bytes": 1631612, "crc32": "0xe0b03a60", "sha256": SHA}


def journey(target="rfc2217://ai-legion-small:59523", verdicts=(True, False)) -> dict:
    return {"began": "2026-12-10T15:19:58Z", "target": target, "identity": IDENTITY, "image_expected": EXPECTED,
            "journeys": [{"name": f"j{n}", "ok": ok, "checks": {"a": True, "b": ok}} for n, ok in enumerate(verdicts)],
            "ok": all(verdicts)}


def suite_log(target: str, suite: str, stories: dict, said: dict | None = None, simulator: dict | None = None,
              summary=True, verdict: str | None = None) -> str:
    """The log of a run of the story suites: a line per story, and the summary at the end
    unless the run did not end."""
    word = {True: "PASS", False: "FAIL", "skip": "SKIP", None: "NONE"}
    text = ""
    for name, story in stories.items():
        if story["ok"] is None:
            text += f"{name:<9} NONE not run: the run stopped\n"
        else:
            text += f"{name:<9} {word[story['ok']]} {story['steps']}/{story['steps']} steps   4.8 s\n"
    if not summary:
        return text
    count = {verdict: sum(1 for story in stories.values() if story["ok"] == verdict)
             for verdict in (True, False, "skip", None)}
    data = {"target": target, "suite": suite, "stories": stories,
            **(said or {"passed": count[True], "failed": count[False], "skipped": count["skip"],
                        "not_judged": count[None]})}
    if target == "serial":
        data["board"], data["identity"] = {"sd": False}, {"spec": PIN, "board": "STM32F469I-DISCO", "firmware": None}
    if simulator:
        data["simulator"] = simulator
    if verdict is not None:
        data["verdict"] = verdict
    return text + json.dumps(data) + "\n"


def git(where: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "commit.gpgsign=false", *args], capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(done.stderr)
    return done.stdout.strip()


def checkout(where: Path, lock: str, pin=PIN) -> None:
    """A little checkout: the lock of the board, the spec that names `pin`, the pin of the toolchain."""
    for folder in ("rust/board", "rust/model", "spec"):
        (where / folder).mkdir(parents=True)
    (where / "rust" / "board" / "Cargo.lock").write_text(lock)
    (where / "rust" / "board" / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.100.1"\n')
    (where / "spec" / "theme.json").write_text(json.dumps({"legacy_commit": pin}))
    (where / "rust" / "model" / "spec.json").write_text(json.dumps(
        {"legacy_commit": pin, "states": [{}, {}], "transitions": [{}, {}, {}], "stories": [{}, {}, {}, {}]}))
    git(where, "init", "-q")
    git(where, "add", "-A")
    git(where, "commit", "-q", "-m", "a tree")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def counts(entry: dict) -> dict:
    return {key: entry[key] for key in COUNTS}


class Tool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.dir = self.home / "run"
        self.dir.mkdir()

    def write(self, name: str, text) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text))
        return path

    def main(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        argv = [str(self.dir) if arg == "" else arg for arg in args] or [str(self.dir)]
        if argv[0].startswith("-") and argv[0] != "--check":
            argv.insert(0, str(self.dir))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = manifest.main(argv)
        return code, out.getvalue(), err.getvalue()

    def manifest(self) -> dict:
        code, out, err = self.main("")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def refused(self, *args: str) -> str:
        """The exit code is 2, nothing is on stdout, and stderr says why."""
        code, out, err = self.main(*args)
        self.assertEqual(code, 2, out)
        self.assertEqual(out, "")
        return err

    def suite(self, data: dict, name: str, target=None) -> dict:
        return next(entry for entry in data["suites"] if entry["name"] == name and target in (None, entry.get("target")))

    def at(self, data: dict, fact: str):
        for part in fact.split("."):
            data = data[part]
        return data

    # each field from the file that holds it

    def test_an_image_names_the_tree_the_toolchain_and_the_lock(self):
        self.write("image.json", image("a" * 40, "b" * 40, "c" * 64))
        data = self.manifest()
        self.assertEqual(data["tree"]["commit"], {"value": "a" * 40, "from": ["image.json:commit"]})
        self.assertEqual(data["tree"]["tree"], {"value": "b" * 40, "from": ["image.json:tree"]})
        self.assertEqual(data["lock"], {"value": {"file": "rust/board/Cargo.lock", "sha256": "c" * 64},
                                       "from": ["image.json:lock"]})
        self.assertEqual(data["toolchain"]["rustc"], {"value": "rustc 1.100.1 (20ddd0171 2026-11-25)",
                                                      "from": ["image.json:toolchain"]})
        self.assertEqual(data["toolchain"]["cargo"], {"value": "cargo 1.100.1 (3acc79c0c 2026-11-05)",
                                                     "from": ["image.json:cargo"]})
        self.assertEqual(data["toolchain"]["pin"], {"value": "1.100.1", "from": ["image.json:pin.channel"]})
        self.assertEqual(data["image"]["sha256"], {"value": SHA, "from": ["image.json:image.sha256"]})
        self.assertEqual(data["run"]["began"], {"value": [{"value": "2026-12-10T15:15:25Z", "from": "image.json:built"}]})
        self.assertEqual(data["kinds"], ["image"])

    def test_a_gate_says_when_it_ran_and_what_it_counted(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed\n24 tests, 24 passed, 0 failed\n"
                                                "72 tests, 72 passed, 0 failed"),
                                               ("legacy_sim", "72 tests, 72 passed, 0 failed")]))
        for target in ("spec", "legacy_sim"):
            self.write(f"build/robot-{target.split('_')[0]}/output.xml", robot(target, ["PASS"] * 72))
        data = self.manifest()
        self.assertEqual(data["run"]["mode"], {"value": "all", "from": ["build/gate.log:1"]})
        self.assertEqual(data["run"]["began"]["value"][0]["value"], "2026-12-10T16:42:24+01:00")
        self.assertEqual([(r["value"], r["from"].startswith("build/gate.log:")) for r in data["run"]["result"]["value"]],
                         [("PASS", True)])
        self.assertEqual(data["spec"]["shape"], {"value": {"stories": 132, "transitions": 274, "states": 108},
                                                "from": ["build/gate.log:lines 4, 5, 6"]})
        self.assertEqual([entry["name"] for entry in data["executors"]], ["legacy_sim", "spec"])
        for target in ("spec", "legacy_sim"):
            entry = self.suite(data, target)
            self.assertNotIn("complete", entry)       # nothing says that a Robot suite ran to its end
            self.assertIn("nothing says whether the suite ran to its end", entry["note"])
            self.assertEqual(counts(entry), {"tests": 72, "passed": 72, "failed": 0, "skipped": 0, "other": 0})
            sources = sorted(entry["from"])
            self.assertTrue(sources[0].startswith("build/gate.log:"), sources)
            self.assertTrue(sources[1].startswith(f"build/robot-{target.split('_')[0]}/output.xml"), sources)
            self.assertEqual(entry["start"], START)
        self.assertEqual({executor["from"][1].split(":")[0] for executor in data["executors"]},
                         {"build/robot-spec/output.xml", "build/robot-legacy/output.xml"})

    def test_a_gate_leaves_no_word_of_its_tree_its_toolchain_its_lock_or_its_oracle(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        data = self.manifest()
        self.assertEqual(sorted(data["kinds"]), ["gate", "robot"])
        for fact in ("tree.commit", "tree.tree", "toolchain.rustc", "toolchain.pin", "lock", "oracle.spec_names",
                     "oracle.simulator_names", "oracle.legacy_tree", "oracle.binary", "spec.revision", "crypto.backend",
                     "image.sha256"):
            self.assertIsNone(self.at(data, fact)["value"], fact)
            self.assertTrue(self.at(data, fact)["why"], fact)
        self.assertIn("tools/gate.sh writes none", data["tree"]["commit"]["why"])
        self.assertIn("writes none of it", data["oracle"]["simulator_names"]["why"])
        self.assertNotIn("nothing under build/ does", data["oracle"]["spec_names"]["why"])

    def test_the_line_of_the_legacy_map_names_the_commit_of_the_inventory_of_the_tree(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")], legacy=PIN))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.assertEqual(self.manifest()["oracle"]["spec_names"],
                         {"value": PIN, "from": ["build/gate.log:9: the commit of the legacy inventory of the tree"]})

    def test_what_an_earlier_gate_left_under_build_is_not_read_as_this_gate(self):
        steps = [("spec", "6 tests, 6 passed, 0 failed"), ("legacy_sim", "6 tests, 6 passed, 0 failed")]
        self.write("build/gate.log", gate_log(steps, extra_steps=[("Rust model replays the stories", "")]))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write("build/robot-legacy/output.xml", robot("legacy_sim", ["PASS"] * 6))
        # the leg the gate no longer runs (rust_sim): what a gate of an earlier tree left, a target not run
        self.write("build/robot-rust/output.xml", robot("rust_sim", ["PASS", "FAIL"]))
        self.write("build/old/robot-spec/output.xml", robot("spec", ["FAIL"], start="2026-12-10T10:00:00.000000"))
        self.write("build/board-image/image.json", image("a" * 40, "b" * 40, "c" * 64))
        self.write("build/gate-cargo-test.log", "running 12 tests\ntest result: ok. 12 passed; 0 failed\n")   # the gate's own
        data = self.manifest()
        self.assertEqual([(entry["name"], entry["tests"]) for entry in data["suites"]],
                         [("cargo-test", 12), ("legacy_sim", 6), ("spec", 6)])
        self.assertEqual(data["refused"], [])
        self.assertEqual([entry["file"] for entry in data["not_of_this_run"]],
                         ["build/board-image/image.json", "build/old/robot-spec/output.xml",
                          "build/robot-rust/output.xml"])
        for entry, words in zip(data["not_of_this_run"], ("the gate writes no image.json", "older than build/gate.log",
                                                           "not a step of build/gate.log")):
            self.assertIn(words, entry["why"])
        self.assertIsNone(data["tree"]["commit"]["value"])

    def test_a_gate_recognizes_cargo_board_host_tests_and_firmware_checks(self):
        extra = [
            ("Rust model replays the stories", ""),
            (HOST_TESTS_STEP, ""),
            (FW_STEP, ""),
        ]
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")], extra_steps=extra))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write(
            "build/gate-cargo-test.log",
            "test result: ok. 100 passed; 0 failed; 2 ignored; 0 measured; 0 filtered out; finished in 0.40s\n"
            "test result: ok. 50 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.12s\n",
        )
        self.write(
            "build/gate-board-host-test.log",
            "test result: ok. 14 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.10s\n"
            "test result: ok. 210 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.88s\n",
        )
        self.write("build/gate-board-check.log", "warning: unused variable: `x`\n")
        data = self.manifest()
        self.assertEqual(data["not_of_this_run"], [])
        self.assertEqual(data["refused"], [])
        self.assertEqual(sorted(data["kinds"]), ["cargo", "cargo-check", "gate", "robot"])
        cargo = self.suite(data, "cargo-test")
        self.assertEqual(counts(cargo), {"tests": 152, "passed": 150, "failed": 0, "skipped": 2, "other": 0})
        self.assertEqual((cargo["suites"], cargo["ignored"], cargo["kind"]), (2, 2, "cargo"))
        board = self.suite(data, "board-host-test")
        self.assertEqual(counts(board), {"tests": 225, "passed": 224, "failed": 0, "skipped": 1, "other": 0})
        self.assertEqual((board["suites"], board["ignored"], board["kind"]), (2, 1, "cargo"))
        self.assertEqual([(entry["name"], entry["status"], entry["errors"], entry["warnings"], entry["features"])
                          for entry in data["checks"]], [("board-check", "PASS", 0, 1, [])])

    def test_the_wallet_check_log_is_read_beside_the_gate_log_of_an_earlier_tree_and_no_other(self):
        """Since 2026-12-13 the gate checks one image. The log of the wallet check is read as a
        check only beside the `gate.log` of a gate that checked two images; beside the log of a
        gate that checked one it is what an earlier gate left."""
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")],
                                              extra_steps=[(HOST_TESTS_STEP, ""), (FW_STEP, "")]))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write("build/gate-board-check.log", "\n")
        self.write("build/gate-board-check-wallet.log", "warning: unused variable: `x`\n")
        data = self.manifest()
        self.assertEqual([entry["name"] for entry in data["checks"]], ["board-check"])
        self.assertEqual([(entry["file"], entry["why"]) for entry in data["not_of_this_run"]],
                         [("build/gate-board-check-wallet.log",
                           "not a step of build/gate.log: the gate ran no step for gate-board-check-wallet.log")])

        self.dir = self.home / "two-images"
        self.dir.mkdir()
        self.write("build/gate.log", gate_log(
            [("spec", "6 tests, 6 passed, 0 failed")],
            extra_steps=[(HOST_TESTS_STEP, ""),
                         (FW_STEP_TWO_IMAGES, "error: could not compile `specte-board`\n"
                                              "GATE FAILED: firmware check (wallet) (exit status 101)")],
        ))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write("build/gate-board-check.log", "\n")
        self.write("build/gate-board-check-wallet.log",
                   "error[E0433]: failed to resolve\nerror: could not compile `specte-board`\n")
        data = self.manifest()
        self.assertEqual(data["not_of_this_run"], [])
        checks = {entry["name"]: entry for entry in data["checks"]}
        self.assertEqual(sorted(checks), ["board-check", "board-check-wallet"])
        self.assertEqual((checks["board-check"]["status"], checks["board-check"]["errors"],
                          checks["board-check"]["warnings"], checks["board-check"]["features"]),
                         ("PASS", 0, 0, []))
        self.assertEqual((checks["board-check-wallet"]["status"], checks["board-check-wallet"]["errors"],
                          checks["board-check-wallet"]["warnings"], checks["board-check-wallet"]["features"]),
                         ("FAIL", 2, 0, ["wallet"]))
        self.assertIn("GATE FAILED: firmware check (wallet)", checks["board-check-wallet"]["why"])

    def test_the_step_of_the_loopback_is_counted_and_its_files_are_the_gate_s_own(self):
        steps = [("spec", "72 tests, 72 passed, 0 failed"), ("legacy_sim", "72 tests, 72 passed, 0 failed")]
        for folder, target in EXECUTORS:
            self.write(f"build/robot-{folder}/output.xml", robot(target, ["PASS"] * 72))
        log = with_loopback(gate_log(steps), f"{LOOPBACK_TABLE}\n72 tests, 72 passed, 0 failed")
        self.write("build/gate.log", log)
        # what the step leaves: the log of its whole run, a record of the tool, and the log of a
        # shard, which would read as the log of a run of the story suites on the loopback
        self.write("build/gate-loopback.log", f"{LOOPBACK_TABLE}\ntotal 208.3 s, exit 0\n")
        self.write("build/loopback-shadow/result.json", {"exit_code": 0, "stories": {}})
        self.write("build/loopback-shadow/shards/recorded/shard-0.log",
                   suite_log("loopback", "recorded", {f"story.{n}": {"ok": True, "steps": 3} for n in range(3)}))
        data = self.manifest()
        entry = self.suite(data, "loopback")
        self.assertEqual(counts(entry), {"tests": 72, "passed": 72, "failed": 0, "skipped": 0, "other": 0})
        heading = log[:log.index(LOOPBACK_STEP)].count("\n") + 1
        self.assertEqual((entry["kind"], entry["complete"]), ("loopback", True))   # one line for the whole run
        self.assertNotIn("note", entry)
        self.assertEqual(entry["from"], [f"build/gate.log:{heading + 3}: the last summary line of the step"])
        self.assertIn("loopback", data["kinds"])
        loopback = next(executor for executor in data["executors"] if executor["name"] == "loopback")
        self.assertEqual(loopback["from"], [f"build/gate.log:{heading}"])
        self.assertEqual((data["not_of_this_run"], data["refused"]), ([], []))

        # a story failed on the loopback: said as it is, and the run ended whole all the same
        self.dir = self.home / "failed"
        self.dir.mkdir()
        for folder, target in EXECUTORS:
            self.write(f"build/robot-{folder}/output.xml", robot(target, ["PASS"] * 72))
        self.write("build/gate.log", with_loopback(gate_log(steps).replace("== gate result: PASS", "== gate result: FAIL"),
                                                   f"{LOOPBACK_TABLE}\n72 tests, 71 passed, 1 failed\n"
                                                   "GATE FAILED: loopback (exit status 1)"))
        entry = self.suite(self.manifest(), "loopback")
        self.assertEqual((counts(entry), entry["complete"]),
                         ({"tests": 72, "passed": 71, "failed": 1, "skipped": 0, "other": 0}, True))

        # fewer stories than the executors judged: the run did not end whole
        self.dir = self.home / "short"
        self.dir.mkdir()
        for folder, target in EXECUTORS:
            self.write(f"build/robot-{folder}/output.xml", robot(target, ["PASS"] * 72))
        self.write("build/gate.log", with_loopback(gate_log(steps), f"{LOOPBACK_TABLE}\n38 tests, 38 passed, 0 failed"))
        entry = self.suite(self.manifest(), "loopback")
        self.assertEqual((counts(entry)["tests"], entry["complete"]), (38, False))
        self.assertIn("38 tests here and 72 on spec and legacy_sim: fewer than", entry["why"])

        # a gate that ran no step of the loopback: what lies under build/loopback-shadow is not of this run
        self.dir = self.home / "no-step"
        self.dir.mkdir()
        self.write("build/gate.log", gate_log(steps[:1]))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 72))
        self.write("build/loopback-shadow/shards/recorded/shard-0.log",
                   suite_log("loopback", "recorded", {f"story.{n}": {"ok": True, "steps": 3} for n in range(3)}))
        self.write("build/gate-loopback.log", f"{LOOPBACK_TABLE}\n")
        data = self.manifest()
        self.assertEqual([entry["name"] for entry in data["suites"]], ["spec"])
        self.assertNotIn("loopback", data["kinds"])
        self.assertEqual([entry["file"] for entry in data["not_of_this_run"]],
                         ["build/loopback-shadow/shards/recorded/shard-0.log"])

    def test_board_host_test_failures_and_firmware_check_failures_are_recorded(self):
        extra = [
            (HOST_TESTS_STEP, ""),
            (
                FW_STEP,
                "error: could not compile `specte-board`\nGATE FAILED: firmware check (exit status 101)",
            ),
        ]
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")], extra_steps=extra))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write(
            "build/gate-board-host-test.log",
            "test result: ok. 14 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.10s\n"
            "test result: FAILED. 209 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.88s\n",
        )
        self.write("build/gate-board-check.log", "error[E0433]: failed to resolve\nerror: could not compile `specte-board`\n")
        data = self.manifest()
        board = self.suite(data, "board-host-test")
        self.assertEqual(counts(board), {"tests": 224, "passed": 223, "failed": 1, "skipped": 0, "other": 0})
        self.assertEqual((board["suites"], board["failed_suites"]), (2, 1))
        self.assertEqual([(entry["name"], entry["status"], entry["errors"]) for entry in data["checks"]],
                         [("board-check", "FAIL", 2)])
        self.assertIn("GATE FAILED: firmware check (exit status 101)", data["checks"][0]["why"])

    def test_stale_or_unrun_board_logs_land_in_not_of_this_run(self):
        self.write("build/gate.log", gate_log([("legacy_sim", "6 tests, 6 passed, 0 failed")], mode="legacy"))
        self.write("build/robot-legacy/output.xml", robot("legacy_sim", ["PASS"] * 6))
        self.write("build/gate-board-host-test.log", "test result: ok. 10 passed; 0 failed; 0 ignored; 0 measured\n")
        self.write("build/gate-board-check.log", "\n")
        self.write("build/gate-board-check-wallet.log", "\n")
        data = self.manifest()
        self.assertEqual([entry["name"] for entry in data["suites"]], ["legacy_sim"])
        self.assertEqual(data["checks"], [])
        self.assertEqual([entry["file"] for entry in data["not_of_this_run"]],
                         ["build/gate-board-check-wallet.log", "build/gate-board-check.log",
                          "build/gate-board-host-test.log"])

    def test_board_logs_in_subdirectory_or_older_than_gate_are_not_of_this_run(self):
        extra = [
            (HOST_TESTS_STEP, ""),
            (FW_STEP, ""),
        ]
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")], extra_steps=extra))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        old_log = self.write("build/gate-board-host-test.log", "test result: ok. 10 passed; 0 failed\n")
        old_ts = dt.datetime.fromisoformat("2026-12-10T16:42:24+01:00").timestamp() - 3600
        os.utime(old_log, (old_ts, old_ts))
        self.write("build/old/gate-board-check.log", "\n")
        data = self.manifest()
        self.assertEqual([entry["name"] for entry in data["suites"]], ["spec"])
        self.assertEqual(data["checks"], [])
        self.assertEqual([entry["file"] for entry in data["not_of_this_run"]],
                         ["build/gate-board-host-test.log", "build/old/gate-board-check.log"])
        self.assertIn("older than build/gate.log", data["not_of_this_run"][0]["why"])
        self.assertIn("not beside build/gate.log", data["not_of_this_run"][1]["why"])

    def test_board_host_test_compile_error_and_standalone_firmware_check(self):
        extra = [(HOST_TESTS_STEP, "")]
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")], extra_steps=extra))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write("build/gate-board-host-test.log", "error: could not compile `specte-device`\n")
        data = self.manifest()
        board = self.suite(data, "board-host-test")
        self.assertEqual((board["complete"], board["tests"], board["errors"]), (False, 0, 1))
        self.assertIn("cargo exited with errors", board["why"])

        # Standalone empty firmware check cannot claim PASS without gate.log
        self.dir = self.home / "standalone"
        self.dir.mkdir()
        self.write("gate-board-check.log", "\n")
        alone = self.manifest()
        self.assertEqual(alone["checks"][0]["status"], None)
        self.assertIn("exit status is not in this file", alone["checks"][0]["why"])

        # Killed firmware check with empty log still reads FAIL from gate.log
        self.dir = self.home / "killed"
        self.dir.mkdir()
        self.write("build/gate.log", gate_log(
            [("spec", "6 tests, 6 passed, 0 failed")],
            extra_steps=[(FW_STEP, "GATE FAILED: firmware check (exit status 137)")],
        ))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        self.write("build/gate-board-check.log", "\n")
        killed = self.manifest()
        self.assertEqual(killed["checks"][0]["status"], "FAIL")
        self.assertIn("exit status 137", killed["checks"][0]["why"])

        # Standalone cargo log without test result or error lines is refused
        self.dir = self.home / "bad-cargo"
        self.dir.mkdir()
        self.write("gate-board-host-test.log", "just random noise\n")
        self.assertIn("gate-board-host-test.log", self.refused())

    def test_a_robot_step_that_stopped_early_is_said_to_have_fewer_tests_than_the_others(self):
        lines = "6 tests, 6 passed, 0 failed\n24 tests, 24 passed, 0 failed\n38 tests, 38 passed, 0 failed"
        self.write("build/gate.log", gate_log([("spec", lines), ("legacy_sim", "72 tests, 72 passed, 0 failed")]))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 38))
        self.write("build/robot-legacy/output.xml", robot("legacy_sim", ["PASS"] * 72))
        entry = self.suite(self.manifest(), "spec")
        self.assertEqual(counts(entry), {"tests": 38, "passed": 38, "failed": 0, "skipped": 0, "other": 0})
        self.assertEqual((entry["complete"], entry["why"]), (False, "38 tests here and 72 on legacy_sim: fewer "
                         "than the other executors of this gate ran, so this one did not run to its end"))
        self.assertIn("nothing says whether the suite ran to its end", entry["note"])

    def test_a_step_read_from_the_log_alone_is_said_to_be(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        entry = self.suite(self.manifest(), "spec")
        self.assertEqual(counts(entry), {"tests": 6, "passed": 6, "failed": 0, "skipped": 0, "other": 0})
        self.assertNotIn("complete", entry)
        self.assertIn("nothing says whether the suite ran to its end", entry["note"])

    def test_a_file_that_is_no_record_is_named_and_the_rest_of_the_run_is_read(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        self.write("build/robot-spec/output.xml", "<robot><suite name='Generated'></suite></robot>")
        data = self.manifest()
        self.assertEqual([(entry["file"], entry["why"][:22]) for entry in data["refused"]],
                         [("build/robot-spec/output.xml", "no suite with a status")])
        self.assertEqual(self.suite(data, "spec")["tests"], 6)

    def test_a_broken_output_older_than_the_gate_is_of_the_earlier_run_and_is_not_refused(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
        stale = self.write("build/robot-legacy/output.xml", "<robot><suite")
        old = dt.datetime.fromisoformat("2026-12-10T16:42:24+01:00").timestamp() - 3600     # an hour before the gate
        os.utime(stale, (old, old))
        data = self.manifest()
        self.assertEqual((data["refused"], [entry["file"] for entry in data["not_of_this_run"]]),
                         ([], ["build/robot-legacy/output.xml"]))
        self.assertIn("an earlier gate left it", data["not_of_this_run"][0]["why"])

    def test_a_record_whose_inside_is_of_no_shape_a_reader_knows_is_named_and_reads_no_further(self):
        self.write("build/gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        self.write("image.json", image("a" * 40, "b" * 40, "c" * 64))
        self.write("board.json", {"began": "2026-12-10T15:18:20Z", "console": "rfc2217://h:1", "image": None, "boots": 1})
        self.write("recorded.log", 'a PASS 4/4 steps 1.0 s\n' + json.dumps(
            {"target": "serial", "suite": "recorded", "stories": {"a": None}, "passed": 0}) + "\n")
        data = self.manifest()
        self.assertEqual([entry["file"] for entry in data["refused"]], ["board.json", "recorded.log"])
        for entry in data["refused"]:
            self.assertIn("no shape this tool knows", entry["why"])
        self.assertEqual([entry["name"] for entry in data["suites"]], ["spec"])
        self.assertEqual(self.suite(data, "spec")["tests"], 6)
        self.assertEqual(data["tree"]["commit"]["value"], "a" * 40)
        self.assertEqual([reading["from"] for reading in data["run"]["began"]["value"]],
                         ["build/gate.log:1", "image.json:built"])

    def test_whether_a_robot_output_is_the_gate_s_is_read_the_same_in_every_zone(self):
        """`date -Is` writes the wall-clock of the gate with its offset, and Robot the wall-clock of
        the suite alone: both are the wall-clock of one machine, in whatever zone the manifest is
        made."""
        steps = [("spec", "6 tests, 6 passed, 0 failed")]
        keep = os.environ.get("TZ")
        try:
            for zone in ("UTC", "America/Los_Angeles", "Asia/Tokyo"):
                with self.subTest(zone=zone):
                    os.environ["TZ"] = zone
                    time.tzset()
                    self.write("build/gate.log", gate_log(steps))
                    self.write("build/robot-spec/output.xml", robot("spec", ["PASS"] * 6))
                    self.write("build/old/robot-spec/output.xml",
                               robot("spec", ["FAIL"], start="2026-12-10T10:00:00.000000"))
                    data = self.manifest()
                    self.assertEqual([(entry["name"], entry["passed"], entry["failed"]) for entry in data["suites"]],
                                     [("spec", 6, 0)])
                    self.assertTrue(any(source.startswith("build/robot-spec/output.xml")
                                        for source in self.suite(data, "spec")["from"]), data["suites"])
                    self.assertEqual([entry["file"] for entry in data["not_of_this_run"]],
                                     ["build/old/robot-spec/output.xml"])
        finally:
            os.environ.pop("TZ", None) if keep is None else os.environ.__setitem__("TZ", keep)
            time.tzset()

    def test_a_journey_on_the_board_names_the_chip_the_spec_the_crypto_and_the_image(self):
        self.write("board/journey.json", journey())
        data = self.manifest()
        board = data["executors"][0]
        self.assertEqual((board["name"], board["chip"], board["board"], board["entropy"], board["wallet"]),
                         ("board", "1E0036000D50315239353020", "STM32F469I-DISCO", "stm32-rng", True))
        self.assertEqual(board["from"], ["board/journey.json:target"])
        self.assertEqual(data["oracle"]["spec_names"], {"value": PIN, "from": ["board/journey.json:identity.spec"]})
        self.assertEqual(data["spec"]["revision"]["from"], ["board/journey.json:identity.spec"])
        self.assertEqual(data["crypto"]["backend"],
                         {"value": "specte-wallet", "from": ["board/journey.json:identity.crypto"]})
        self.assertEqual(data["image"]["sha256"], {"value": SHA, "from": ["board/journey.json:image_expected.sha256"]})
        self.assertEqual(data["image"]["crc32"], {"value": "0xe0b03a60", "from": ["board/journey.json:identity.image.crc32",
                                                                              "board/journey.json:image_expected.crc32"]})
        entry = self.suite(data, "journeys")
        self.assertEqual(counts(entry), {"tests": 2, "passed": 1, "failed": 1, "skipped": 0, "other": 0})
        self.assertEqual((entry["checks"], entry["known_fail"], entry["complete"]), ({"False": 1, "True": 3}, 0, True))
        self.assertEqual(data["run"]["result"], {"value": [{"value": "FAIL", "from": "board/journey.json:ok"}]})
        self.assertIsNone(data["tree"]["commit"]["value"])

    def test_a_journey_on_a_loopback_is_a_loopback(self):
        self.write("journey.json", journey(target="loopback", verdicts=(True,)))
        data = self.manifest()
        self.assertEqual([(e["name"], e["from"]) for e in data["executors"]], [("loopback", ["journey.json:target"])])
        self.assertEqual(data["run"]["result"]["value"], [{"value": "PASS", "from": "journey.json:ok"}])

    def test_a_journey_that_fails_as_known_is_neither_a_pass_nor_a_failure(self):
        data = journey(verdicts=(True, True))
        data["journeys"][1].update(ok=False, known="a defect of the port")
        self.write("journey.json", data)
        entry = self.suite(self.manifest(), "journeys")
        self.assertEqual(counts(entry), {"tests": 2, "passed": 1, "failed": 0, "skipped": 0, "other": 1})
        self.assertEqual(entry["known_fail"], 1)

    def test_the_probes_of_the_journeys_are_journeys(self):
        data = journey(verdicts=(True, True))
        data["probes"] = [{"name": "session", "ok": False, "known": "the defect the port still has", "checks": {"a": False}}]
        self.write("journey.json", data)
        entry = self.suite(self.manifest(), "journeys")
        self.assertEqual(counts(entry), {"tests": 3, "passed": 2, "failed": 0, "skipped": 0, "other": 1})
        self.assertEqual((entry["known_fail"], entry["checks"]), (1, {"False": 1, "True": 4}))

    def test_a_journey_whose_run_stopped_at_an_error_is_not_complete(self):
        data = journey(verdicts=(True,))
        data["error"] = "JourneyError: the console closed"
        self.write("journey.json", data)
        entry = self.suite(self.manifest(), "journeys")
        self.assertEqual((entry["complete"], entry["why"]), (False, "the run stopped at an error: JourneyError: the console closed"))

    def test_a_suite_whole_in_one_file_and_cut_in_another_is_not_whole(self):
        whole, cut = journey(verdicts=(True, True)), journey(verdicts=(True, True))
        cut["error"] = "JourneyError: the console closed"
        for first, second in (("a/journey.json", "b/journey.json"), ("b/journey.json", "a/journey.json")):
            with self.subTest(cut_in=second):
                self.write(first, whole)
                self.write(second, cut)
                entry = self.suite(self.manifest(), "journeys")
                self.assertEqual((entry["tests"], entry["passed"], entry["complete"]), (2, 2, False))
                self.assertIn("the run stopped at an error", entry["why"])

    def test_a_file_that_says_nothing_of_a_fact_is_no_reading_and_no_disagreement(self):
        self.write("board/journey.json", journey(verdicts=(True,)))
        self.write("loop/journey.json", {**journey(target="loopback", verdicts=(True,)), "identity": {"spec": None}})
        self.write("image.json", {**image("a" * 40, "b" * 40, "c" * 64), "cargo": None})
        data = self.manifest()
        self.assertEqual(data["oracle"]["spec_names"], {"value": PIN, "from": ["board/journey.json:identity.spec"]})
        self.assertEqual(data["crypto"]["backend"], {"value": "specte-wallet", "from": ["board/journey.json:identity.crypto"]})
        self.assertIsNone(data["toolchain"]["cargo"]["value"])
        self.assertIn("no file of the run names cargo", data["toolchain"]["cargo"]["why"])

    def test_the_table_of_the_host_counts_the_checks_of_every_request(self):
        requests = [{"name": "fingerprint", "checks": {"the vector": True}},
                    {"name": "sign", "checks": {"a": True, "b": False}},
                    {"name": "coldcard exports", "checks": {}}, {"name": "xpub", "checks": {"x": True}}]
        self.write("table/commands.json", {"began": "2026-12-10T15:27:01Z", "target": "rfc2217://h:1",
                                           "target_kind": "board", "identity": IDENTITY, "image_expected": EXPECTED,
                                           "requests": requests, "ok": False})
        data = self.manifest()
        entry = self.suite(data, "host commands")
        self.assertEqual(counts(entry), {"tests": 4, "passed": 2, "failed": 1, "skipped": 0, "other": 1})
        self.assertEqual((entry["checks"], entry["from"]), ({"False": 1, "True": 3}, ["table/commands.json:requests"]))
        self.assertEqual(data["executors"][0]["chip"], IDENTITY["chip"])
        self.assertEqual(data["run"]["result"]["value"], [{"value": "FAIL", "from": "table/commands.json:ok"}])

    def test_a_check_that_is_not_judged_is_no_pass(self):
        requests = [{"name": "a", "checks": {"x": None}}, {"name": "b", "checks": {"x": 0}}, {"name": "c", "checks": {"x": True}},
                    {"name": "d", "checks": {"x": False}}, {"name": "e", "checks": {"x": True, "y": None}}]
        self.write("commands.json", {"requests": requests, "identity": IDENTITY, "target_kind": "board"})
        entry = self.suite(self.manifest(), "host commands")
        self.assertEqual(counts(entry), {"tests": 5, "passed": 1, "failed": 1, "skipped": 0, "other": 3})
        self.assertNotIn("complete", entry)

    def test_the_worker_that_says_nothing_of_the_board_before_states_no_such_field(self):
        self.write("board.json", {"began": "2026-12-10T15:18:20Z", "console": "rfc2217://h:1", "image": {"crc32": "0x1"}})
        data = self.manifest()
        self.assertEqual(data["executors"], [{"name": "board", "from": ["board.json:console"]}])
        self.assertEqual(data["image"]["sha256"], {"value": None, "why": "no file of the run carries the SHA-256 of the "
                         "image (image.json and the image_expected of a run on a device do; a run of the story suites "
                         "keeps no digest of what the board ran)"})

    def test_the_worker_says_what_the_board_ran_before(self):
        self.write("board.json", {"began": "2026-12-10T15:18:20Z", "console": "rfc2217://h:1", "image": EXPECTED,
                                  "before": {"identity": {"image": {"bytes": 1619596, "crc32": "0xc283e623"}}},
                                  "boots": 2, "journey": {"ok": True}})
        data = self.manifest()
        self.assertEqual([(e["before"], e["boots"], e["from"]) for e in data["executors"]],
                         [({"bytes": 1619596, "crc32": "0xc283e623"}, 2, ["board.json:console"])])
        self.assertEqual(data["image"]["sha256"], {"value": SHA, "from": ["board.json:image.sha256"]})
        self.assertEqual(data["run"]["result"]["value"], [{"value": "PASS", "from": "board.json:journey.ok"}])

    def test_the_worker_does_not_pass_a_board_because_nothing_went_wrong_with_it(self):
        base = {"began": "2026-12-10T15:18:20Z", "console": "rfc2217://h:1", "image": EXPECTED}
        for said, result in (({"journey": {"ok": False}}, [("FAIL", "board.json:journey.ok")]),
                             ({"error": "RuntimeError: no board"}, [("FAIL", "board.json:error")]),
                             ({"journey": {"ok": False}, "error": "JourneyError: x"}, [("FAIL", "board.json:error")]),
                             ({}, None)):
            with self.subTest(said=said):
                self.write("board.json", {**base, **said})
                found = self.manifest()["run"]["result"]["value"]
                self.assertEqual([(r["value"], r["from"]) for r in found] if result else None, result)

    def test_a_suite_on_the_board_counts_the_skipped_stories_as_skipped(self):
        stories = {"crawl.001": {"ok": True, "steps": 9}, "crawl.002": {"ok": "skip", "steps": 9},
                   "crawl.003": {"ok": True, "steps": 8}, "crawl.004": {"ok": "skip", "steps": 6}}
        self.write("recorded/recorded.log", suite_log("serial", "recorded", stories))
        for name in ("crawl.001", "crawl.002", "crawl.003"):
            self.write(f"recorded/traces/{name}.serial.json", "{}")
        self.write("recorded/traces/crawl.001.serial.layout.json", "{}")
        data = self.manifest()
        entry = self.suite(data, "recorded")
        self.assertEqual(counts(entry), {"tests": 4, "passed": 2, "failed": 0, "skipped": 2, "other": 0})
        self.assertEqual(entry["traces"], {"files": 3, "of": 4, "in": "recorded/traces"})
        self.assertEqual(entry["target"], "serial")
        self.assertEqual(data["oracle"]["spec_names"],
                         {"value": PIN, "from": ["recorded/recorded.log:summary.identity.spec"]})
        self.assertEqual(data["executors"], [{"name": "serial", "from": ["recorded/recorded.log:summary.target"],
                                              "board": "STM32F469I-DISCO"}])
        self.assertIsNone(data["crypto"]["backend"]["value"])
        self.assertIsNone(data["run"]["result"]["value"])
        self.assertIsNone(data["image"]["sha256"]["value"])

    def test_a_suite_the_board_refused_to_run_is_no_suite_of_zero_stories_that_passed(self):
        verdict = "the board does not run the image given: nothing ran"
        self.write("recorded.log", suite_log("serial", "recorded", {}, verdict=verdict))
        data = self.manifest()
        entry = self.suite(data, "recorded")
        self.assertEqual((counts(entry), entry["complete"], entry["why"]),
                         ({"tests": 0, "passed": 0, "failed": 0, "skipped": 0, "other": 0}, False, verdict))
        self.assertEqual(data["run"]["result"]["value"], [{"value": verdict, "from": "recorded.log:summary.verdict"}])

    def test_one_suite_on_two_targets_is_two_suites(self):
        stories = {name: {"ok": True, "steps": 4} for name in ("a", "b", "c", "d")}
        self.write("sim/recorded.log", suite_log("legacy_sim", "recorded", stories))
        stories["d"]["ok"] = "skip"
        self.write("board/recorded.log", suite_log("serial", "recorded", stories))
        data = self.manifest()
        self.assertEqual([(entry["name"], entry["target"], entry["passed"], entry["skipped"]) for entry in data["suites"]],
                         [("recorded", "legacy_sim", 4, 0), ("recorded", "serial", 3, 1)])

    def test_the_traces_are_looked_for_beside_the_log_and_under_a_directory_of_its_name(self):
        stories = {name: {"ok": True, "steps": 4} for name in ("a", "b", "c")}
        self.write("recorded.log", suite_log("serial", "recorded", stories))
        self.write("recorded/traces/a.serial.json", "{}")
        self.assertEqual(self.suite(self.manifest(), "recorded")["traces"],
                         {"files": 1, "of": 3, "in": "recorded/traces"})

    def test_the_traces_are_counted_of_the_stories_of_the_run_and_of_no_other(self):
        stories = {name: {"ok": True, "steps": 4} for name in ("a", "b", "c")}
        self.write("recorded.log", suite_log("serial", "recorded", stories))
        for name in ("a", "b", "c", "old", "older"):       # the last two of a run before, under the same --out
            self.write(f"recorded/traces/{name}.serial.json", "{}")
        self.write("recorded/traces/a.serial.layout.json", "{}")
        self.assertEqual(self.suite(self.manifest(), "recorded")["traces"],
                         {"files": 3, "of": 3, "in": "recorded/traces"})

    def test_a_run_whole_and_the_same_run_cut_beside_it_read_as_whole(self):
        stories = {name: {"ok": True, "steps": 4} for name in ("a", "b", "c")}
        self.write("edges/edges.log", suite_log("serial", "edges", stories))
        self.write("edges.log", suite_log("serial", "edges", {"a": stories["a"]}, summary=False))
        entry = self.suite(self.manifest(), "edges")
        self.assertEqual((entry["complete"], "why" in entry), (True, False))

    def test_a_suite_on_the_simulator_names_the_application_the_tree_and_the_binary(self):
        simulator = {"code": "frozen", "application": {"commit": "d" * 40}, "tree": {"head": "d" * 12, "src": "clean"},
                     "binary": {"path": "/legacy/bin/micropython_unix", "bytes": 1, "sha256": BINARY, "built": "x"}}
        self.write("recorded.log", suite_log("legacy_sim", "recorded", {"a": {"ok": True, "steps": 9},
                                                                         "b": {"ok": None, "steps": 4}}, simulator=simulator))
        data = self.manifest()
        self.assertEqual(data["oracle"]["simulator_names"],
                         {"value": "d" * 40, "from": ["recorded.log:summary.simulator.application.commit"]})
        self.assertEqual(data["oracle"]["legacy_tree"], {"value": {"head": "d" * 12, "src": "clean"},
                                                        "from": ["recorded.log:summary.simulator.tree"]})
        self.assertEqual(data["oracle"]["binary"]["value"]["sha256"], BINARY)
        self.assertEqual(data["executors"], [{"name": "legacy_sim", "from": ["recorded.log:summary.target"], "code": "frozen"}])
        self.assertEqual(counts(self.suite(data, "recorded")), {"tests": 2, "passed": 1, "failed": 0, "skipped": 0, "other": 1})
        self.assertIsNone(data["oracle"]["spec_names"]["value"])

    def test_a_log_of_a_console_is_no_suite_and_a_run_that_did_not_end_is_not_complete(self):
        self.write("r/artifacts/board.log", '{"cmd":"!wipe","ok":true}\nspecte-board: booting\n{"cmd":"pin","ok":true}\n')
        self.write("r/edges.log", suite_log("serial", "edges", {f"edge.00{n}": {"ok": True, "steps": 4} for n in (1, 2, 3)},
                                             summary=False))
        data = self.manifest()
        self.assertEqual([entry["name"] for entry in data["suites"]], ["edges"])
        self.assertEqual((self.suite(data, "edges")["complete"], self.suite(data, "edges")["tests"]), (False, 3))

    def test_files_that_disagree_give_no_value_and_files_that_agree_are_named_together(self):
        self.write("image.json", image("a" * 40, "b" * 40, "c" * 64))
        self.write("a/journey.json", journey(verdicts=(True,)))
        self.write("b/journey.json", journey(verdicts=(True,)))
        self.write("c/journey.json", {**journey(verdicts=(True,)), "identity": {**IDENTITY, "spec": "e" * 40}})
        data = self.manifest()
        self.assertEqual(data["image"]["sha256"]["value"], SHA)
        self.assertEqual(sorted(data["image"]["sha256"]["from"]),
                         ["a/journey.json:image_expected.sha256", "b/journey.json:image_expected.sha256",
                          "c/journey.json:image_expected.sha256", "image.json:image.sha256"])
        self.assertEqual(data["executors"][0]["chip"], IDENTITY["chip"])
        fact = data["oracle"]["spec_names"]
        self.assertIsNone(fact["value"])
        self.assertEqual(fact["why"], "the files disagree")
        self.assertEqual(sorted((reading["value"][:1], reading["from"]) for reading in fact["readings"]),
                         [("8", "a/journey.json:identity.spec"), ("8", "b/journey.json:identity.spec"),
                          ("e", "c/journey.json:identity.spec")])
        self.assertEqual(sorted(r["value"] for r in data["run"]["result"]["value"]), ["PASS", "PASS", "PASS"])

    def test_the_manifest_says_in_which_checkout_it_was_made_and_fills_nothing_from_it(self):
        self.write("gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        self.assertIsNone(self.manifest()["made_in"]["value"])
        self.assertIn("no git checkout", self.manifest()["made_in"]["why"])
        tree = self.home / "tree"
        checkout(tree, "lock")
        self.dir = tree / "build"
        self.write("gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        data = self.manifest()
        self.assertEqual(data["made_in"]["value"], {"commit": git(tree, "rev-parse", "HEAD"),
                                                    "tree": git(tree, "rev-parse", "HEAD^{tree}"), "dirty": ["?? build/"]})
        self.assertIsNone(data["tree"]["commit"]["value"])

    # a run that left nothing

    def test_a_run_that_left_nothing_is_refused_and_nothing_is_recorded(self):
        self.write("notes.txt", "the gate passed, trust me\n")
        err = self.refused("--out", str(self.home / "m.json"), "--record", str(self.home / "l.jsonl"))
        self.assertIn(str(self.dir), err)
        self.assertIn("no file of a run here", err)
        self.assertFalse((self.home / "m.json").exists())
        self.assertFalse((self.home / "l.jsonl").exists())

    # a count where skipped tests would be read as passed

    def test_a_skipped_test_is_counted_as_skipped_never_as_passed(self):
        self.write("robot-spec/output.xml", robot("spec", ["PASS", "SKIP", "FAIL", "SKIP", "PASS", "PASS"]))
        self.write("gate.log", gate_log([("spec", "6 tests, 3 passed, 2 skipped, 1 failed")]))
        entry = self.suite(self.manifest(), "spec")
        self.assertEqual(counts(entry), {"tests": 6, "passed": 3, "failed": 1, "skipped": 2, "other": 0})
        self.assertEqual(entry["statuses"], {"FAIL": 1, "PASS": 3, "SKIP": 2})

    def test_a_test_that_did_not_run_is_neither_passed_nor_failed(self):
        self.write("robot-spec/output.xml", robot("spec", ["PASS", "NOT RUN", "NOT RUN"]))
        entry = self.suite(self.manifest(), "spec")
        self.assertEqual(counts(entry), {"tests": 3, "passed": 1, "failed": 0, "skipped": 0, "other": 2})

    def test_a_summary_that_counts_a_skipped_story_as_passed_gives_no_counts(self):
        stories = {"a": {"ok": True, "steps": 2}, "b": {"ok": "skip", "steps": 3}, "c": {"ok": True, "steps": 2}}
        self.write("recorded.log", suite_log("serial", "recorded", stories,
                                             said={"passed": 3, "failed": 0, "skipped": 0, "not_judged": 0}))
        entry = self.suite(self.manifest(), "recorded")
        self.assertEqual(counts(entry), {key: None for key in COUNTS})
        self.assertEqual(entry["why"], "the readings disagree")
        self.assertEqual([(reading["passed"], reading["skipped"]) for reading in entry["readings"]], [(2, 1), (3, 0), (2, 1)])

    def test_a_log_that_hides_a_skipped_story_gives_no_counts(self):
        stories = {"a": {"ok": True, "steps": 2}, "b": {"ok": "skip", "steps": 3}}
        text = suite_log("serial", "recorded", stories).replace("b         SKIP", "b         PASS")
        self.write("recorded.log", text)
        entry = self.suite(self.manifest(), "recorded")
        self.assertEqual(entry["why"], "the readings disagree")
        self.assertEqual([(reading["passed"], reading["skipped"]) for reading in entry["readings"]], [(1, 1), (1, 1), (2, 0)])

    # --record

    def test_a_record_is_one_line_appended_and_never_rewritten(self):
        self.write("image.json", image("a" * 40, "b" * 40, "c" * 64))
        ledger = self.home / "runs.jsonl"
        code, _, err = self.main("--record", str(ledger))
        self.assertEqual((code, ledger.read_text().count("\n")), (0, 1))
        self.assertIn("appended", err)
        first = ledger.read_text()
        self.assertEqual(json.loads(first)["tree"]["commit"]["value"], "a" * 40)
        self.write("board/journey.json", journey(verdicts=(True,)))
        self.main("--record", str(ledger))
        lines = ledger.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0] + "\n", first)
        self.assertEqual(json.loads(lines[1])["executors"][0]["chip"], IDENTITY["chip"])

    def test_a_ledger_whose_last_line_was_not_ended_is_refused_and_left_as_it_is(self):
        self.write("image.json", image("a" * 40, "b" * 40, "c" * 64))
        ledger = self.home / "runs.jsonl"
        ledger.write_text('{"manifest": 1, "tree": {"commit')
        self.assertIn("no end of line", self.refused("--record", str(ledger)))
        self.assertEqual(ledger.read_text(), '{"manifest": 1, "tree": {"commit')
        self.assertIn("same file", self.refused("--out", str(ledger), "--record", str(ledger)))
        self.assertEqual(ledger.read_text(), '{"manifest": 1, "tree": {"commit')

    # --check against a tree

    def tree(self, lock="lock one", pin=PIN) -> Path:
        where = self.home / f"tree-{len(list(self.home.iterdir()))}"
        checkout(where, lock, pin)
        return where

    def check(self, *args: str) -> tuple[int, str]:
        """The exit code of `--check`, and what it printed."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = manifest.main(["--check", *args])
        return code, out.getvalue() + err.getvalue()

    def manifest_of_image_in(self, where: Path, channel="1.100.1") -> Path:
        """The manifest of an image built in `where`: its record under build/, as --out writes it."""
        self.dir = where / "build"
        self.dir.mkdir()
        self.write("image.json", image(git(where, "rev-parse", "HEAD"), git(where, "rev-parse", "HEAD^{tree}"),
                                     sha256(where / "rust" / "board" / "Cargo.lock"), channel))
        path = self.home / "m.json"
        code, _, err = self.main("--out", str(path))
        self.assertEqual(code, 0, err)
        return path

    def labels(self, out: str, word: str) -> list[str]:
        return [line[len(word):].strip().split(":")[0].split(" [")[0]
                for line in out.splitlines() if line.startswith(word + " ")]

    def test_a_manifest_that_agrees_with_its_tree_agrees_on_every_field(self):
        tree = self.tree()
        code, out = self.check(str(self.manifest_of_image_in(tree)), "--tree", str(tree))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.labels(out, "agree"), ["tree.commit", "tree.tree", "lock", "toolchain.pin"])
        self.assertEqual(self.labels(out, "DIFFERS"), [])
        self.assertEqual(self.labels(out, "note"), ["made_in.commit", "made_in.tree"])
        self.assertEqual(out.count("not said"), 5, out)
        self.assertIn("not said  oracle.spec_names: no file of the run says which legacy commit", out)

    def test_a_manifest_that_disagrees_with_a_tree_names_each_field(self):
        tree = self.tree()
        path = self.manifest_of_image_in(tree)
        code, out = self.check(str(path), "--tree", str(self.tree(lock="lock two")))
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["tree.commit", "tree.tree", "lock"]))
        self.assertIn(f"DIFFERS   tree.commit: the manifest says {git(tree, 'rev-parse', 'HEAD')};", out)
        (tree / "rust" / "board" / "Cargo.lock").write_text("moved")
        code, out = self.check(str(path), "--tree", str(tree))
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["lock"]))
        self.assertIn("the sha256 of", out)
        git(tree, "commit", "-q", "--allow-empty", "-m", "the tree moved on")
        (tree / "rust" / "board" / "Cargo.lock").write_text("lock one")
        code, out = self.check(str(path), "--tree", str(tree))     # where the manifest was made fills nothing: HEAD moved on
        self.assertEqual((code, self.labels(out, "DIFFERS"), self.labels(out, "agree")),
                         (1, ["tree.commit"], ["tree.tree", "lock", "toolchain.pin"]))
        self.assertEqual(self.labels(out, "note"), ["made_in.commit", "made_in.tree"])
        self.assertIn("note      made_in.commit: the manifest was made in", out)

    def test_a_manifest_that_names_another_toolchain_than_the_tree_pins_is_named(self):
        tree = self.tree()
        code, out = self.check(str(self.manifest_of_image_in(tree, channel="1.90.0")), "--tree", str(tree))
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["toolchain.pin"]))
        self.assertIn("the manifest says 1.90.0;", out)

    def test_a_tree_that_pins_no_toolchain_is_not_compared_on_it(self):
        tree = self.tree()
        path = self.manifest_of_image_in(tree)
        (tree / "rust" / "board" / "rust-toolchain.toml").unlink()
        code, out = self.check(str(path), "--tree", str(tree))
        self.assertEqual((code, self.labels(out, "not compared"), self.labels(out, "DIFFERS")),
                         (0, ["toolchain.pin"], []))
        self.assertIn("not compared  toolchain.pin:", out)

    def test_a_device_that_names_another_legacy_commit_than_the_tree_is_named(self):
        self.write("journey.json", journey(verdicts=(True,)))
        path = self.home / "m.json"
        self.main("--out", str(path))
        code, out = self.check(str(path), "--tree", str(self.tree(pin="1" * 40)))
        self.assertEqual((code, self.labels(out, "DIFFERS")),
                         (1, ["oracle.spec_names", "oracle.spec_names", "spec.revision", "spec.revision"]))
        self.assertIn(f"names {'1' * 40}", out)
        code, out = self.check(str(path), "--tree", str(self.tree()))
        self.assertEqual((code, self.labels(out, "agree")), (0, ["oracle.spec_names", "oracle.spec_names", "spec.revision",
                                                                 "spec.revision"]))

    def test_a_fact_the_manifest_does_not_state_is_named_and_never_filled(self):
        self.write("gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")], shape=(4, 3, 2)))
        path = self.home / "m.json"
        self.main("--out", str(path))
        code, out = self.check(str(path), "--tree", str(self.tree()))
        self.assertEqual(code, 0, out)
        self.assertIn("not said  tree.commit: no file of the run names the commit of the checkout it ran in", out)
        self.assertIn("not said  lock: no file of the run carries the digest of a lock file", out)
        self.assertIn("agree     spec.shape: {'stories': 4, 'transitions': 3, 'states': 2}", out)

    def test_a_spec_of_another_shape_is_named(self):
        self.write("gate.log", gate_log([("spec", "6 tests, 6 passed, 0 failed")]))
        path = self.home / "m.json"
        self.main("--out", str(path))
        code, out = self.check(str(path), "--tree", str(self.tree()))
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["spec.shape"]))
        self.assertIn("{'stories': 132, 'transitions': 274, 'states': 108}", out)
        self.assertIn("{'stories': 4, 'transitions': 3, 'states': 2}", out)

    def test_the_simulator_is_held_against_the_legacy_root_and_the_binary(self):
        legacy = self.home / "legacy"
        (legacy / "bin").mkdir(parents=True)
        binary = legacy / "bin" / "micropython_unix"
        binary.write_bytes(b"the simulator")
        (legacy / "app.py").write_text("print(1)\n")
        git(legacy, "init", "-q")
        git(legacy, "add", "-A")
        git(legacy, "commit", "-q", "-m", "legacy")
        head = git(legacy, "rev-parse", "HEAD")
        simulator = {"code": "frozen", "application": {"commit": head}, "tree": {"head": head[:12]},
                     "binary": {"sha256": sha256(binary)}}
        self.write("recorded.log", suite_log("legacy_sim", "recorded", {"a": {"ok": True, "steps": 2}}, simulator=simulator))
        path = self.home / "m.json"
        self.main("--out", str(path))
        roots = ("--legacy-root", str(legacy))
        code, out = self.check(str(path), "--tree", str(self.tree(pin=head)), *roots)
        self.assertEqual((code, self.labels(out, "DIFFERS")), (0, []), out)
        agree = [line for line in out.splitlines() if line.startswith("agree")]
        self.assertEqual(len(agree), 7, out)       # three against the legacy root, four against the spec
        self.assertEqual(agree[:3], [f"agree     oracle.legacy_tree.head: {head[:12]}",
                                     f"agree     oracle.simulator_names: {head}",
                                     f"agree     oracle.binary.sha256: {sha256(binary)}"])
        self.assertEqual(self.labels("\n".join(agree[3:]), "agree"),
                         ["oracle.legacy_tree", "oracle.legacy_tree", "oracle.simulator_names", "oracle.simulator_names"])
        code, out = self.check(str(path), "--tree", str(self.tree()), *roots)
        self.assertEqual(code, 1, out)        # the simulator names another commit than the spec
        differs = [line for line in out.splitlines() if line.startswith("DIFFERS")]
        self.assertEqual(len(differs), 4, out)
        self.assertTrue(all("names " in line for line in differs), out)
        binary.write_bytes(b"another simulator")
        code, out = self.check(str(path), "--tree", str(self.tree(pin=head)), *roots)
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["oracle.binary.sha256"]))
        git(legacy, "commit", "-q", "--allow-empty", "-m", "the legacy tree moved on")
        code, out = self.check(str(path), "--tree", str(self.tree(pin=head)), *roots)
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["oracle.legacy_tree.head", "oracle.simulator_names",
                                                                   "oracle.binary.sha256"]))   # the binary is still the other one

    def test_check_holds_the_digest_of_the_image_against_the_image_file(self):
        tree = self.tree()
        path = self.manifest_of_image_in(tree)
        binary = self.home / "specte-board.bin"
        binary.write_bytes(b"the image")
        data = json.loads(Path(path).read_text())
        data["image"]["sha256"] = {"value": sha256(binary), "from": ["image.json:image.sha256"]}
        Path(path).write_text(json.dumps(data))
        code, out = self.check(str(path), "--tree", str(tree), "--image", str(binary))
        self.assertEqual((code, [line for line in out.splitlines() if line.startswith("agree     image.sha256")]),
                         (0, [f"agree     image.sha256: {sha256(binary)}"]))
        binary.write_bytes(b"another image")
        code, out = self.check(str(path), "--tree", str(tree), "--image", str(binary))
        self.assertEqual((code, self.labels(out, "DIFFERS")), (1, ["image.sha256"]))
        self.assertIn(f"the sha256 of {binary} is {sha256(binary)}", out)
        code, out = self.check(str(path), "--tree", str(tree), "--image", str(self.home / "elsewhere.bin"))
        self.assertEqual((code, self.labels(out, "DIFFERS"), self.labels(out, "not compared")), (0, [], ["image.sha256"]))
        self.assertIn(f"not compared  image.sha256: there is no {self.home / 'elsewhere.bin'}:", out)
        binary.write_bytes(b"the image")
        (tree / "rust" / "board" / "Cargo.lock").unlink()
        code, out = self.check(str(path), "--tree", str(tree), "--image", str(binary))
        self.assertEqual((code, self.labels(out, "not compared"), self.labels(out, "agree")),
                         (0, ["lock"], ["tree.commit", "tree.tree", "toolchain.pin", "image.sha256"]))

    def test_nothing_to_compare_is_refused(self):
        self.write("robot-spec/output.xml", robot("spec", ["PASS"]))
        path = self.home / "m.json"
        self.main("--out", str(path))
        tree = self.tree()
        code, out = self.check(str(path), "--tree", str(tree))
        self.assertEqual(code, 2, out)
        self.assertIn("nothing to compare", out)

    # one wrong input for each check, refused

    def test_a_file_with_the_name_of_a_record_and_not_its_shape_is_refused(self):
        wrong = [
            ("build/gate.log", "compiled spec is up to date\n== gate result: PASS\n"),
            ("build/robot-spec/output.xml", "<robot><suite name='Generated'></suite></robot>"),
            ("build/robot-spec/output.xml", "not xml at all"),
            ("build/robot-spec/output.xml", robot("spec", ["PASS", "PASS"]).replace("target=spec", "target=other", 1)),
            ("image.json", {"commit": "not a hash", "tree": "b" * 40, "toolchain": "rustc", "lock": "c" * 64,
                            "image": {}, "built": "x"}),
            ("image.json", {"toolchain": "rustc"}),
            ("board/journey.json", {"journeys": {}, "target": "loopback"}),
            ("table/commands.json", {"requests": {}, "identity": IDENTITY, "target_kind": "board"}),
            ("board.json", {"began": "x"}),
            ("recorded.log", 'crawl.001  PASS 2/2 steps    4.8 s\n{"target": "serial", "suite": "recorded", '
                             '"stories": [], "passed": 1, "failed": 0}\n'),
        ]
        for name, text in wrong:
            with self.subTest(name=name, text=str(text)[:40]):
                path = self.write(name, text)
                err = self.refused()
                self.assertIn(path.name, err)
                path.unlink()
        self.assertFalse((self.home / "m.json").exists())

    def test_a_fault_of_the_tool_is_said_as_such_and_no_manifest_is_written(self):
        self.write("image.json", image("a" * 40, "b" * 40, "c" * 64))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(manifest, "made_in", side_effect=TypeError("'NoneType' object is not iterable")):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = manifest.main([str(self.dir), "--out", str(self.home / "m.json")])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("a fault of tools/manifest.py", err.getvalue())
        self.assertIn("NoneType", err.getvalue())
        self.assertFalse((self.home / "m.json").exists())

    def test_check_refuses_what_is_no_manifest_and_what_is_no_tree(self):
        path = self.home / "m.json"
        path.write_text("{not json")
        self.assertIn("not JSON", self.refused("--check", str(path), "--tree", str(self.tree())))
        path.write_text(json.dumps({"tree": {"commit": {"value": "a" * 40}}}))
        self.assertIn("not a manifest of this tool", self.refused("--check", str(path), "--tree", str(self.tree())))
        tree = self.tree()
        path = self.manifest_of_image_in(tree)
        empty = self.home / "no-tree"
        empty.mkdir()
        self.assertIn("not a git repository", self.refused("--check", str(path), "--tree", str(empty)))
        self.assertIn("not a git repository", self.refused("--check", str(path), "--tree", str(tree),
                                                            "--legacy-root", str(empty)))


if __name__ == "__main__":
    unittest.main()
