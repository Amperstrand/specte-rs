#!/usr/bin/env python3
"""The obligations ledger (generated status, never a hand-written status).

  .venv/bin/python tools/obligations.py                 # what is owed, and the work units the ledger gives
  .venv/bin/python tools/obligations.py --write         # write port/obligations.json and docs/coordination/OBLIGATIONS.md
  .venv/bin/python tools/obligations.py --check         # exit 1 when the committed ledger is not what the tree gives
  .venv/bin/python tools/obligations.py --list [CATEGORY ...]   # what is owed, one line each
  .venv/bin/python tools/obligations.py --journal       # record the journal of the stand-ins again, by the crate's replay
  .venv/bin/python tools/obligations.py --locations     # write build/navigation.json: where every citation is today

An obligation is one thing the port owes: work that needs doing, a gap in the verification, or
a decision to take. Each is taken from what the tree says, never from what a note remembers:

  invariant       port/ledger.json: a security invariant whose proof is `none`
  capability      a capability of the legacy device that `!status` and `!identity` of the firmware
                  do not report (parsed from rust/board/firmware/src/main.rs)
  stand-in        the journal of the stand-ins (IMP-002): a story passes in the gate through an
                  answer nothing computed, beyond the key fixture
  host-command    a command of the spec that no story sends
  renderer        spec/screens.json: a label row the view model never draws, an input a template
                  declares and no transition of its states performs
  transition      a transition of the spec that no story fires, and whether it needs a peripheral
  state           a state of the spec that no story reaches, and whether it needs a peripheral
  port-map-row    port/map.json: a row that no story proves on the three executors of the gate
  legacy-item     spec/legacy-map.json: an item stubbed, specified or missing
  divergence      port/ledger.json: an open finding or decision of docs/research/registry.json

How the ledger cites the tree (docs/source-refs.md): a citation names a thing by what it is -
a symbol (`rust#specte-model::widgets_of`), a spec entity (`spec#command.showaddr`), an anchor
(`rust/crypto/README.md#find=...`) or a file - and never by the line it happens to stand at
today. Moving a function or reordering a data file leaves the generated ledger what it was;
where each citation is today is said by `--locations` (build/navigation.json, not committed)
and `tools/port.py nav`. Two kinds keep a line number, on purpose: a record of the past (a
run record, a hand-run table under docs/research/experiments/) is cited at the line of the
frozen record it is, and the legacy's own sources at the line the legacy tree pinned them.

What a pass proves is read through four tiers (A: the characterization gate: the spec model,
the loopback and the legacy simulator; B: the simulator with the real wallet; C: the firmware
compiled and the device crate on the host; D: the board), for every story and every port-map
row, from the runs the tree has a record of.

A stand-in an answer went through is judged where the story expected something of it, at the
step the journal names: by value (a `response` expectation), by its signatures
(`response_psbt_sigs_like`), by a shape (`response_regex`), or not at all; what the story does
not compare is judged elsewhere when a test of the tree or a check of a journey of the board
judges an example of the kind, and nowhere otherwise. What went to the card (`storage`,
`storage.write`, `saved`: the card of the tests says what it is and takes the write; the
content of a file is the wallet's answer) is compared by no story, and is judged by what reads
the card (#196).

The count only goes down. `--write` refuses a ledger that owes more than the committed one
unless `--accept-additions` is given, and says what was added and what was closed; `--check`
exits 1 when the committed ledger is not what the tree gives.

What no generator can know is hand-written in port/ledger.json: the invariants and their
proofs, the divergences, the runs, the journeys, and a note per obligation (a claim in course,
a waiver). The tree is asked before a note is believed: a proof is a test function the file
has, a divergence is an entry the registry still carries, and the outcome of a run is read
from its record in the tree (`results.json` of a Robot run; the summary line of a log of
tools/run_stories.py). A run whose record is prose is read from the note, says so, and cites
its line. A waiver without a reason and who gave it is refused; so is a note on an obligation
the tree no longer gives (it is stale), and a note that says `done` of an obligation the tree
still gives.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from coverage import HW, hardware_transition, key  # noqa: E402
from legacy_map import replay_stories  # noqa: E402
from port_map import row_status  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402
from symbol_refs import cite_of as sr_cite_of  # noqa: E402
from symbol_refs import find_line as _find_line, is_citation, load as symbols_of  # noqa: E402
from symbol_refs import REF_KINDS, resolve, resolve_citation  # noqa: E402
from symbol_refs import test_line as _test_line  # noqa: E402

NOTES = "port/ledger.json"
LEDGER = "port/obligations.json"
DOC = "docs/coordination/OBLIGATIONS.md"
REGISTRY = "docs/research/registry.json"
PORT_MAP = "port/map.json"
LEGACY_MAP = "spec/legacy-map.json"
FALLBACKS = "rust/model/tests/fallbacks.json"
FIRMWARE = "rust/board/firmware/src/main.rs"
VIEW_MODEL = "rust/model/src/lib.rs"
WALLET = "rust/crypto/src/lib.rs"
MODEL_CRYPTO = "rust/model/src/crypto.rs"
MODEL_LABELS = "rust/model/src/menus.rs"

# How a story or a row gets its answers, in the words of the owner. The last is not a kind of
# answer: it says that no run says anything.
KINDS = OrderedDict([
    ("synthetic", "a predictable synthetic test input (the test mnemonic, the PIN 1234, regtest): not a problem in itself"),
    ("recorded", "a recorded fixture: the legacy's own answer, copied, where a computation would be"),
    ("placeholder", "a placeholder: nothing computed (a made-up shape where the legacy showed a value, a signed PSBT or a "
                    "signature; the text of a name or of a path where `wallet_address` and `show_message` would be computed; "
                    "or a rule of the tables in place of the request)"),
    ("genuine", "a genuine computation of the real wallet (rust/crypto), in a run of tier B, C or D"),
    ("navigation", "nothing of the wallet is asked: screens and navigation only"),
    ("unsupported", "functionality the port does not have"),
    ("no evidence", "no run on main says anything about it"),
])
JOURNAL_KINDS = {"recorded": "recorded", "placeholder": "placeholder", "shaped": "placeholder", "rule": "placeholder"}
KEY_FIXTURE = "generate"  # the words of the new-mnemonic screen are the test vector's: a test input
KEYWORDS = "python/specter_harness/keywords.py"  # where a `response_psbt_sigs_like` expectation is compared, or skipped
OUTCOME = {"PASS": "pass", "FAIL": "failed", "SKIP": "skipped"}  # the verdicts of a Robot run

CATEGORIES = OrderedDict([
    ("invariant", dict(
        label="a security invariant without a test",
        executors=["loopback", "board"],
        acceptance="the test that would prove the invariant is in the tree, passes, and fails when the property is broken",
        verification="the tier the invariant names")),
    ("capability", dict(
        label="a capability the board does not report having",
        executors=["board"],
        acceptance="`!status` or `!identity` of the firmware reports it present, and a story or a journey that needs it passes on the board",
        verification="D (C for the first half: the loopback says it is there and a story passes)")),
    ("stand-in", dict(
        label="a story whose pass rests on a stand-in",
        executors=["loopback", "board"],
        acceptance="the story passes with the real wallet at tier B, C and D, and what it cannot see today is judged where it can be seen (the story compares it, or a journey or a table of the board tools does)",
        verification="B, then C, then D")),
    ("host-command", dict(
        label="a host command no story sends",
        executors=["spec", "loopback", "legacy_sim"],
        acceptance="a story sends the command and judges its answer and its panel",
        verification="A for the shape of the answer and the panel, B for the value")),
    ("renderer", dict(
        label="an interaction or a row the view model does not have",
        executors=["loopback", "board"],
        acceptance="the row is in the view model and a pixel or story assertion sees it, or the input is driven by a transition a story fires",
        verification="A for the view model and the pixels of the panel's renderer (specte-render, which the loopback draws through), D for the panel")),
    ("transition", dict(
        label="a transition of the spec no story fires",
        executors=["spec", "loopback", "legacy_sim", "board"],
        acceptance="a story fires the transition and judges the screen it leads to",
        verification="A; D too when the transition needs a peripheral")),
    ("state", dict(
        label="a state of the spec no story reaches",
        executors=["spec", "loopback", "legacy_sim", "board"],
        acceptance="a story reaches the state and judges what it shows",
        verification="A; D too when the state needs a peripheral")),
    ("port-map-row", dict(
        label="a row of the port map no story proves",
        executors=["spec", "loopback", "legacy_sim"],
        acceptance="port/map.json names a story in the row's `tests`: one that passed on the three executors of the gate",
        verification="A")),
    ("legacy-item", dict(
        label="an item of the legacy map stubbed, specified or missing",
        executors=["spec", "loopback", "legacy_sim"],
        acceptance="every template it uses is drawn whole, and each of its spec rows is done in port/map.json: the item is `ported`",
        verification="A")),
    ("divergence", dict(
        label="an open finding or decision of the research registry",
        executors=[],
        acceptance="what the entry says closes it",
        verification="what the entry says")),
])
CATEGORY_TIER = {"invariant": "", "capability": "D", "stand-in": "B, C, D", "host-command": "A, B", "renderer": "A, D",
                 "transition": "A", "state": "A", "port-map-row": "A", "legacy-item": "A", "divergence": ""}

TIERS = OrderedDict([
    ("A", dict(name="the characterization gate",
               executors="the spec model, the loopback (the device application on the host, the real wallet), legacy_sim",
               command="tools/gate.sh",
               rests_on="recorded expectations and recorded answers on the spec model and on the legacy simulator; on the "
                        "loopback the real wallet computes: a pass says the port behaves as the legacy did")),
    ("B", dict(name="the simulator with the real wallet",
               executors="the loopback with the real wallet, the device application on a host (rust/board/tools/loopback_shadow.py: "
                         "the real wallet is its default). The runs recorded at this tier are of the Slint simulator `rust/sim`, "
                         "built with the feature `wallet`, SPECTER_WALLET=real, before the crate was deleted (D16)",
               command="rust/board/tools/loopback_shadow.py --loopback <built loopback binary> --sd <raw FAT card image> "
                       "--gate-dir build --out build/loopback-shadow",
               rests_on="the recorded expectations of the stories; the answers are computed")),
    ("C", dict(name="the firmware compiled, and the device crate on the host",
               executors="the image of the board; the loopback example of specte-device with --wallet=real",
               command="cargo build --release -p specte-board --features wallet; cargo host-test; rust/board/tools/loopback_console.py --real, then tools/run_stories.py --target serial --console socket://...",
               rests_on="the recorded expectations; the answers are computed; the session and the renderer of the board are in the way")),
    ("D", dict(name="the board",
               executors="the image of main on the STM32F469I-DISCO",
               command="rust/board/tools/journey.py --image ... --real; rust/board/tools/commands.py --image ... --real; tools/run_stories.py --target serial --console socket://... --wipe",
               rests_on="the panel, the touch, the chip and its entropy: nothing stands in for them")),
])
SLINT_SIMULATOR_COMMAND = ("cargo build -p specte-sim --features wallet; SPECTER_RUST_SIM=<binary> SPECTER_WALLET=real "
                           "tools/netns-exec .venv/bin/robot --pythonpath python --variable SPECTER_TARGET:rust_sim "
                           "tests/robot/generated, and the same for tests/robot/nightly")

# What the legacy device has, and the fields a board would report it by in `!status` or
# `!identity`: `true` says present, `false` says absent, and a field neither names says nothing.
CAPABILITIES = [
    ("sd", "an SD card", ["sd"], "storage on a card, files read and written, the QR of a file"),
    ("qr-scanner", "a QR scanner", ["qr", "scanner", "qrcode"], "a phrase, a wallet or a PSBT read from a QR code"),
    ("smartcard", "a smart card", ["card", "smartcard", "javacard"], "a key saved to a card and loaded from it"),
    ("storage", "storage that keeps the key, the wallets, the labels and the settings over a power cycle", ["storage", "flash"],
     "a device that is the same after a power cycle"),
    ("touch", "a touch on the panel by a hand", ["touch"], "a user, and not a console line, confirming on the panel"),
]
PERIPHERAL = {"sd": "an SD card", "qr-scanner": "a QR scanner", "smartcard": "a smart card", "printer": "a printer"}
HW_WORDS = {"sd": "sd", "qrcode": "qr-scanner", "qr": "qr-scanner", "scan": "qr-scanner", "camera": "qr-scanner",
            "smartcard": "smartcard", "javacard": "smartcard", "card": "smartcard", "memorycard": "smartcard", "printer": "printer"}

# The port-map row whose own answer a stand-in of the journal is.
OWN_ANSWER = {"answer": "commands.{what}", "sign": "commands.sign", "review": "commands.sign",
              "sign_message": "commands.signmessage", "show_message": "commands.signmessage",
              "wallet_address": "states.wallet_address", "check_wallet": "commands.addwallet",
              "mnemonic_is_valid": "commands.backup", "phrase": "states.mnemonic_export",
              "seed_qr": "states.qr.mnemonic", "bip85": "states.bip85.{what}", "wallet_export": "states.wallet.export.qr",
              "xpub_export": "states.xpub.show"}
DRAWN_ROLES = {"title", "note", "message", "progress"}  # rust/model/src/lib.rs, the `("label", role)` arm


class Refused(Exception):
    """What the hand-written half says and the tree contradicts, or what is not allowed."""


# --------------------------------------------------------------------------- the tree

def load(path: Path):
    if not path.is_file():
        raise Refused(f"{path} is not in the tree")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Refused(f"{path} is not JSON: {e}") from None


def quoted(text) -> str:
    return json.dumps(text, ensure_ascii=False)


def find_line(path: Path, needle: str, start: int = 1) -> int:
    """The first line of a text file, from `start` on, that holds `needle` (1-based); the
    search itself lives in tools/symbol_refs.py, one rule for every consumer."""
    line = _find_line(path, needle, start)
    if not line:
        raise Refused(f"{path}: no line holds {needle!r}")
    return line


def line_from(path: Path, needle: str, start: int, end: int) -> int:
    """The first line from `start` up to `end` (1-based) that holds `needle`: inside the block of a template."""
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if start <= i < end and needle in line:
            return i
    raise Refused(f"{path}: no line from {start} up to {end} holds {needle!r}")


def test_line(path: Path, test: str) -> int:
    """The line of `fn <test>` in a Rust file, where a `#[test]` stands above it; of the method `<test>` of a
    class of a file of Python's unittest (`def <test>(self`, #196: the tests that read a card with
    the DOS tools are of that kind). The search itself lives in tools/symbol_refs.py, which says
    `0` for not there and `-<line>` for a function there with no `#[test]` above it."""
    line = _test_line(path, test)
    if line == 0:
        what = "test method" if path.suffix == ".py" else "test function"
        raise Refused(f"{path}: no {what} `{test}`")
    if line < 0:
        raise Refused(f"{path}:{-line}: `{test}` is there, but no #[test] stands above it")
    return line


# What a citation of the tree names a thing by: identity, never where it stands today. A
# record of the past is the exception - it is cited at the line of the frozen record it is.
RECORDS = "docs/research/experiments/"


def frozen(ref: str) -> bool:
    """A reference into a record of the past: a file under docs/research/experiments/ is
    never rewritten, so its lines are as good a citation as its anchors."""
    return ref.startswith(RECORDS)


def cite_anchor(root: Path, rel: str, line: int, needle: str, symbols=None) -> str:
    """A line a text anchor found, cited without the line: the symbol the anchor falls
    inside when the index holds one, else the anchor itself (the file, the text)."""
    inside = (symbols or symbols_of(root)).around(rel, line)
    if inside:
        return sr_cite_of(inside[0], symbols)
    return f"{rel}#find={needle}"


def cite_test(root: Path, rel: str, line: int, test: str, symbols=None) -> str:
    """A test the tree has, cited without the line: the test's own symbol when the index
    holds it, else the file and the name."""
    inside = [s for s in (symbols or symbols_of(root)).around(rel, line) if s["name"] == test]
    if inside:
        return sr_cite_of(inside[0], symbols)
    return f"{rel}#test:{test}"


def cite(root: Path, ref, symbols=None) -> str:
    """A reference of port/ledger.json as the ledger cites it: a stable citation of a
    thing of the tree (identity, not location - docs/source-refs.md), or a file and a line
    for a record of the past. Checked: the file is in the tree, the test is there, the
    anchor is found."""
    if isinstance(ref, dict) and ref.get("kind") in REF_KINDS:   # the structured forms
        said = resolve(ref, root, symbols)
        if said["status"] in ("missing", "ambiguous"):
            detail = f": {said['detail']}" if said["detail"] else ""
            raise Refused(f"{NOTES} cites {quoted(ref['kind'])} {quoted(str(ref.get('symbol') or ref.get('id') or ref.get('path')))}"
                          f" and the tree does not give it: {said['status']}{detail}")
        return said["citation"]   # the tree is asked first: it resolves, or the build is refused
    if isinstance(ref, str):   # a file of the tree, as the tree names it
        if not (root / ref).is_file():
            raise Refused(f"{NOTES} cites {ref!r}: a reference is a file of the tree, or says `file` with `test` or `find`")
        return ref
    path = root / ref["file"]
    if not path.is_file():
        raise Refused(f"{NOTES} cites {ref['file']}, which is not in the tree")
    if "test" in ref:
        line = test_line(path, ref["test"])   # refuses: not there, or no #[test] above it
        if frozen(ref["file"]):
            return f"{ref['file']}:{line} (`{ref['test']}`)"
        return cite_test(root, ref["file"], line, ref["test"], symbols)
    if "find" in ref:
        line = find_line(path, ref["find"])
        if frozen(ref["file"]):
            return f"{ref['file']}:{line}"
        return cite_anchor(root, ref["file"], line, ref["find"], symbols)
    return ref["file"]


def slug(text, part: bool = False) -> str:
    """A name as it goes into an id: its letters, digits, `_` and `.` stay, anything else becomes
    `-`. A part of a compound id loses its dots too (`part`)."""
    if text is None:
        return "none"
    return re.sub(r"[^A-Za-z0-9_.]+" if not part else r"[^A-Za-z0-9_]+", "-", str(text)).strip("-._") or "none"


def read_journal(path: Path) -> dict[str, set]:
    """The journal of the stand-ins: a story, and the (kind, call, what) it passed through. Six
    columns: the last is the first word of the request of the step, written by record_journal
    from the spec, so that a story changed under a journal that stayed is refused."""
    out: dict[str, set] = {}
    head = next((line for line in path.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")), "")
    if head.split("\t") != ["story", "step", "kind", "call", "what", "request"]:
        raise Refused(f"{path}: the journal begins with `story\tstep\tkind\tcall\twhat\trequest`: "
                      "record the journal of this tree again (--journal)")
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line or line.startswith("#") or line.startswith("story\t"):
            continue
        cols = line.split("\t")
        if len(cols) != 6:
            raise Refused(f"{path}:{i}: a line of the journal has six columns (story, step, kind, call, what, request): "
                          "record the journal of this tree again (--journal)")
        out.setdefault(cols[0], set()).add(tuple(cols[2:5]))
    return out


def journal_requests(path: Path) -> dict[tuple[str, int], str]:
    """{(story, step): the first word of the request the journal says was made there}."""
    out: dict[tuple[str, int], str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line.startswith("story\t"):
            continue
        cols = line.split("\t")
        if cols[1].isdigit() and cols[5] != "-":
            out[(cols[0], int(cols[1]))] = cols[5]
    return out


def journal_steps(path: Path) -> dict[str, dict[tuple, list[int]]]:
    """{story: {(kind, call, what): the steps it answered in}}, from the journal's own column: a
    stand-in is judged by what the story expected at that step, not at another."""
    out: dict[str, dict[tuple, list[int]]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line.startswith("story\t"):
            continue
        cols = line.split("\t")
        step = int(cols[1]) if cols[1].isdigit() else "setup"
        out.setdefault(cols[0], {}).setdefault(tuple(cols[2:5]), []).append(step)
    return out


JOURNAL_HEAD = ("# recorded by tools/obligations.py --journal: the crate's replay of the Rust model with the recorded "
                "answers (cargo test -p specte-model --test stories -- --nocapture), one line per answer nothing computed; "
                "the last column is the first word of the request of that step, from the spec at the recording (-: no request)")


def record_journal(root: Path) -> str:
    """The journal of the stand-ins as the crate's replay prints it (`stand-in` lines of
    rust/model/tests/stories.rs): the text of the file. The replay must pass."""
    env = dict(os.environ, CARGO_TARGET_DIR=os.environ.get("CARGO_TARGET_DIR") or str(root / "build" / "cargo-target"))
    try:
        done = subprocess.run(["cargo", "test", "-q", "-p", "specte-model", "--test", "stories", "-j", "4", "--", "--nocapture"],
                              cwd=root / "rust", env=env, capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused(f"the crate's replay did not run: {e}")
    lines = [l[len("stand-in\t"):] for l in (done.stdout + done.stderr).splitlines() if l.startswith("stand-in\t")]
    if done.returncode != 0 or not lines:
        raise Refused("the crate's replay did not pass, or printed no stand-in: "
                      + (done.stdout + done.stderr).strip()[-600:])
    asked = {(s["id"], i): step["request"].split(" ")[0].split("&")[0] for s in load_spec(root / "spec")["stories"]
             for i, step in enumerate(s["steps"]) if step.get("action") == "host"}
    rows = []
    for line in lines:
        story, step, kind, call, what = line.split("\t", 4)
        rows.append("\t".join([story, step, kind, call, what, asked.get((story, int(step)), "-") if step.isdigit() else "-"]))
    return "\n".join([JOURNAL_HEAD, "story\tstep\tkind\tcall\twhat\trequest"] + rows) + "\n"


def counted(path: Path, block: dict, judged: dict[str, list], want: dict[str, str]) -> OrderedDict:
    """The counts a record says beside its verdicts. One that disagrees with the verdicts is
    refused: a record is read for what it judges, not for what it sums up."""
    said = OrderedDict((k, v) for k, v in block.items() if isinstance(v, int) and not isinstance(v, bool))
    for name, outcome in want.items():
        here = len(judged) if name == "tests" else sum(o[0] == outcome for o in judged.values())
        if name in said and said[name] != here:
            raise Refused(f"{path}: it says {said[name]} {name}, and judges {here} so")
    return said


def read_robot(path: Path) -> OrderedDict:
    """`results.json` of a Robot run, from the `by_test` of its suites: {story: [outcome, why]},
    and what each suite counted."""
    out: dict[str, list] = {}
    counters = OrderedDict()
    for suite, block in load(path).items():
        if suite.startswith("$"):
            continue
        judged: dict[str, list] = {}
        for sid, verdict in block["by_test"].items():
            if verdict not in OUTCOME:
                raise Refused(f"{path}: {sid} is {verdict!r}, which is not a verdict of Robot")
            if sid in out:
                raise Refused(f"{path}: {sid} is judged in two suites")
            judged[sid] = out[sid] = [OUTCOME[verdict], ""]
        counters[suite] = counted(path, block, judged, {"passed": "pass", "failed": "failed", "skipped": "skipped", "tests": ""})
    return OrderedDict(stories=out, counters=counters)


def read_run_stories(path: Path) -> OrderedDict:
    """The summary line of a log of tools/run_stories.py: {story: [outcome, why]}, and its counts.
    The last one is read: a run appends one per suite, and the last ended last."""
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith('{"target":')]
    if not lines:
        raise Refused(f"{path}: no summary line of tools/run_stories.py")
    last = json.loads(lines[-1])
    out: dict[str, list] = {}
    for sid, s in last["stories"].items():
        ok = s.get("ok")
        out[sid] = (["pass", ""] if ok is True else ["failed", s.get("error") or ""]
                    if ok is False else ["skipped", s.get("reason") or s.get("error") or "not judged"])
    said = counted(path, last, out, {"passed": "pass", "failed": "failed", "skipped": "skipped"})
    return OrderedDict(stories=out, counters=OrderedDict([(str(last.get("suite") or "the suite"), said)]))


READERS = {"robot": read_robot, "run_stories": read_run_stories}


def run_said(run: OrderedDict) -> OrderedDict:
    """A run as the ledger keeps it: what it judged, without the outcome of each story (each is in `stories`)."""
    said = OrderedDict((k, v) for k, v in run.items() if k not in ("outcome", "why"))
    said["passed"] = sorted(s for s, o in run["outcome"].items() if o == "pass")
    said["skipped"] = OrderedDict((s, run["why"][s]) for s, o in run["outcome"].items() if o == "skipped")
    said["failed"] = sorted(s for s, o in run["outcome"].items() if o == "failed")
    return said


def beside_status(spec: dict, fired_keys: set, seen_states: set, words: set, commands: dict, port_status: OrderedDict) -> OrderedDict:
    """The numbers of tools/status.py beside those of the ledger: the same replay, counted as
    tools/coverage.py counts it. coverage.py takes, for a key a story fired, the last of its ways
    (`by_key = {key(t): t}`), and a command as sent when the first word of a request is its id.
    The ledger keeps the transition each story fired, and the `prefix` of the command's row."""
    by_key = {key(t): t for t in spec["transitions"]}
    status_states = {"boot"}
    for k in fired_keys & set(by_key):
        t = by_key[k]
        status_states.add(t["from"])
        status_states.update(str(n) for n in (t.get("to"), t.get("push")) if n and not str(n).startswith("$"))
    all_states = set(spec["states"])
    hw_keys = {key(t) for t in spec["transitions"] if hardware_transition(t, spec["states"])}
    ids, sent = words & set(commands), commands_of(words, commands)
    by_prefix = OrderedDict(sorted((c, commands[c]["prefix"]) for c in sent - ids))
    return OrderedDict(
        transitions=OrderedDict(total=len(spec["transitions"]), keys=len(by_key), status_fired=len(fired_keys & set(by_key)),
                                ledger_never=len(set(by_key) - fired_keys), peripheral=len(hw_keys),
                                never_and_peripheral=len((set(by_key) - fired_keys) & hw_keys)),
        states=OrderedDict(total=len(all_states), status=len(status_states & all_states), ledger=len(seen_states & all_states),
                           only_status=sorted((status_states - seen_states) & all_states),
                           only_ledger=sorted((seen_states - status_states) & all_states),
                           hardware_only=len({s for s in all_states if HW.search(s)}), never=len(all_states - seen_states)),
        host_commands=OrderedDict(total=len(commands), status=len(ids), ledger=len(sent),
                                  never_status=sorted(set(commands) - ids), never_ledger=sorted(set(commands) - sent),
                                  by_prefix=OrderedDict((c, p) for c, p in by_prefix.items())),
        port_map=port_status)


def read_journeys(path: Path) -> OrderedDict:
    """A journey.json of rust/board/tools/journey.py: what passed, and what the board said of itself."""
    d = load(path)
    if not isinstance(d.get("journeys"), list):
        raise Refused(f"{path}: not the record of a run of the journeys")
    bad = [j["name"] for j in d["journeys"] if j.get("ok") is not True]
    said = d.get("identity") or {}
    return OrderedDict(
        total=len(d["journeys"]), passed=len(d["journeys"]) - len(bad), not_passed=bad,
        checks=sum(len(j.get("checks") or {}) for j in d["journeys"]),
        wallet=said.get("wallet"), crypto=said.get("crypto"), entropy=said.get("entropy"),
        renderer=said.get("renderer"), image=said.get("image"), image_unit=said.get("image_unit"),
        spec=said.get("spec"), began=d.get("began"),
        of={j["name"]: j.get("checks") or {} for j in d["journeys"]})


def read_image(path: Path) -> OrderedDict:
    """An image.json of rust/board/tools/build_image.py: the image a commit builds to."""
    d = load(path)
    if "image" not in d or "commit" not in d:
        raise Refused(f"{path}: not the record of a build of the image")
    return OrderedDict(commit=d["commit"], crate=d.get("crate"), features=d.get("features"), target=d.get("target"),
                       bytes=d["image"].get("bytes"), crc32=d["image"].get("crc32"), sha256=d["image"].get("sha256"),
                       toolchain=d.get("toolchain"), built=d.get("built"), seconds=d.get("seconds"), differs=d.get("differs"))


def reported(src: str, fn: str) -> dict[str, str]:
    """The keys of the `json!({ ... })` a function of the firmware returns, and what each is given."""
    m = re.search(r"\n    fn %s\(&mut self\) -> J \{\n(.*?)\n    \}\n" % fn, src, re.S)
    if m is None:
        raise Refused(f"{FIRMWARE}: no `fn {fn}(&mut self) -> J`")
    return dict(re.findall(r'"([a-z_]+)":\s*([^,\n]+)', m.group(1)))


def refused_commands(src: str) -> list[str]:
    """The host commands rust/crypto refuses rather than fakes (`not in this build`)."""
    out = []
    for line in src.splitlines():
        if 'refused("not in this build")' in line:
            out += re.findall(r'"([a-z_]+)"', line.split("=>")[0])
    return sorted(set(out))


def asked(story: dict) -> set[str]:
    """The first word of every host request a story sends."""
    return {step["request"].split(" ")[0].split("&")[0] for step in story["steps"] if step.get("action") == "host"}


def commands_of(words: set, commands: dict) -> set[str]:
    """The rows of the command table a first word names: the id of the command, or the
    `prefix` of its row, as the harness knows a request (`_host_command`,
    python/specter_harness/spec.py): `bip39:` is `backup`. A prefix in parentheses is what the
    legacy detects in a payload, and names nothing."""
    return {c for c in commands if c in words or ((commands[c].get("prefix") or "(")[:1] != "(" and commands[c]["prefix"] in words)}


RANK = {"response": 3, "response_psbt_sigs_like": 2, "response_regex": 1}   # what the host is answered
SHOWN = {"title": 3, "message": 3, "title_prefix": 1, "title_contains": 1}  # what the panel shows
HOW = {3: "value", 2: "signatures", 1: "shape", 0: "nothing"}
LEVEL = {"value": 3, "signatures": 2, "shape": 1, "nothing": 0}
SAID = {"value": "by value", "signatures": "by its signatures", "shape": "by a shape only", "nothing": "not at all"}
ANSWERED_BY = ("answer", "sign", "sign_message", "phrase")  # a stand-in that is the answer the host is given
SHOWN_BY = ("review", "show_message", "seed_qr", "bip85", "xpub_export")       # a stand-in that is the text of a screen
BOTH = ("mnemonic_is_valid", "check_wallet", "wallet_address")                 # answered to the host, and shown
NOT_COMPARED = ("wallet_export",)   # the code of a screen, which no expectation of a story reads: the message of the export is a
#                                    # fixed sentence and the code is the JSON; `elsewhere` of port/ledger.json says what judges it
FIXED_ANSWERS = ("error: User cancelled",)   # the answer of a flow the user left: nothing of the computation

# The card behind the seam of the model (#136; #196). Three calls of the journal are neither an
# answer the host is given nor the text of a screen: they are what went to the card. No step of
# a story judges them (a story judges screens and answers, never bytes): what judges them is
# what reads the card, a test of the tree or a check of a journey, named per call in
# port/ledger.json (`elsewhere`) as for a value a story does not compare. Which are stand-ins:
#   storage        the card says what it is, the card of the memory or no card: a stand-in.
#   storage.write  a write the card of the memory took: a stand-in. A write a filesystem took
#                  is genuine, and is never a line of the journal, for only the card of the
#                  memory says its writes (rust/model/src/storage.rs).
#   saved          the content of a file, as the wallet answered it: recorded where the answers
#                  are recorded. The journal gives it the kind of that answer: `recorded` for
#                  the mnemonic of BIP-85, which is the phrase of the test vector, `shaped`
#                  (read as a placeholder) for every other file.
# `genuine` as the kind of a story (a pass at a tier with the real wallet) speaks of the wallet,
# never of the card: no run on record says whether it had one.
CARD_BY = ("storage", "storage.write", "saved")


def step_ranks(expect: dict) -> tuple[int, int]:
    """(how a step judges what the host is answered, how it judges what the panel shows): 3 by value,
    2 by the signatures, 1 by a shape, 0 not at all. `error: User cancelled` is the answer of a flow the
    user left: it says nothing of the computation."""
    answered = max((rank for name, rank in RANK.items() if name in expect
                    and not (name == "response" and expect[name] in FIXED_ANSWERS)), default=0)
    shown = max((rank for name, rank in SHOWN.items() if name in expect), default=0)
    return answered, shown


def stand_rank(call: str, step: dict) -> int:
    """How a step judges a stand-in, by what the stand-in is: the text of a screen by what the step expects of the
    panel; the answer the host is given by what it expects of the answer, at a step that asks the host nothing;
    both by the stronger; a line of the card (`storage`, `storage.write`, `saved`) by nothing, whatever the step
    expects: no expectation of a story holds a byte of the card."""
    if call in CARD_BY:
        return 0
    answered, shown = step_ranks(step.get("expect") or {})
    if call == "wallet_address":
        # what it draws on the screen is the address and the line of the policy, nothing else: the title
        # carries the name of the wallet, which the rows wrote. So a step looks at it by an expectation on
        # a text of the screen (`message`), never by the title or the note.
        shown = 3 if "message" in (step.get("expect") or {}) else 0
    if call in SHOWN_BY:
        return shown
    if call in BOTH:
        return max(answered if step.get("action") == "host" else 0, shown)
    return answered if step.get("action") == "host" else 0


def compared_how(story: dict, commands: dict) -> OrderedDict[str, str]:
    """{command: how the story compares the answer the host is given}: `value` (a `response`),
    `signatures` (`response_psbt_sigs_like`: the partial signatures of a signed PSBT), `shape`
    (`response_regex`). Asked more than once, a command keeps the strongest. What a screen shows
    of the answer is not the answer the host is given: it judges a stand-in, not the row of a command."""
    how: dict[str, int] = {}
    for step in story["steps"]:
        if step.get("action") == "host":
            answered = step_ranks(step.get("expect") or {})[0]
            if answered:
                for cmd in commands_of({step["request"].split(" ")[0].split("&")[0]}, commands):
                    how[cmd] = max(how.get(cmd, 0), answered)
    return OrderedDict(sorted((c, HOW[r]) for c, r in how.items()))


def peripheral(text: str) -> str | None:
    """The capability a name of the spec needs, by the words tools/coverage.py goes by."""
    m = HW.search(text)
    return HW_WORDS.get(m.group(2)) if m else None


def command_peripheral(cmd: str) -> str | None:
    if cmd in ("loadsdtxt", "savesdtxt", "listsdfiles") or "sd" in cmd:
        return "sd"
    if cmd in ("qrcode", "scan", "showqr"):
        return "qr-scanner"
    if cmd == "print":
        return "printer"
    return peripheral(cmd)


def transition_peripheral(t: dict) -> str | None:
    """The capability a transition needs, or None. Each field is matched on its own: joined, the
    first word of `to` or the last of `from` would lose the edge tools/coverage.py's regex needs."""
    for field in ("from", "to", "push", "pipeline"):
        need = peripheral(str(t.get(field) or ""))
        if need:
            return need
    return None


def transition_line(path: Path, t: dict) -> int:
    """The line a transition of a flow file starts on: the block of its `from` that has its
    `do`, its `arg` and its `when` (two ways of one key differ by their guards)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if '"from": ' in line]
    for n, i in enumerate(starts):
        block = "\n".join(lines[i:starts[n + 1] if n + 1 < len(starts) else len(lines)])
        if f'"from": {quoted(t.get("from"))}' not in lines[i]:
            continue   # the block of another state, with the same `do` and `arg`
        if f'"do": {quoted(t.get("do"))}' not in block:
            continue
        want = {k: quoted(t.get(k)) for k in ("arg", "when") if t.get(k) is not None}
        if all(f'"{k}": {v}' in block for k, v in want.items()):
            return i + 1
    raise Refused(f"{path}: the transition {key(t)} is not found as text")


def legacy_id(item_id: str) -> str:
    """`src/gui/screens/alert.py:Alert` as an id: `gui.screens.alert.Alert`."""
    path, _, name = item_id.partition(":")
    return path.removeprefix("src/").removesuffix(".py").replace("/", ".") + "." + name


def command_table(root: Path, rel: str) -> dict[str, list[str]]:
    """The table a run of rust/board/tools/commands.py wrote: where each command was sent, and
    how the host judged it (a hand-run table: no story sends these again). It is cited as the
    tree names it, never by the path of the checkout."""
    path = root / rel
    out: dict[str, list[str]] = {}
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        cols = [c.strip() for c in line.split("|")]
        if len(cols) != 7 or cols[1] in ("request", "---"):
            continue
        word = re.match(r"[A-Za-z0-9_]+", cols[1].strip("`"))
        cmd = word.group(0) if word else ""
        if cols[1].startswith("a phrase, scanned"):
            cmd = "import_mnemonic"
        elif cols[1].startswith("a file of wallet software"):
            cmd = "coldcard / specter / bluewallet exports"
        out.setdefault({"bip39": "backup"}.get(cmd, cmd), []).append(f"{rel}:{i} ({cols[5]})")
    return out


def row_line(root: Path, table: str, rid: str) -> str:
    """The line of a row of port/map.json: searched from its table on (ids repeat across tables)."""
    return str(find_line(root / PORT_MAP, quoted(rid) + ": {", find_line(root / PORT_MAP, quoted(table) + ": {")))


def family(name: str) -> str:
    """The first word of a name of the spec: the screen family a state or a transition is of."""
    return name.split(".")[0].split("_")[0]


# --------------------------------------------------------------------------- the ledger

def entry(category: str, id_: str, title: str, **more) -> OrderedDict:
    """One obligation, with what every obligation has; a source may say more."""
    e = OrderedDict(id=id_, category=category, title=title, status="open")
    for field in ("tier", "executors", "acceptance", "verification"):
        e[field] = more.pop(field, CATEGORY_TIER[category] if field == "tier" else CATEGORIES[category][field])
    e["dependencies"] = more.pop("dependencies", [])
    e["source"] = more.pop("source", CATEGORIES[category]["label"])
    e["evidence"] = more.pop("evidence", [])
    e.update(more)
    return e


def build(root: Path = ROOT) -> OrderedDict:
    """The ledger of the tree at `root`, from the tree and from port/ledger.json."""
    root = Path(root)
    symbols = symbols_of(root)   # one index of the tree for every citation this build makes
    notes = load(root / NOTES)
    spec = load_spec(root / "spec")
    states = OrderedDict((s, st) for s, st in spec["states"].items() if "file" in st)  # no dyn.error
    transitions, commands = spec["transitions"], spec["commands"]
    stories = OrderedDict((s["id"], s) for s in spec["stories"])
    suites = {sid: s["file"].removesuffix(".json") for sid, s in stories.items()}
    port = load(root / PORT_MAP)
    legacy = load(root / LEGACY_MAP)
    fallbacks = load(root / FALLBACKS)["stories"]
    journal = read_journal(root / notes["journal"])
    steps = journal_steps(root / notes["journal"])
    for (sid, at), word in journal_requests(root / notes["journal"]).items():   # the step is the step of this tree's story
        if sid not in stories or at >= len(stories[sid]["steps"]):
            continue   # a step the story has not is refused below, where the stories are read
        step = stories[sid]["steps"][at]
        here = step["request"].split(" ")[0].split("&")[0] if step.get("action") == "host" else "no request"
        if here != word:
            raise Refused(f"{notes['journal']}: step {at} of {sid} asks `{here}`, and the journal says `{word}` was asked there: "
                          "record the journal of this tree again (--journal)")
    unread = sorted({st[1] for stands in journal.values() for st in stands}
                    - {KEY_FIXTURE, *ANSWERED_BY, *SHOWN_BY, *BOTH, *CARD_BY, *NOT_COMPARED})
    if unread:
        raise Refused("the journal has a stand-in this tool does not read: " + ", ".join(unread)
                      + ": say in ANSWERED_BY, SHOWN_BY, BOTH, CARD_BY or NOT_COMPARED of tools/obligations.py what can judge it")
    # the kinds of the journal are those of a stand-in: a line that says itself genuine (a write a
    # filesystem took is genuine, and only the card of the memory says its writes) is not one
    unknown = sorted({st[0] for stands in journal.values() for st in stands} - set(JOURNAL_KINDS))
    if unknown:
        raise Refused("the journal has a kind this tool does not read: " + ", ".join(unknown)
                      + ": the kinds are " + ", ".join(JOURNAL_KINDS) + "; record the journal of this tree again (--journal)")
    fired, seen = replay_stories(spec)
    fired_keys = set().union(*fired.values()) if fired else set()
    seen_states = set().union(*seen.values()) if seen else set()
    by_key: dict[tuple, list] = OrderedDict()
    for t in transitions:
        by_key.setdefault(key(t), []).append(t)

    # ---- the runs: what a tier says of a story, read from a record the tree has
    runs = []
    for run in notes["runs"]:
        lacking = sorted({"id", "tier", "wallet", "commit", "date", "suites", "record"} - set(run))
        if lacking:
            raise Refused(f"run {run.get('id', '?')!r}: it lacks {', '.join(lacking)}")
        if run["tier"] not in ("B", "C", "D"):
            raise Refused(f"run {run['id']!r}: tier A is read from {PORT_MAP}, never written by hand")
        if run["wallet"] not in ("real", "recorded") or not re.fullmatch(r"[0-9a-f]{7,40}", run["commit"]):
            raise Refused(f"run {run['id']!r}: wallet is `real` or `recorded`, commit is a hash")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", run["date"]):
            raise Refused(f"run {run['id']!r}: date is YYYY-MM-DD")
        if not (root / run["record"]).is_file():
            raise Refused(f"run {run['id']!r}: the record {run['record']} is not in the tree")
        if not set(run["suites"]) <= set(suites.values()):
            raise Refused(f"run {run['id']!r}: a suite that spec/stories does not have")
        said = run.get("stories", {})
        judged: dict[str, list] = {}
        counters: list = []
        if run.get("results"):
            if said:
                raise Refused(f"run {run['id']!r}: its outcomes are read from its record; none is written by hand")
            for res in run["results"]:
                if not (root / res["file"]).is_file():
                    raise Refused(f"run {run['id']!r}: the record {res['file']} is not in the tree")
                if res.get("reader") not in READERS:
                    raise Refused(f"run {run['id']!r}: a record is read by one of {', '.join(READERS)}")
                read = READERS[res["reader"]](root / res["file"])
                for sid, o in read["stories"].items():
                    if sid in judged:
                        raise Refused(f"run {run['id']!r}: {sid} is judged by two of its records")
                    judged[sid] = o
                counters.append(read["counters"])
            read_from = "its record"
        else:
            # the record is prose: the note says what the run judged, and cites the line that says it
            if not run.get("says"):
                raise Refused(f"run {run['id']!r}: a run whose record is prose cites (`says`) the line of its result")
            named = list(said.get("skipped", {})) + list(said.get("failed", [])) + list(said.get("passed", []) if isinstance(said.get("passed"), list) else [])
            if [s for s in named if s not in stories]:
                raise Refused(f"run {run['id']!r}: unknown story {[s for s in named if s not in stories][0]!r}")
            judged = {sid: ["skipped", why] for sid, why in said.get("skipped", {}).items()}
            judged.update((sid, ["failed", ""]) for sid in said.get("failed", []))
            read_from = "the note: its record is prose"
        outcome, why, missing = {}, {}, []
        for sid in (s for s in stories if suites[s] in run["suites"]):
            if sid in judged:
                outcome[sid], why[sid] = judged[sid]
            elif not run.get("results") and (said.get("passed") == "all" or sid in said.get("passed", [])):
                outcome[sid], why[sid] = "pass", ""
            else:
                missing.append(sid)
        unknown = [sid for sid in judged if sid not in stories]
        if unknown:
            raise Refused(f"run {run['id']!r}: its record judges {unknown[0]!r}, a story the spec has not: the record is of another tree")
        stray = [sid for sid in judged if suites[sid] not in run["suites"]]
        if stray:
            raise Refused(f"run {run['id']!r}: its record judges {stray[0]!r}, a story of a suite it does not name")
        runs.append(OrderedDict([(k, v) for k, v in run.items() if k != "stories"]
                                + [("read_from", read_from), ("says", [cite(root, r, symbols) for r in run.get("says", [])]),
                                   ("outcome", outcome), ("why", why), ("missing", missing), ("counters", counters)]))
    twice = [f"{k} on {d}" for (k, d), n in Counter((r["tier"], r["date"]) for r in runs).items() if n > 1]
    if twice:
        raise Refused("two runs of one tier on one day, and the latest of a tier would not be told apart: " + ", ".join(twice))
    runs.sort(key=lambda r: (r["date"], r["tier"]))   # the latest run of a tier is the last of its tier
    real = {r["tier"] for r in runs if r["wallet"] == "real"}   # a pass says the computation only with the real wallet
    proven = {t for table in ("states", "menus", "commands") for e in port[table].values() for t in e.get("tests", [])}
    nightly = {sid for sid, st in stories.items() if "edge" in (st.get("tags") or [])}  # run outside the gate (tools/gen_robot.py)

    # ---- the journeys of the board tools and the image, from a record in the tree
    journey_runs, images = [], []
    for jr in notes.get("journey_runs", []):
        if not (root / jr["record"]).is_file():
            raise Refused(f"journey run {jr['record']} is not in the tree")
        if not re.fullmatch(r"[0-9a-f]{7,40}", jr["commit"]):
            raise Refused(f"journey run {jr['record']}: commit is a hash")
        if jr.get("note") and not (root / jr["note"]).is_file():
            raise Refused(f"journey run {jr['record']}: its note {jr['note']} is not in the tree")
        journey_runs.append(OrderedDict(jr, **read_journeys(root / jr["record"])))
    for im in notes.get("images", []):
        if not (root / im["record"]).is_file():
            raise Refused(f"image {im['record']} is not in the tree")
        if im.get("note") and not (root / im["note"]).is_file():
            raise Refused(f"image {im['record']}: its note {im['note']} is not in the tree")
        built = read_image(root / im["record"])
        if not built["commit"].startswith(im["commit"]):
            raise Refused(f"image {im['record']}: the record says it was built at {str(built['commit'])[:7]}, not {im['commit']}")
        images.append(OrderedDict(im, **built))
    for run in runs:   # the commit of a run: what a record of the image says where the run names one, else the note
        run["commit_said_by"] = "the note's word"
        if run.get("image"):
            if not (root / run["image"]).is_file():
                raise Refused(f"run {run['id']!r}: the record of its image {run['image']} is not in the tree")
            ran = OrderedDict(record=run["image"], **read_image(root / run["image"]))
            twins = [i for i in [ran, *images] if i.get("sha256") and i["sha256"] == ran["sha256"]
                     and str(i["commit"]).startswith(run["commit"])]
            if not twins:
                raise Refused(f"run {run['id']!r}: no image of `{run['commit']}` in the tree has the bytes of {run['image']} "
                              f"(built at {ran['commit'][:7]})")
            run["commit_said_by"] = "an image record of the tree"

    # ---- what judges a value a story does not: a test of the tree, a check of a journey on the board
    def elsewhere_of(stand) -> list[str]:
        call, what = stand[1], stand[2]
        found = []
        for ref in notes.get("elsewhere", {}).get(f"{call}/{what}", []) + notes.get("elsewhere", {}).get(call, []):
            if "journey" in ref:
                for jr in journey_runs:
                    if ref["check"] in jr["of"].get(ref["journey"], {}) and jr["of"][ref["journey"]][ref["check"]] is True:
                        found.append(f"journey `{ref['journey']}` on `{jr['commit']}`: `{ref['check']}`")
                        break
                else:
                    raise Refused(f"elsewhere, {call}: no journey run in the tree passes the check `{ref['check']}` of `{ref['journey']}`")
            else:
                found.append(cite(root, ref, symbols))
        return found

    # ---- every story: what it rests on, and which tier vouches for it
    story_rows = OrderedDict()
    for sid, story in stories.items():
        tiers = OrderedDict((k, None) for k in TIERS)
        if sid in proven:
            tiers["A"] = "pass"
        vouched = []
        for run in runs:
            if sid in run["outcome"]:
                tiers[run["tier"]] = run["outcome"][sid]
                vouched.append(run)
        stands = sorted(journal.get(sid, ()))
        if len(stands) != fallbacks.get(sid, 0):
            raise Refused(f"{sid}: {notes['journal']} gives {len(stands)} stand-ins and {FALLBACKS} keeps "
                          f"{fallbacks.get(sid, 0)}: record the journal of this tree again")
        rests = [s for s in stands if s[1] != KEY_FIXTURE]
        cannot_see = [s for s in rests if JOURNAL_KINDS[s[0]] == "placeholder"]
        how = compared_how(story, commands)
        compares = list(how)
        if any(isinstance(i, int) and i >= len(story["steps"]) for ss in steps.get(sid, {}).values() for i in ss):
            raise Refused(f"{sid}: the journal names a step the story has not: record the journal of this tree again")

        def judged(i: int, call: str) -> tuple[int, str]:
            """The step that judges what step `i` asked, and how. A step expects what its own action left
            on the screen, and so does the step after it where that one expects and does nothing else:
            the two are one look, written as the stories that were recorded are (the click, then what
            the screen shows). Of the two looks the stronger says how, and names the step."""
            here = (i, stand_rank(call, story["steps"][i]))
            after = story["steps"][i + 1] if i + 1 < len(story["steps"]) else {}
            there = (i + 1, stand_rank(call, after)) if not after.get("action") else here
            step, rank = there if there[1] > here[1] else here
            return step, HOW[rank]

        at = [[((i, "nothing") if not isinstance(i, int) else judged(i, s[1])) for i in steps.get(sid, {}).get(s, ("setup",))] for s in rests]
        level = [HOW[min(LEVEL[lv] for _, lv in a)] for a in at]
        seen = [HOW[max(LEVEL[lv] for _, lv in a)] for a in at]
        least = [min(a, key=lambda p: LEVEL[p[1]])[0] for a in at]
        most = [max(a, key=lambda p: LEVEL[p[1]])[0] for a in at]
        compared = [s for s, lv in zip(rests, level) if LEVEL[lv] >= 2]
        blind = [s for s, sv in zip(rests, seen) if sv == "nothing" and s in cannot_see]
        judged_elsewhere = {s[2] or s[1]: elsewhere_of(s) for s, lv in zip(rests, level) if LEVEL[lv] <= 1}
        nowhere = sorted(k for k, v in judged_elsewhere.items() if not v)
        verdict = ("" if not rests else "the story" if all(LEVEL[lv] >= 2 for lv in level) else "nowhere" if nowhere
                   else "the story, a shape of it" if all(lv != "nothing" for lv in level) else "elsewhere")
        if "pass" not in tiers.values():
            kind = "no evidence"
        elif not rests:
            kind = "navigation"
        elif any(tiers[k] == "pass" and k in real for k in "BCD"):
            kind = "genuine"
        else:
            kind = "placeholder" if cannot_see else "recorded"
        story_file = root / "spec" / "stories" / story["file"]
        find_line(story_file, quoted(sid))   # the tree is asked: the story is where its file says
        story_rows[sid] = OrderedDict(
            suite=suites[sid], kind=kind, tiers=tiers, rests_on=[list(s) for s in rests],
            key_fixture=any(s[1] == KEY_FIXTURE for s in stands),
            cannot_see=[list(s) for s in cannot_see], compares=compares, compares_value=[list(s) for s in compared],
            judged=verdict, level=level, seen=seen, least=least, most=most, blind=[list(x) for x in blind], compares_how=how,
            judged_elsewhere=OrderedDict((k, v) for k, v in judged_elsewhere.items() if v), nowhere=nowhere,
            skipped_for={run["tier"]: run["why"][sid] for run in vouched
                         if run["outcome"][sid] == "skipped" and tiers[run["tier"]] == "skipped"},
            evidence=[f"spec#story.{sid}"]   # the story's id is the citation; its file keeps it wherever
            + [f"{run['record']} (tier {run['tier']}, {run['commit']}: {run['executor']})" for run in vouched],
        )

    out: list[OrderedDict] = []

    # ---- invariants: the proof is a test function the tree has, or `none`
    invariants = []
    for inv in notes["invariants"]:
        proofs = inv["proof"] if isinstance(inv["proof"], list) else [inv["proof"]]
        proof = "none" if proofs == ["none"] else "; ".join(cite(root, p, symbols) for p in proofs)
        sources = [cite(root, r, symbols) for r in inv["source"]]
        invariants.append(OrderedDict(inv, proof_where=proof, sources=sources))
        if not proofs or proofs == [""]:
            raise Refused(f"invariant {inv['id']!r}: its proof is a test the tree has, or `none`")
        if proof == "none":
            out.append(entry("invariant", inv["id"], inv["statement"], tier=inv["tier"], executors=inv["executors"],
                             evidence=sources, partial=inv.get("partial", "nothing tests it today")))
        elif inv.get("partial"):
            # proven in part: what is proven is cited, and what stays is owed
            out.append(entry("invariant", inv["id"], inv["statement"], tier=inv["tier"], executors=inv["executors"],
                             evidence=[proof] + sources, proof=proof, partial=inv["partial"], status="in course",
                             in_course=OrderedDict(who="a test of the tree, in part", issue=inv.get("issue", ""))))

    # ---- capabilities: what `!status` and `!identity` say, read from the firmware
    firmware = (root / FIRMWARE).read_text(encoding="utf-8")
    report = {fn: reported(firmware, fn) for fn in ("status", "identity")}
    cap_of = {c[0]: f"CAP.{c[0]}" for c in CAPABILITIES}
    for cid, title, fields, use in CAPABILITIES:
        said = [report[fn].get(f) for fn in report for f in fields]
        if "true" in said:
            continue
        evidence = []
        for fn in report:
            named = ", ".join(f"`{f}` is {report[fn][f]}" for f in fields if f in report[fn]) or "names none of its fields"
            at = find_line(root / FIRMWARE, f'fn {fn}(&mut self) -> J')
            evidence.append(f"{cite_anchor(root, FIRMWARE, at, f'fn {fn}(&mut self) -> J', symbols)} (`!{fn}`: {named})")
        out.append(entry("capability", cap_of[cid], title, tier="D", evidence=evidence, fields=fields, use=use,
                         today="`!status` says it is not there" if "false" in said else "neither `!status` nor `!identity` says a thing of it"))
    cap_ids = {e["id"] for e in out if e["category"] == "capability"}

    def waits_on(need: str | None) -> list[str]:
        return [cap_of[need]] if need in cap_of and cap_of[need] in cap_ids else []

    # ---- stand-ins: a story whose pass rests on an answer nothing computed
    for sid, row in story_rows.items():
        if row["rests_on"]:
            out.append(entry("stand-in", f"STANDIN.{sid}", f"a story whose pass rests on a stand-in: {sid}",
                             evidence=row["evidence"], story=sid, stands=row["rests_on"], cannot_see=row["cannot_see"],
                             compares=row["compares"], compares_how=row["compares_how"], compares_value=row["compares_value"],
                             judged=row["judged"], level=row["level"], seen=row["seen"], least=row["least"], most=row["most"],
                             blind=row["blind"],
                             judged_elsewhere=row["judged_elsewhere"], nowhere=row["nowhere"],
                             kind_today=row["kind"],
                             why="in the gate " + "; ".join(f"`{w or c}` is a {JOURNAL_KINDS[k]}" for k, c, w in row["rests_on"])))
    # ---- host commands no story sends
    words = set().union(*(asked(s) for s in stories.values())) if stories else set()
    sent = commands_of(words, commands)
    no_row = sorted(words - set(commands) - {commands[c]["prefix"] for c in commands if commands[c].get("prefix")})
    if no_row:
        raise Refused(f"a story sends a request whose first word names no row of the command table: {no_row}")
    not_in_build = refused_commands((root / WALLET).read_text(encoding="utf-8"))
    by_hand = command_table(root, notes["command_table"])
    command_file = {c["id"]: f.name for f in sorted((root / "spec" / "flows").glob("*.json")) for c in load(f).get("commands", [])}
    for cmd in sorted(set(commands) - sent):
        c, need = commands[cmd], command_peripheral(cmd)
        cpath = root / "spec" / "flows" / command_file[cmd]
        at = f"spec#command.{cmd}"
        find_line(cpath, quoted('id') + ': ' + quoted(cmd))   # the tree is asked: the row is in its flow file
        rule = cite_anchor(root, MODEL_CRYPTO, find_line(root / MODEL_CRYPTO,
                           'a command the spec gives no example for gets'),
                          'a command the spec gives no example for gets', symbols)
        refused_at = find_line(root / WALLET, 'refused(' + quoted('not in this build') + ')') if cmd in not_in_build else None
        evidence = [at, rule] + ([cite_anchor(root, WALLET, refused_at,
                   'refused(' + quoted('not in this build') + ')', symbols)] if refused_at else [])
        evidence += by_hand.get(cmd, [])
        out.append(entry("host-command", f"CMD.{slug(cmd)}", f"no story sends `{c.get('request', cmd)}`", evidence=evidence,
                         needs_peripheral=PERIPHERAL.get(need), waits_on=waits_on(need), command=cmd,
                         kind="unsupported" if cmd in not_in_build else "never sent", sent_by_hand=by_hand.get(cmd, []),
                         answer_in_the_gate="the example of the spec" if "response" in (c.get("example") or {})
                         else "`success`, the rule of the table",
                         refused_by_the_real_wallet="not in this build" if cmd in not_in_build else ""))
    # ---- the renderer: a row never drawn, an input with nothing behind it
    switches = spec["theme"].get("layout", {}).get("switches", {})
    screens_path, view_model = root / "spec" / "screens.json", root / VIEW_MODEL
    plain_row = cite_anchor(root, VIEW_MODEL, find_line(view_model, 'let plain_row = '), 'let plain_row = ', symbols)
    # A label row the spec writes as it is shown (nothing to fill in, not optional) is drawn by the
    # view model (`Model::label_text`): the tree is asked for its line before none is owed for it.
    labels, written_row = root / MODEL_LABELS, 'if let Some(written) = text.filter('
    find_line(labels, written_row)
    # A label row repeated over the controls of a state is drawn by the view model, once per
    # control, with the label or the hint the state lists for it (the loop of the controls in
    # rust/model/src/lib.rs): none is owed for it.
    find_line(view_model, 'let control_text = ')
    templates = spec["screens"]["screens"]
    begins = sorted(find_line(screens_path, quoted(t) + ': {') for t in templates)
    for tpl, template in templates.items():
        widgets = template.get("widgets", [])
        first = find_line(screens_path, quoted(tpl) + ': {')
        at = f"spec#screen.{tpl}"
        end = next((b for b in begins if b > first), 10 ** 6)   # where the next template begins
        for i, w in enumerate(widgets):
            nxt = widgets[i + 1] if i + 1 < len(widgets) else {}
            caption = nxt.get("type") == "sw" and switches.get(tpl, {}).get(nxt.get("role"), {}).get("label")
            written = bool(w.get("text")) and "{{" not in w["text"] and w.get("optional") is not True
            if (w.get("type") == "label" and w.get("role") not in DRAWN_ROLES
                    and w.get("repeat") != "controls" and not caption and not written):
                out.append(entry("renderer", f"UI.{tpl}.row.{slug(w.get('role'))}",
                                 f"a label row the view model never draws: `{tpl}`, role `{w.get('role')}`", evidence=[at, plain_row], kind="row"))
        of_template = {s for s, st in states.items() if st.get("screen") == tpl}

        def serves(t: dict, do: str) -> bool:
            """The view model draws a toggle from a `toggle` action, or from a click on `toggle` (rust/model/src/lib.rs)."""
            return t["from"] in of_template and (t.get("do") == do or (do == "toggle" and (t.get("do"), t.get("arg")) == ("click", "toggle")))

        for inp in template.get("inputs", []):
            do = "toggle" if inp.startswith("toggle ") else "scroll" if inp == "scroll" else None
            if do and not any(serves(t, do) for t in transitions):
                line_from(screens_path, quoted(inp), first, end)   # the tree is asked: the input is in the template's block
                out.append(entry("renderer", f"UI.{tpl}.input.{slug(inp)}", f"an input with no transition behind it: `{tpl}`, `{inp}`",
                                 evidence=[at, f"spec/screens.json#input.{tpl}.{inp}"], kind="input"))
    # ---- transitions and states no story reaches
    used: Counter = Counter()
    for k, ts in sorted(by_key.items()):   # by key, not by the file order of the flows
        if k in fired_keys:
            continue
        need = next((transition_peripheral(t) for t in ts if transition_peripheral(t)), None)
        base = f"TRANS.{slug(k[0], True)}.{slug(k[1], True)}.{slug(k[2], True)}"
        used[base] += 1
        ways = list(dict.fromkeys(str(t.get("to") or t.get("push") or t.get("pipeline")) for t in ts))
        for t in ts:   # the tree is asked: each way is a block its flow file has
            transition_line(root / 'spec' / 'flows' / t['file'], t)
        # the transition's key as the spec writes it is its id in the index (tools/source_index.py);
        # the id of the obligation is that key slugged, and says nothing about where the block stands
        evidence = [f"spec#transition.{k[0]}.{k[1]}.{k[2] or ''}"]
        out.append(entry("transition", base if used[base] == 1 else f"{base}-{used[base]}",
                         f"a transition no story fires: `{k[0]}` {k[1]} `{k[2] or ''}` -> {' | '.join(ways)}",
                         tier="A" if need is None else "A, D", needs_peripheral=PERIPHERAL.get(need), waits_on=waits_on(need),
                         evidence=evidence, ways=len(ts), why="no story takes this way"))
    for s in sorted(set(states) - seen_states):
        need = peripheral(s)
        spath = root / "spec" / "flows" / states[s]["file"]
        find_line(spath, quoted(s) + ': {')   # the tree is asked: the state is where its flow file says
        out.append(entry("state", f"STATE.{s}", f"a state no story reaches: `{s}`", tier="A" if need is None else "A, D",
                         needs_peripheral=PERIPHERAL.get(need), waits_on=waits_on(need),
                         evidence=[f"spec#state.{s}"]))
    # ---- the rows of the port map
    port_rows = OrderedDict()
    ids_of = {"states": set(states), "menus": set(spec["menus"]["menus"]), "commands": set(commands)}
    for table in ("states", "menus", "commands"):
        for rid, e in port[table].items():
            if rid not in ids_of[table]:
                raise Refused(f"{PORT_MAP}: `{table}` names `{rid}`, which the spec has not")
            name = f"{table}.{rid}"
            status = row_status(e, set(stories))
            exercise = [s for s in e.get("exercised_by", []) if s in story_rows]
            passed = {k: [s for s in exercise if story_rows[s]["tiers"][k] == "pass"] for k in TIERS}
            kind = "no evidence"
            for k in "DCBA":
                resting = [s for s in passed[k] if story_rows[s]["rests_on"]]
                if not passed[k]:
                    continue
                kind = ("navigation" if not resting else "genuine" if k != "A" and k in real
                        else "placeholder" if any(story_rows[s]["cannot_see"] for s in resting) else "recorded")
                break
            own = sorted({tuple(x) for s in e.get("tests", []) for x in story_rows[s]["rests_on"]
                          if OWN_ANSWER.get(x[1], "").format(what=x[2]) == name})
            compared = [s for s in exercise if story_rows[s]["compares_value"]
                        and any(OWN_ANSWER.get(x[1], "").format(what=x[2]) == name for x in story_rows[s]["compares_value"])]
            by_shape = [s for s in exercise if any(OWN_ANSWER.get(x[1], "").format(what=x[2]) == name
                                                   for x, lv in zip(story_rows[s]["rests_on"], story_rows[s]["level"]) if lv == "shape")]
            computed = [k for k in "BCD" if any(OWN_ANSWER.get(x[1], "").format(what=x[2]) == name
                                                  for s in passed[k] for x in story_rows[s]["rests_on"])]
            row_line(root, table, rid)   # the tree is asked: the row is in the map
            evidence = [f"{PORT_MAP}#{table}.{rid}"] + (story_rows[exercise[0]]["evidence"][1:] if exercise else [])
            port_rows[name] = OrderedDict(port_map=status, kind=kind, tiers=OrderedDict((k, len(v)) for k, v in passed.items()),
                                          own_answer_in_the_gate=[list(x) for x in own], asked_of_the_wallet=bool(own),
                                          own_answer_compared_by=compared,
                                          own_answer_compared_by_shape=by_shape,
                                          own_answer_computed_in=computed, exercised_by=len(exercise), source=e.get("source", ""),
                                          evidence=evidence)
            if status != "done":
                out.append(entry("port-map-row", f"PORT.{name}", f"a row no story proves on the three executors: `{name}`",
                                 evidence=evidence, port_map=status,
                                 why=status if not exercise else f"{len(exercise)} stor{'y' if len(exercise) == 1 else 'ies'} reach it in the replay; none passed on the three executors together"))
    # ---- legacy items
    legacy_path = root / LEGACY_MAP
    for items in legacy["areas"].values():
        for item in items:
            if item["status"] == "ported":
                continue
            at = f"{LEGACY_MAP}#{item['id']}"
            find_line(legacy_path, quoted(item['id']))   # the tree is asked: the item is in the map
            out.append(entry("legacy-item", f"LEGACY.{legacy_id(item['id'])}",
                             f"{item['status']}: the legacy's `{item['id'].split(':')[1]}` ({item['legacy']['file']}:{item['legacy']['line']})",
                             evidence=[at] + list(item["open"]), open=item["open"], legacy=f"{item['legacy']['file']}:{item['legacy']['line']}",
                             kind=item["kind"], why="; ".join(item["open"]) or f"the legacy map says {item['status']}, and names nothing open"))
    # ---- divergences
    follow_up = load(root / REGISTRY)["follow_up"]
    divergences = []
    for div in notes["divergences"]:
        if div["status"] not in ("open", "closed") or len(div["between"]) != 2:
            raise Refused(f"divergence {div['id']!r}: status is `open` or `closed`, between names two")
        if div["status"] == "closed" and (not div.get("closed_by") or not div.get("evidence")):
            raise Refused(f"divergence {div['id']!r}: a closed one says who closed it (`closed_by`) and cites what closed it")
        if div["registry"] and not any(div["registry"] in f for f in follow_up):
            raise Refused(f"divergence {div['id']!r}: the registry no longer carries {div['registry']!r}: say it is closed, or drop it")
        evidence = [cite(root, r, symbols) for r in div.get("evidence", [])]
        if not evidence and div["registry"]:
            find_line(root / REGISTRY, div["registry"])   # the tree is asked: the registry carries it
            # the note names an entry by its id, or by a text of it: the id is an entity of the
            # registry, the text an anchor in it
            evidence = [f"{REGISTRY}#{div['registry']}" if re.fullmatch(r"EXP-[A-Za-z0-9-]*", div["registry"])
                        else f"{REGISTRY}#find={div['registry']}"]
        if not evidence and div.get("issue"):
            evidence = [f"issue {div['issue']}"]   # said on the repository, not in the tree
        if not evidence:
            raise Refused(f"divergence {div['id']!r}: it cites nothing: an evidence in the tree, the text of the registry, or an issue")
        divergences.append(OrderedDict(div, evidence=evidence))
        if div["status"] == "open":
            out.append(entry("divergence", f"DIV.{div['id']}", div["what"], tier=div.get("tier", ""), evidence=divergences[-1]["evidence"],
                             acceptance=div["closes_when"], verification=div.get("verification", "as the entry says"),
                             executors=div.get("executors", []), kind=div.get("kind", "finding"), between=div["between"],
                             issue=div.get("issue", ""), about=div.get("about", []),
                             why=f"between {div['between'][0]} and {div['between'][1]}"))
    for f in follow_up:
        if f.startswith("EXP-") and not any(d["registry"] and d["registry"] in f for d in notes["divergences"]):
            # the registry moved and the note did not: owed as the registry says it, until the note says more
            find_line(root / REGISTRY, f[:40])   # the tree is asked: the registry names it
            out.append(entry("divergence", "DIV.unwritten." + hashlib.sha1(f.encode("utf-8")).hexdigest()[:10], f, tier="",
                             evidence=[f"{REGISTRY}#{re.match(r'EXP-[A-Za-z0-9-]*', f).group(0)}"],
                             acceptance=f"an entry of {NOTES} says what it is, between what, and when it closes",
                             verification="the entry is there, and this obligation is not", executors=[], kind="unwritten",
                             between=["the registry", NOTES], issue="", about=[],
                             why="the registry names it; the note does not"))

    # ---- the notes: a claim in course, a waiver. The tree is asked first.
    ids = [e["id"] for e in out]
    if len(set(ids)) != len(ids):
        raise Refused("two obligations have one id: " + ", ".join(sorted(i for i, n in Counter(ids).items() if n > 1)))
    by_id = OrderedDict((e["id"], e) for e in out)
    for oid, note in notes.get("notes", {}).items():
        if oid not in by_id:
            near = [i for i in by_id if i.rsplit(".", 1)[-1] in oid or oid.rsplit(".", 1)[-1] in i][:6]
            raise Refused(f"a note names {oid!r}, an obligation the tree no longer gives: the note is stale, drop it"
                          + (f" (the ledger gives {', '.join(near)})" if near else ""))
        e = by_id[oid]
        if note["status"] == "waived":
            if not note.get("reason") or not note.get("who"):
                raise Refused(f"{oid}: a waiver says why, and who gave it")
            e["status"], e["waiver"] = "waived", OrderedDict(reason=note["reason"], who=note["who"])
        elif note["status"] == "in course":
            if not note.get("who"):
                raise Refused(f"{oid}: a claim says who")
            e["status"], e["in_course"] = "in course", OrderedDict(who=note["who"], issue=note.get("issue", ""))
        elif note["status"] == "done":
            raise Refused(f"{oid}: the tree still gives this obligation: it is not done. A waiver says why it is owed no more")
        else:
            raise Refused(f"{oid}: a note says `in course`, `waived` or `done`")
    for e in out:
        for ref in e.get("about", []):
            if ref not in by_id:
                near = [i for i in by_id if i.rsplit(".", 1)[-1] in ref or ref.rsplit(".", 1)[-1] in i][:8]
                raise Refused(f"{e['id']}: it is about {ref!r}, which is not an obligation of the ledger"
                              + (f"; the ledger gives {', '.join(near)}" if near else ""))
    # ---- the journeys a user makes, and what the board's own journeys prove of them
    journeys = []
    known = {n for jr in journey_runs for n in jr["of"]}
    for j in notes["journeys"]:
        for b in j["blocked_by"]:
            if b not in by_id or by_id[b]["status"] == "waived":
                raise Refused(f"journey {j['id']!r} is blocked by {b!r}, which is not owed: drop it from blocked_by")
        unknown = [n for n in j.get("proven_by", []) if n not in known]
        if unknown:
            raise Refused(f"journey {j['id']!r} names {unknown[0]!r} as a journey of the board tools; no record in the tree has it")
        on_board = []
        for jr in journey_runs:
            named = j.get("proven_by", [])
            if named:
                on_board.append(OrderedDict(commit=jr["commit"], record=jr["record"],
                                            passed=[n for n in named if all(v is True for v in jr["of"][n].values())], of=named))
        journeys.append(OrderedDict(j, evidence=[cite(root, r, symbols) for r in j.get("evidence", [])],
                                    blocked=[by_id[b]["title"] for b in j["blocked_by"]], on_board=on_board))

    by_category = OrderedDict()
    for c in CATEGORIES:
        es = [e for e in out if e["category"] == c]
        by_category[c] = OrderedDict(total=len(es), open=sum(e["status"] == "open" for e in es),
                                     in_course=sum(e["status"] == "in course" for e in es),
                                     waived=sum(e["status"] == "waived" for e in es))
    owed = [e for e in out if e["status"] != "waived"]
    tier_count = OrderedDict((k, dict(sorted(Counter(r["tiers"][k] or "not run" for r in story_rows.values()).items()))) for k in TIERS)
    latest = OrderedDict((k, next((r["id"] for r in reversed(runs) if r["tier"] == k), None)) for k in TIERS)

    # ---- the simulator with the real wallet: measured answers, not a description
    probes = []
    for p in notes.get("probes", []):
        if not (root / p["file"]).is_file():
            raise Refused(f"probe {p['file']} is not in the tree")
        d = load(root / p["file"])
        probes.append(OrderedDict(p, binary_sha256=d.get("binary_sha256"), wallet=d.get("SPECTER_WALLET"), words=d.get("words"),
                                  answers=OrderedDict((n, OrderedDict(verdict=a.get("verdict"), answer=a.get("answer"), error=a.get("error"),
                                                                        request=a.get("request")))
                                                      for n, a in d["answers"].items())))
    measured = OrderedDict()
    for p in probes:
        judged = OrderedDict((n, a["verdict"]) for n, a in p["answers"].items() if a["verdict"] in ("ok", "FAILS"))
        measured[f"{p['name']}, {p['words']} words"] = OrderedDict(
            name=p["name"], wallet=p["wallet"], words=p["words"], binary_sha256=p["binary_sha256"],
            agrees=sum(v == "ok" for v in judged.values()), fails=[n for n, v in judged.items() if v == "FAILS"],
            not_judged=[n for n, a in p["answers"].items() if a["verdict"] not in ("ok", "FAILS")],
            answers=OrderedDict((n, a["answer"]) for n, a in p["answers"].items()))

    for e in out:  # what the real wallet answered a command no story sends, as a probe measured it
        if e["category"] == "host-command":
            found = [OrderedDict(request=a.get("request") or n, words=p["words"], verdict=a["verdict"], answer=a["answer"]) for p in probes if p["wallet"] == "real"
                     for n, a in p["answers"].items()
                     if e["command"] in commands_of({n.split(" ")[0].split("&")[0]}, commands)]
            if found:
                e["measured_with_the_real_wallet"] = found

    def said_of(p: OrderedDict) -> dict:
        return {n: (a["verdict"], a.get("answer")) for n, a in p["answers"].items()}


    builds = OrderedDict()  # per word count: which builds were probed, and what each one changes
    for count in sorted({p["words"] for p in probes}):
        ps = [p for p in probes if p["words"] == count]
        real = next((p for p in ps if p["wallet"] == "real"), None)
        same = next((p for p in ps if p["wallet"] is None and real and p["binary_sha256"] == real["binary_sha256"]), None)
        bare = next((p for p in ps if p["wallet"] is None and real and p["binary_sha256"] != real["binary_sha256"]), None)
        both_asked = sorted(set(said_of(real)) & set(said_of(same))) if real and same else []
        builds[count] = OrderedDict(
            real=real["name"] if real else None, same_binary=same["name"] if same else None,
            without_the_feature=bare["name"] if bare else None, probed=len(ps),
            binary_sha256=str(real["binary_sha256"])[:16] if real else None,
            changed_by_the_variable=sorted(n for n in both_asked if said_of(real)[n] != said_of(same)[n]), asked_together=len(both_asked),
            feature_alone_changes=sorted(n for n in sorted(set(said_of(same)) & set(said_of(bare))) if said_of(same)[n] != said_of(bare)[n])
            if same and bare else [])

    find_line(root / KEYWORDS, 'SIGNED-PSBT-PLACEHOLDER')   # the tree is asked: the placeholder is there
    ledger = OrderedDict(
        keywords_at=f"{KEYWORDS}#find=SIGNED-PSBT-PLACEHOLDER",
        counts=OrderedDict(not_waived=len(owed), open=sum(e["status"] == "open" for e in owed),
                           in_course=sum(e["status"] == "in course" for e in owed),
                           waived=sum(e["status"] == "waived" for e in out), by_category=by_category,
                           stories=OrderedDict(
                               total=len(story_rows), on_a_stand_in=sum(bool(r["rests_on"]) for r in story_rows.values()),
                               in_the_gate=sum(bool(r["rests_on"]) and r["tiers"]["A"] == "pass" for r in story_rows.values()),
                               in_the_nightly=sum(bool(r["rests_on"]) and r["tiers"]["A"] is None for r in story_rows.values()),
                               blind=sum(bool(r["blind"]) for r in story_rows.values()),
                               comparing=sum(bool(r["compares_value"]) for r in story_rows.values()),
                               comparing_a_shape=sum(r["judged"] == "the story, a shape of it" for r in story_rows.values()),
                               judged_by_the_story=sum(r["judged"] == "the story" for r in story_rows.values()),
                               judged_elsewhere=sum(r["judged"] == "elsewhere" for r in story_rows.values()),
                               judged_nowhere=sum(r["judged"] == "nowhere" for r in story_rows.values()),
                               judged_at=OrderedDict((k, sum(r["judged"] in ("the story", "the story, a shape of it") and r["tiers"][k] == "pass"
                                                                for r in story_rows.values())) for k in "BCD")),
                           port_map=OrderedDict(
                               rows=len(port_rows), done=sum(r["port_map"] == "done" for r in port_rows.values()),
                               done_on_a_stand_in=sum(r["port_map"] == "done" and bool(r["own_answer_in_the_gate"]) for r in port_rows.values()),
                               no_evidence=sum(r["kind"] == "no evidence" for r in port_rows.values()))),
        kinds=KINDS, categories=OrderedDict((c, CATEGORIES[c]["label"]) for c in CATEGORIES),
        tiers=OrderedDict((k, OrderedDict(v, stories=tier_count[k],
                                          run=latest[k] or (f"the gate of {port['evidence']['gate_run']}" if k == "A" else "none recorded")))
                          for k, v in TIERS.items()),
        gate_run=port["evidence"]["gate_run"], nightly=sorted(nightly),
        backlog=build_units(out, journeys), journeys=journeys,
        runs=[run_said(r) for r in runs],
        journey_runs=journey_runs, images=images,
        beside=beside_status(spec, fired_keys, seen_states, words, commands,
                             OrderedDict(sorted(Counter(r["port_map"] for r in port_rows.values()).items()))),
        simulator=OrderedDict(command=SLINT_SIMULATOR_COMMAND, probes=probes, measured=measured, builds=builds),
        obligations=out, stories=story_rows, port_map_rows=port_rows, invariants=invariants, divergences=divergences,
    )
    # the tool asks itself: a transition tools/coverage.py calls hardware is one that needs a peripheral here
    with_peripheral = sum(1 for e in out if e["category"] == "transition" and e.get("needs_peripheral"))
    if with_peripheral != ledger["beside"]["transitions"]["never_and_peripheral"]:
        raise Refused(f"{with_peripheral} transitions are said to need a peripheral, and tools/coverage.py's rule gives "
                      f"{ledger['beside']['transitions']['never_and_peripheral']} that were never fired: transition_peripheral "
                      "and tools/coverage.py disagree")
    # and again: every citation this build wrote is one its own resolver reads back (tools/symbol_refs.py).
    # A ledger that cites an identity the navigation cannot find would look stable and lead nowhere
    unreadable = unreadable_citations(ledger, root, symbols)
    if unreadable:
        raise Refused("the ledger cites what tools/symbol_refs.py cannot read back - a defect of this tool, not of the tree:\n  "
                      + "\n  ".join(unreadable[:12]))
    return ledger


def unreadable_citations(ledger: OrderedDict, root: Path, symbols) -> list[str]:
    """The citations of a built ledger that resolve to `missing` or `ambiguous`:
    every string that begins as a citation (docs/source-refs.md), wherever it stands."""
    bad = []

    def walk(o, where):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{where}/{k}")
        elif isinstance(o, list):
            for i, x in enumerate(o):
                walk(x, f"{where}/{i}")
        elif isinstance(o, str) and is_citation(o):
            said = resolve_citation(o, root, symbols)
            if said["status"] in ("missing", "ambiguous"):
                bad.append(f"{where}: {o}: {said['status']}" + (f": {said['detail']}" if said["detail"] else ""))

    walk(ledger, "")
    return bad


def build_units(obligations: list, journeys: list) -> list:
    """The work units the ledger gives, in the order the owner set: a security invariant without
    a test; a journey a user cannot finish today, the primary journey first; a capability and
    what waits on it; then the rest, by category, in groups a lane can take."""
    by_id = {e["id"]: e for e in obligations}
    owed = [e for e in obligations if e["status"] != "waived"]
    units: list[OrderedDict] = []

    def unit(title: str, closes, why: str, **more) -> OrderedDict | None:
        closes = [c for c in dict.fromkeys(closes) if c in by_id and by_id[c]["status"] != "waived"]
        if not closes:
            return None
        first = by_id[closes[0]]
        return OrderedDict(title=title, closes=closes, why=why,
                           acceptance=more.get("acceptance", first["acceptance"]),
                           verification=more.get("verification", first["verification"]),
                           tier=more.get("tier", first["tier"]), executors=more.get("executors", first["executors"]),
                           claimed=" ".join(sorted({by_id[c]["in_course"]["issue"] for c in closes
                                                    if by_id[c].get("in_course") and by_id[c]["in_course"]["issue"]})))

    def group(category: str, keyfn, titlefn, taken: set) -> None:
        groups: dict = OrderedDict()
        for e in owed:
            if e["category"] == category and e["id"] not in taken:
                groups.setdefault(keyfn(e), []).append(e["id"])
        for k, ids in groups.items():
            es = [by_id[i] for i in ids]
            u = unit(titlefn(k, es), ids, es[0].get("why", es[0]["source"]), acceptance=es[0]["acceptance"], verification=es[0]["verification"], tier=es[0]["tier"])
            if u:
                u["kind"] = category
                units.append(u)
                taken.update(ids)

    taken: set = set()
    for e in owed:
        if e["category"] == "invariant":
            u = unit(("what stays of: " if e.get("proof") else "the test of: ") + e["title"], [e["id"]], e["partial"])
            if u:
                u["kind"] = "invariant"
                units.append(u)
    for j in sorted(journeys, key=lambda j: not j.get("primary", False)):
        if j["blocked_by"]:
            u = unit(f"{j['title']}: make it a journey a user can finish", j["blocked_by"], f"today {j['today']}",
                     acceptance=j["acceptance"], verification=j["verification"])
            if u:
                u["journey"] = j["id"]
                units.append(u)
    for e in owed:
        if e["category"] == "capability" and e["id"] not in taken:
            u = unit(f"{e['title']}: make the board have it, with what waits on it",
                     [e["id"]] + [o["id"] for o in owed if e["id"] in o.get("waits_on", [])],
                     f"today {e['today']}: {e['use']}")
            if u:
                u["capability"] = e["id"]
                units.append(u)
    taken = {c for u in units for c in u["closes"]}
    plural = lambda n, word, words=None: f"{n} {word if n == 1 else words or word + 's'}"
    verb = lambda n, one, many: one if n == 1 else many
    group("stand-in", lambda e: (tuple(sorted({x[1] for x in e["cannot_see"]})) or ("a recorded answer",),
                               not e["blind"] if e["cannot_see"] else e["judged"] in ("the story", "the story, a shape of it")),
          lambda k, es: f"{plural(len(es), 'story', 'stories')} that {verb(len(es), 'passes', 'pass')} at tier A on {', '.join('`' + x + '`' for x in k[0])} and {verb(len(es), 'compares', 'compare')} it: "
          "keep the comparison where the answer is computed, with the real wallet"
          if k[1] else f"{plural(len(es), 'story', 'stories')} that {verb(len(es), 'passes', 'pass')} at tier A on {', '.join('`' + x + '`' for x in k[0])} that no "
          f"expectation of {verb(len(es), 'its', 'theirs')} can see: make {verb(len(es), 'it', 'them')} see it, or say why the other evidence is enough", taken)
    group("host-command", lambda e: (), lambda k, es: f"{plural(len(es), 'host command')} no story sends: a story for each, judging its answer and its panel", taken)
    group("renderer", lambda e: e["kind"],
          lambda k, es: f"the {plural(len(es), 'label row', 'label rows')} the view model never draws: draw {verb(len(es), 'it', 'them')}, or take "
          f"{verb(len(es), 'it', 'them')} out of the template" if k == "row"
          else f"the {plural(len(es), 'input', 'inputs')} with no transition behind {verb(len(es), 'it', 'them')}: a transition each, and a story "
          "that drives it", taken)
    group("transition", lambda e: (family(e["id"].split(".")[1]), bool(e.get("needs_peripheral"))),
          lambda k, es: f"stories for the {plural(len(es), 'transition', 'transitions')} of `{k[0]}` no story fires" + (" (they need a peripheral)" if k[1] else ""), taken)
    group("state", lambda e: (family(e["id"].split(".")[1]), bool(e.get("needs_peripheral"))),
          lambda k, es: f"stories for the {plural(len(es), 'state', 'states')} of `{k[0]}` no story reaches" + (" (they need a peripheral)" if k[1] else ""), taken)
    group("port-map-row", lambda e: e["port_map"], lambda k, es: f"port/map.json: the {plural(len(es), 'row', 'rows')} that {'is' if len(es) == 1 else 'are'} `{k}`: a story in each row's `tests`", taken)
    group("legacy-item", lambda e: e["id"].rsplit(".", 1)[0], lambda k, es: f"the legacy's `{k.split('.', 1)[1].replace('.', '/')}`: {plural(len(es), 'screen', 'screens')} stubbed, specified or missing", taken)
    group("divergence", lambda e: e["id"], lambda k, es: es[0]["title"], taken)
    for n, u in enumerate(units, 1):
        u["n"] = n
    return units


# --------------------------------------------------------------------------- the page

def cell(x) -> str:
    return " ".join(str(x).split()).replace("|", "\\|") or " "


def table(headers: list, lines: list) -> list:
    return ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)] + \
           ["| " + " | ".join(cell(c) for c in line) + " |" for line in lines]


MARK = {"pass": "pass", "skipped": "skipped", "failed": "FAILED", None: "-"}


def stands_text(stands: list) -> str:
    return "; ".join(f"{JOURNAL_KINDS[k]} `{w or c}`" for k, c, w in stands) or "nothing of the wallet"


def said_of_stand_ins(e: OrderedDict) -> str:
    """How a story compares each stand-in it rests on: the least of what the steps judge it and, when the
    steps do not judge it alike, the most beside, with both steps."""
    return "; ".join(f"`{w or call}` {SAID[lv]}" + (f" (step {lo}; {SAID[sv]} at step {hi})" if lv != sv else "")
                     for (k, call, w), lv, sv, lo, hi in zip(e["stands"], e["level"], e["seen"], e["least"], e["most"]))


def render(ledger: OrderedDict) -> str:
    c, cats = ledger["counts"], ledger["categories"]
    sc, pc, b = c["stories"], c["port_map"], ledger["beside"]
    rows = ledger["stories"]
    by_signature = [sid for sid, r in rows.items() if "signatures" in r.get("level", [])]
    by_cat = OrderedDict((cat, [e for e in ledger["obligations"] if e["category"] == cat]) for cat in cats)
    units = ledger["backlog"]
    t = ledger["tiers"]
    L = ["# The obligations ledger", ""]
    L += ["Generated by `tools/obligations.py --write` from the tree and from `" + NOTES + "`; never edited by hand. An "
          "obligation is one thing the port owes: work that needs doing, a gap in the verification, or a decision to take. "
          "Each one is taken from what the tree says (the port map, the legacy map, the journal of the stand-ins, the spec, "
          "the firmware's source, the research registry), and what a pass proves is read through the tiers below.", ""]
    L += ["A citation names a thing by what it is - a symbol (`rust#specte-model::widgets_of`), a spec entity "
          "(`spec#command.showaddr`), an anchor (`rust/crypto/README.md#find=...`) - never by the line it stands at today: "
          "moving a function or reordering a data file leaves this page what it was. Where each citation is today is said "
          "by `tools/obligations.py --locations` (build/navigation.json) and `tools/port.py nav`. A record of the past "
          "(a run record, a hand-run table) is cited at the line of the frozen record it is. Docs/source-refs.md says the "
          "whole scheme.", ""]
    ids = {e["id"] for e in ledger["obligations"] if e["status"] != "waived"}
    twice = OrderedDict([("a host command", sorted(i[4:] for i in ids if i.startswith("CMD.") and f"PORT.commands.{i[4:]}" in ids)),
                         ("a state", sorted(i[6:] for i in ids if i.startswith("STATE.") and f"PORT.states.{i[6:]}" in ids))])
    twice = OrderedDict((k, v) for k, v in twice.items() if v)
    L += [f"**{c['not_waived']} obligations are owed** ({c['open']} open, {c['in_course']} in course); {c['waived']} waived. "
          f"They give {len(units)} work units.", ""]
    if twice:
        under_two = sum(len(v) for v in twice.values())
        L += [f"{under_two} of them {'is' if under_two == 1 else 'are'} one gap under two ids: "
              + "; ".join(f"{len(v)} owed for {kind} and for its row of the port map ({', '.join(f'`{x}`' for x in v)})" for kind, v in twice.items())
              + f": {c['not_waived'] - sum(len(v) for v in twice.values())} things are owed.", ""]
    L += ["Of the "
          f"{sc['total']} stories, {t['A']['stories'].get('pass', 0)} are proven in the gate (tier A), "
          f"{t['B']['stories'].get('pass', 0)} pass with the real wallet on the simulator (tier B), "
          f"{t['C']['stories'].get('pass', 0)} on the device crate of the host (tier C) and "
          f"{t['D']['stories'].get('pass', 0)} on the board (tier D). "
          + "; ".join(f"{t[k]['stories'].get('not run', 0)} are not proven at tier {k}" if k == "A" else f"{t[k]['stories'].get('not run', 0)} were not run at tier {k}"
                      for k in "ACD" if t[k]["stories"].get("not run"))
          + "".join(f"; {t[k]['stories'].get('skipped', 0)} are skipped at tier {k}" for k in "CD" if t[k]["stories"].get("skipped")) + ". "
          + ("The stories not proven at tier A are the nightly tier: tagged `edge`, run outside the gate, so no gate run proves "
             "a port-map row with them (`tools/gen_robot.py`). "
             if set(ledger["nightly"]) == {x for x, r in rows.items() if r["tiers"]["A"] is None} and ledger["nightly"] else "")
          + "The skipped, and why, are in the table of the runs.", ""]
    if sc["on_a_stand_in"]:
        judged = sc["judged_by_the_story"] + sc["comparing_a_shape"]
        where = (f" Where these {judged} were run with the real wallet, their pass judges the computed answer against the legacy's: "
                 f"{sc['judged_at']['B']} of them at tier B, {sc['judged_at']['C']} at tier C, {sc['judged_at']['D']} at tier D." if judged else "")
        L += [f"{sc['on_a_stand_in']} stories pass at tier A through a stand-in beyond the key fixture: {sc['in_the_gate']} in the gate and "
              f"{sc['in_the_nightly']} in the nightly suite. {sc['blind']} of them through a placeholder no expectation of theirs can see"
              + (f", the other {sc['on_a_stand_in'] - sc['blind']} through one they compare" if sc["on_a_stand_in"] - sc["blind"] else "") + ". "
              f"Of the {sc['on_a_stand_in']}, {sc['judged_by_the_story']} compare every answer they rest on, by value or by its signatures"
              + (f", and {sc['comparing_a_shape']} compare a shape of it only, the value being judged elsewhere" if sc["comparing_a_shape"] else "")
              + "." + where + " "
              + (f"The other {sc['judged_elsewhere'] + sc['judged_nowhere']} have a stand-in the story does not judge, at the step that judges "
                 f"it least: for {sc['judged_elsewhere']} of them an example of the kind of value is judged by a test of the tree or by a check "
                 "of a journey on the board (named per story), which says nothing of what that story's own screens show; "
                 if sc["judged_elsewhere"] else "")
              + (f"{sc['judged_nowhere']} have nothing that judges the value." if sc["judged_nowhere"] else
                 "none of them has a value nothing judges."), ""]
    L += [f"Of the {pc['rows']} rows of the port map, {pc['done']} are `done` by its rule (a module, an element, and a story that passed "
          f"on the three executors of a gate run); {pc['done_on_a_stand_in']} of those have their own answer from a stand-in in the gate; "
          f"{pc['no_evidence']} rows are reached by no story in the replay: no evidence.", ""]

    L += ["## The work this gives", "",
          "A work unit is bounded: it closes the obligations it names, it has acceptance criteria, and the tier at which its "
          "work is verified. The order is the owner's: a security invariant without a test; a journey a user cannot finish "
          "today, the primary journey first; a capability, with what waits on it; then the rest, by category. A unit claimed "
          "by a lane names its issue. The first units are here; the list is whole at the end of the page.", ""]
    first = units[:18]
    L += table(["#", "work unit", "why now", "closes", "claimed", "acceptance", "tier"],
               [[u["n"], u["title"], u["why"], len(u["closes"]), u["claimed"], u["acceptance"], u["tier"]] for u in first])
    if len(units) > len(first):
        L += ["", f"... and {len(units) - len(first)} more: [the list of work units](#work-units)."]

    L += ["", "## What is owed", ""]
    L += table(["category", "what it is", "open", "in course", "waived"],
               [[f"`{cat}`", cats[cat], n["open"], n["in_course"], n["waived"]] for cat, n in c["by_category"].items()])

    L += ["", "## What a pass proves: the tiers", "",
          "A story passes on an executor, or it does not. What the pass is worth depends on what answered:", ""]
    L += [f"- **{k}**: {v}" for k, v in ledger["kinds"].items()]
    L += ["", "`synthetic` is what every story uses for its input (the test mnemonic, the PIN 1234, regtest) and is not owed. "
          "The key fixture (`generate` in the journal: the words of the new-mnemonic screen are the test vector's) is a test "
          "input too, and is not counted as a stand-in here.", "",
          "The journal of the stand-ins is the crate's replay of the Rust model with the recorded answers: it says "
          "of every story what its pass went through where those answers are given. A story that has a `response` expectation "
          "on a command it asks through a stand-in compares what the executor answered with what the legacy answered: on the "
          "spec model of the gate that is a recorded answer against itself; on the loopback of the gate, which runs the real "
          "wallet, and at tiers B, C and D it is the computed answer against the legacy's. A story with a "
          "placeholder and no such expectation proves the screens and nothing of the value. A `response_psbt_sigs_like` expectation "
          "compares the partial signatures of a signed PSBT; when the answer is the placeholder `SIGNED-PSBT-PLACEHOLDER` the "
          f"comparison is skipped with a warning (`{ledger['keywords_at']}`): where the executor answers the "
          "placeholder, nothing is compared of " + (", ".join(f"`{x}`" for x in by_signature) or "any story")
          + ". What a run compared is in what its record counted, under the runs.", ""]
    L += table(["tier", "name", "executors", "what a pass rests on", "command", "stories it vouches for"],
               [[k, v["name"], v["executors"], v["rests_on"], v["command"],
                 ", ".join(f"{n} {s}" for s, n in v["stories"].items()) + f" ({v['run']})"] for k, v in t.items()])
    L += ["", f"Tier A is read from `{PORT_MAP}`: a story proves a row only when it passed on the three executors of the gate "
          f"that wrote it (the run of {ledger['gate_run']}). Tiers B, C and D are the runs of this page. A run is made on the commit "
          "a record of its image names, where the run names such a record; else on the commit the note names for it, which is the "
          "note's word and is not checked here. A run vouches for that commit, and for what came after only as far as the sources "
          "did not change.", ""]
    for im in ledger.get("images", []):
        L += [f"The image of tier C: `{im['crate']}` at `{im['commit'][:7]}`, features {', '.join(im['features'] or []) or 'none'}, "
              f"target `{im['target']}`, builds at fixed paths to {im['bytes']:,} bytes, crc32 `{im['crc32']}`, sha256 "
              f"`{im['sha256'][:16]}` (built {im['built']}, {im['seconds']} s): `{im['record']}`.", ""]
    for jr in ledger.get("journey_runs", []):
        L += [f"The journeys of the board tools on `{jr['commit']}`: {jr['passed']} of {jr['total']} pass, {jr['checks']} checks"
              + (f"; not passed: {', '.join(jr['not_passed'])}" if jr["not_passed"] else "")
              + f". The board said of itself: wallet {str(jr['wallet']).lower()}, crypto `{jr['crypto']}`, entropy `{jr['entropy']}`, renderer "
                f"`{jr['renderer']}`, `{jr['image_unit']}` of the image (`{jr['record']}`).", ""]

    L += ["## Journeys", "", "A journey is what a user does with the device, start to finish. What blocks one is an obligation "
          "of this ledger; when the last of them closes, the journey is one a user can finish. The journeys of the board tools "
          "(`rust/board/tools/journey.py`) prove the parts of one on the board: what they passed is the last column.", ""]
    def on_board(j) -> str:
        if not j.get("proven_by"):
            return "no journey of the board tools takes it"
        return "; ".join(f"{len(o['passed'])} of {len(o['of'])} named pass on `{o['commit']}`" + (f" (not: {', '.join(x for x in o['of'] if x not in o['passed'])})" if len(o["passed"]) < len(o["of"]) else "")
                         for o in j["on_board"]) or "no record of a run in the tree"
    L += table(["journey", "what the user does", "today", "blocked by", "proved on the board"],
               [[("the primary journey: " if j.get("primary") else "") + j["title"], j["goal"], j["today"],
                 ", ".join(f"`{x}`" for x in j["blocked_by"]) or "nothing", on_board(j)] for j in ledger["journeys"]])
    L += [f"- {j['id']}: " + "; ".join(j["evidence"]) for j in ledger["journeys"] if j["evidence"]]

    def who(r) -> str:
        return {"the story": "the story", "the story, a shape of it": "the story, a shape of it; the value elsewhere",
                "elsewhere": "elsewhere, an example of its kind", "nowhere": "**nowhere**"}.get(r["judged"], " ")

    def how_compared(how: OrderedDict) -> str:
        """The commands a story compares, each with how, when it is less than the value."""
        return ", ".join(f"`{c}`" + {"shape": " (a shape)", "signatures": " (the signatures)"}.get(h, "")
                         for c, h in how.items()) or "nothing"

    def compared_text(r: OrderedDict) -> str:
        return ", ".join([f"`{x}`" for x in r["own_answer_compared_by"]]
                         + [f"`{x}` (a shape only)" for x in r["own_answer_compared_by_shape"] if x not in r["own_answer_compared_by"]]) or "nothing"

    L += ["", "## Every story: what it rests on, and which tier vouches for it", "",
          "The columns A to D are the pass of the story at that tier (`-`: not proven at tier A, not run on it at B, C and D). The last two say what the pass rests on "
          "at its best tier, and, when a stand-in answered and the story does not compare the value, who judges that value.", ""]
    L += table(["story", "suite", "what its answers rest on in the gate", "what rests on a placeholder", "what it compares", "who judges the rest", "A", "B", "C", "D", "best evidence"],
               [[f"`{sid}`", r["suite"], stands_text(r["rests_on"]),
                 "; ".join(f"`{w or call}`" for k, call, w in r["cannot_see"]) or " ",
                 how_compared(r["compares_how"]), who(r),
                 *[MARK[r["tiers"][k]] for k in TIERS], r["kind"]] for sid, r in rows.items()])

    reached = [r for r in ledger["port_map_rows"].values() if r["port_map"] != "done" and r["kind"] != "no evidence"]
    def own_answer(r: OrderedDict, name: str) -> str:
        """What a row's own answer rests on; a row of the command table that no story asks of the wallet says so."""
        if r["own_answer_in_the_gate"]:
            return stands_text(r["own_answer_in_the_gate"])
        return "nothing: no story asks the wallet for it" if name.startswith("commands.") else "nothing of the wallet"

    unasked = sorted(name for name, r in ledger["port_map_rows"].items()
                     if r.get("asked_of_the_wallet") is False and name.startswith("commands.") and r["port_map"] == "done")
    unasked = (f" {len(unasked)} rows of the command table are `done` by stories that never ask the wallet for their answer "
               f"({', '.join(f'`{n}`' for n in unasked)}): their pass says the handler answers, not what the wallet computes."
               if unasked else "")
    L += ["", "## Every row of the port map: what its own answer rests on", "",
          f"{len(ledger['port_map_rows'])} rows, all of them. A row's own answer is the answer a stand-in of the journal gives for that "
          "row itself (`commands.fingerprint`, `states.wallet_address`, ...), not for a screen on the way to it. The four numbers "
          "are the stories that reach the row in the replay and pass at that tier. "
          f"{sum(1 for r in ledger['port_map_rows'].values() if r['port_map'] == 'done')} rows are `done` and "
          f"{sum(1 for r in ledger['port_map_rows'].values() if r['port_map'] != 'done')} are not: of those, "
          f"{len(reached)} are reached by a story that passes at tier B, C or D and wait for a gate run or for their element, and "
          f"{pc['no_evidence']} are reached by no story: no evidence." + unasked, ""]
    L += table(["row", "port map", "own answer in the gate", "computed at", "compared by", "A", "B", "C", "D", "best evidence"],
               [[f"`{name}`", r["port_map"], own_answer(r, name),
                 ", ".join(r["own_answer_computed_in"]) or " ", compared_text(r),
                 *[r["tiers"][k] for k in TIERS], r["kind"]] for name, r in ledger["port_map_rows"].items()])

    def with_the_real_wallet(e: OrderedDict) -> str:
        said = [f"refuses it: {e['refused_by_the_real_wallet']}"] if e.get("refused_by_the_real_wallet") else []
        said += [f"`{m['request'][:60]}` {m['verdict']} `{str(m['answer'])[:24]}` ({m['words']} words)"
                 for m in e.get("measured_with_the_real_wallet", [])]
        return "; ".join(said) or "not measured"

    L += ["", "## By category", ""]
    for cat in cats:
        es = by_cat[cat]
        n = c["by_category"][cat]
        L += [f"### {cats[cat]} ({n['open']} open, {n['in_course']} in course, {n['waived']} waived)", ""]
        claimed = ["", "In course: " + ("; ".join(f"`{e['id']}` {e['in_course']['who']} ({e['in_course']['issue']})" for e in es if e.get("in_course")) or "nothing.")]
        waived = [f"`{e['id']}`: {e['waiver']['reason']} (waived by {e['waiver']['who']})" for e in es if e.get("waiver")]
        if waived:
            claimed.append("Waived: " + "; ".join(waived) + ".")
        if cat == "invariant":
            L += ["The invariants and their proofs. A proof is a test function the tree has, at the line named; `none` is an obligation, "
                  "and a proof with something that stays is one in course.", ""]
            L += table(["invariant", "tier", "statement", "proof", "what there is today"],
                       [[f"`{i['id']}`", i["tier"], i["statement"], i["proof_where"] if i["proof_where"] != "none" else "**none**",
                         i.get("partial", "a test proves it")] for i in ledger["invariants"]])
            L += ["", "The sources of the invariants:", ""] + [f"- `{i['id']}`: " + "; ".join(i["sources"]) for i in ledger["invariants"]] + claimed
        elif cat == "capability":
            L += table(["id", "what", "today", "what it is for"],
                       [[f"`{e['id']}`", e["title"], e["today"], e["use"]] for e in es]) + claimed
            L += ["", "The sources: " + " ".join(f"`{e['id']}`: " + "; ".join(e["evidence"]) for e in es), ""]
        elif es:
            pick, heads = {
                "stand-in": (lambda e: [f"`{e['id']}`", e["why"],
                                        "; ".join(f"`{w or call}`" for k, call, w in e["cannot_see"]) or " ",
                                        "; ".join(OrderedDict.fromkeys(x for v in e["judged_elsewhere"].values() for x in v))
                                        or {"the story": " ", "nowhere": "**nowhere**"}.get(e["judged"], " "),
                                        said_of_stand_ins(e),
                                        e["judged"], e["kind_today"]],
                             ["id", "what it rests on", "what rests on a placeholder", "how its answer is compared", "judged elsewhere",
                              "who judges the value", "best evidence today"]),
                "host-command": (lambda e: [f"`{e['id']}`", e["title"], e["answer_in_the_gate"], with_the_real_wallet(e),
                                         e.get("needs_peripheral") or " ", "; ".join(e["sent_by_hand"]) or " "],
                                 ["id", "command", "answer in the gate", "with the real wallet", "needs",
                                  "sent by hand on the board (report 5)"]),
                "renderer": (lambda e: [f"`{e['id']}`", e["title"], e["evidence"][0], e["evidence"][1]], ["id", "what", "template", "the view model"]),
                "transition": (lambda e: [f"`{e['id']}`", e["title"], f"{e['ways']}" if e["ways"] > 1 else "1", e.get("needs_peripheral") or " ", e["evidence"][0]],
                               ["id", "transition", "ways", "needs", "where"]),
                "state": (lambda e: [f"`{e['id']}`", e["title"], e.get("needs_peripheral") or " ", e["evidence"][0]], ["id", "state", "needs", "where"]),
                "port-map-row": (lambda e: [f"`{e['id']}`", e["why"], e["evidence"][0]], ["id", "why", "where"]),
                "legacy-item": (lambda e: [f"`{e['id']}`", e["why"], f"the legacy's {e['legacy']}"], ["id", "what is open", "the legacy"]),
                "divergence": (lambda e: [f"`{e['id']}`", f"between {e['between'][0]} and {e['between'][1]}", e["title"], e["acceptance"], e["evidence"][0]],
                               ["id", "between", "finding or decision", "closes when", "evidence"]),
            }[cat]
            L += table(heads, [pick(e) for e in es])
            if cat == "stand-in":
                L += ["", "`how its answer is compared` is read at the step the journal names for each stand-in, by what that stand-in is. "
                      "A stand-in that is the answer the host is given is judged by the step's `response` (by value; at tiers B, C and D the "
                      "computed answer against the legacy's), `response_psbt_sigs_like` (by its signatures; skipped in the gate, where the "
                      "answer is the placeholder) or `response_regex` (by a shape only). A stand-in that is the text of a screen (`review`, "
                      "`show_message`) is judged by the step's `title` or `message` (by value) or `title_prefix` (by a shape only); one "
                      "that is both (`mnemonic_is_valid`, `check_wallet`) by the stronger of the two. `error: User cancelled` is the answer "
                      "of a flow the user left, and judges nothing. At a step that is no request of the host nothing judges a stand-in but "
                      "the text of a screen: no expectation of a story holds an address. Asked at "
                      "more than one step, a stand-in is judged as little as the step that judges it least, and what the step that judges it "
                      "most says is told beside. `who judges the value`: `the story` when every stand-in of the story is compared by value "
                      "or by its signatures; `the story, a shape of it` when what is compared is a shape, and the value is judged elsewhere; "
                      "`elsewhere` when the story leaves a stand-in unjudged and an example of the kind of value is judged by a test of the "
                      "tree, a line of the table of the board tools (`rust/board/tools/commands.py`, report 5), or a check of a journey "
                      "of the board tools that a record of a journey run in the tree says is true (`journey NAME on COMMIT`: the records are "
                      "named in the tiers, above). That judges the value, not what this story shows of it. **Nowhere** is a value "
                      "nothing judges; an empty cell is a story that compares all it went through."]
                # said only where a story rests on a line of the card: the page of a tree without
                # them (main before #136) is what it was, word for word
                if any(call in CARD_BY for e in es for _kind, call, _what in e["stands"]):
                    L += ["", "A stand-in that went to the card is compared by no step, whatever the step expects: no expectation of a story "
                          "holds a byte of it. `storage` (the card says what it is: the card of the memory, or no card) and `storage.write` "
                          "(a write the card of the memory took) are stand-ins; a write a filesystem took is genuine, and is never a line of "
                          "the journal. `saved`, the content of a file as the wallet answered it, is recorded where the answers are recorded. "
                          "What judges them is a test of the tree that reads a card, or a check of a journey, named per story in "
                          "`judged elsewhere` (#196). `genuine` in the table of the stories says that the real wallet computed its "
                          "answers at a tier: it says nothing of the card. No run on record says whether it had one, and on the "
                          "simulator with the real wallet the write is the card of the memory's still."]
            if cat == "host-command":
                L += ["", "`answer in the gate` is what the model of the gate answers: the recorded example of the spec, or `success` "
                      "by the rule of the table (rust/model/src/crypto.rs). `with the real wallet` is its refusal of a command not in "
                      "this build, and what a probe measured. The last column is the run of the host's table on the board (report 5): "
                      "sent by hand once, judged by the host; the gate never sends it again."]
            if cat == "transition":
                L += ["", "`ways` is how many transitions share the key (from, do, arg): they differ by their guards, and the "
                      "replay says which key a story fired, not which way it took."]
            L += claimed
        if cat == "divergence":
            closed = [d for d in ledger["divergences"] if d["status"] == "closed"]
            if closed:
                L += ["", "Closed, while the registry still carries them (the registry is the research's to clean):", ""]
                L += table(["id", "what", "closed because"], [[f"`DIV.{d['id']}`", d["what"], d["closes_when"]] for d in closed])

    L += ["", "## The runs", "",
          "A run counts for a tier when its record is in the tree and its commit was on `main` when it was made (the note says it was). "
          "The latest run of a tier is the one of the latest date. What it judged is "
          "read from the record: the `by_test` of a Robot run, or the summary line of a log of `tools/run_stories.py`. A run whose "
          "record is prose is read from the note and cites its lines. What a run skipped is said with why; what it failed is said.", ""]
    def said(r) -> str:
        return (f"{len(r['passed'])} pass" + (f", {len(r['skipped'])} skipped" if r["skipped"] else "")
                + (f", {len(r['failed'])} FAILED" if r["failed"] else "")
                + (f", {len(r['missing'])} of its suites not in the record" if r["missing"] else ""))
    L += table(["id", "tier", "wallet", "commit", "date", "executor", "suites", "stories", "outcomes read from", "record"],
               [[f"`{r['id']}`", r["tier"], r["wallet"], f"`{r['commit']}` ({r['commit_said_by']})", r["date"], r["executor"],
                 ", ".join(r["suites"]), said(r),
                 r["read_from"] + (" (" + "; ".join(r["says"]) + ")" if r.get("says") else ""), r["record"]] for r in ledger["runs"]])
    for r in ledger["runs"]:
        tail = []
        if r.get("on_main"):
            tail.append(f"was made on {r['on_main']}")
        if r["skipped"]:
            tail.append("skipped: " + "; ".join(f"`{k}` ({v})" for k, v in r["skipped"].items()))
        compared = [(name, c["psbt_signatures_match"], c.get("psbt_comparison_skipped", 0))
                    for counters in r.get("counters", []) for name, c in (counters or {}).items() if "psbt_signatures_match" in c]
        if compared:
            tail.append("a signed PSBT compared with the legacy's vector: " + "; ".join(f"`{n}` {m}, skipped {k}" for n, m, k in compared))
        if tail:
            L.append(f"- `{r['id']}` " + "; ".join(tail) + ".")

    tr, st, hc = b["transitions"], b["states"], b["host_commands"]
    L += ["", "## Beside `tools/status.py`", "",
          "`tools/status.py` prints what `tools/coverage.py` counts of the same replay. The two counts differ in three places; "
          "both are right by their own rule, and the difference is named here.", ""]
    L += table(["what", "`tools/status.py` says", "this page says", "why they differ"], [
        ["transitions", f"{tr['status_fired']} of {tr['total']} fired, {tr['peripheral']} need hardware fixtures",
         f"{tr['ledger_never']} keys never fired",
         f"{tr['total']} transitions share {tr['keys']} keys (from, do, arg): {tr['keys']} - {tr['status_fired']} = {tr['ledger_never']}. "
         f"{tr['never_and_peripheral']} of the {tr['peripheral']} keys that need a peripheral were never fired"],
        ["states", f"{st['status']} of {st['total']} seen, {st['hardware_only']} hardware-only",
         f"{st['ledger']} reached, {st['never']} never",
         "`coverage.py` takes, for a key a story fired, the last of its ways; this page takes the transition each story fired. "
         + ("Counted there, entered by no fired transition: " + ", ".join(f"`{x}`" for x in st["only_status"]) + ". " if st["only_status"] else "")
         + ("Entered by a fired transition, not counted there: " + ", ".join(f"`{x}`" for x in st["only_ledger"]) + "." if st["only_ledger"] else "")],
        ["host commands", f"{hc['status']} of {hc['total']} exercised",
         f"{hc['ledger']} sent, {hc['total'] - hc['ledger']} never sent",
         ("`coverage.py` knows a command by its id; a story asks " + ", ".join(f"`{c}` as `{p}`" for c, p in hc["by_prefix"].items())
          + ", the `prefix` of its row in `spec/flows/host.json`, so " + ("it is" if len(hc["by_prefix"]) == 1 else "they are")
          + " sent here and not exercised there") if hc["by_prefix"] else "the same rule"],
        ["port map", ", ".join(f"{n} {k}" for k, n in b["port_map"].items()),
         f"{c['by_category']['port-map-row']['total']} rows owed",
         "the rows that are not `done` are the obligations `PORT.*`; what each `done` row rests on is in its table above"],
    ])

    sim = ledger.get("simulator")
    if sim and sim["probes"]:
        L += ["", "## The simulator with the real wallet: how it is started, and what it answers", "",
              "Measured, not read (`probe_simulator.py` in the directory of the experiment): the binary of the simulator of that day "
              "was started the way the harness started it, the device gets the PIN of the stories and a key recovered from the words "
              "of a public vector, and the host "
              "asks its requests. `ok` and `FAILS` are the host's own judgement, by a derivation of its own (`hashlib`, `hmac` and the "
              "arithmetic of secp256k1 in pure Python): neither the Rust wallet nor the table of the recorded answers. `not judged` is "
              "written as the device said it. The words are public vectors: nobody's key.", ""]
        by_words: dict[int, list] = OrderedDict()
        for p in sim["probes"]:
            by_words.setdefault(p["words"], []).append(p)
        for words, ps in by_words.items():
            names = list(OrderedDict((n, None) for p in ps for n in p["answers"]))
            L += [f"### {words} words", ""]
            L += table(["request"] + [p["name"] for p in ps],
                       [[probe_request(ps[0]["answers"][n], n)] + [probe_cell(p["answers"][n]) for p in ps] for n in names])
            L.append("")
        for m in sim["measured"].values():
            L.append(f"- {m['name']}, {m['words']} words: {m['agrees']} of {m['agrees'] + len(m['fails'])} requests the host can judge agree"
                     + (f"; FAILS: {', '.join(f'`{x}`' for x in m['fails'])}" if m["fails"] else "")
                     + f"; binary sha256 `{str(m['binary_sha256'])[:16]}`.")
        for words, b in sim["builds"].items():
            if b["real"] and b["same_binary"]:
                sha, changed, asked = b["binary_sha256"], len(b["changed_by_the_variable"]), b["asked_together"]
                L.append(f"- For {words} words, `{b['same_binary']}` and `{b['real']}` are one binary, sha256 `{sha}`. "
                         f"`SPECTER_WALLET=real` in the environment of the run changes the answer of {changed} of {asked} requests "
                         f"({SLINT_SIMULATOR_COMMAND}).")
            elif b["real"]:
                L.append(f"- For {words} words, no probe ran the binary of `{b['real']}` without `SPECTER_WALLET=real`: what the "
                         "variable alone changes is not measured.")
            if b["same_binary"] and b["without_the_feature"]:
                n = len(b["feature_alone_changes"])
                L.append(f"- For {words} words, the build `{b['without_the_feature']}` and the build `{b['same_binary']}` "
                         + ("answer the same on every request the two were asked: the feature `wallet` alone changes nothing the host "
                            "is answered." if not n else f"answer differently on {n} requests: {', '.join(b['feature_alone_changes'])}."))
        judged_real = [m for m in sim["measured"].values() if m["wallet"] == "real" and m["not_judged"]]
        L += ["", "What this says. Until 2026-12-13 the gate built its simulator without the feature `wallet`; it answered "
              "with the recorded table, and a pass of its leg `rust_sim` rested on that. The gate runs that leg no more: its "
              "executors are the spec model, the legacy simulator and the loopback. The probes above were answered by that "
              "simulator, the Slint window of `rust/sim`, and the run recorded at tier B passed on its binary built with `wallet` "
              "and on `SPECTER_WALLET=real` in the environment of the run; the crate is deleted (D16). The simulator with the real "
              "wallet since then is the loopback (`rust/board/tools/loopback_shadow.py`)."
              + (" Not judged by the probe, as the device said them: "
                 + "; ".join(f"{m['words']} words: {', '.join(f'`{x}`' for x in m['not_judged'])}" for m in judged_real)
                 + ". The signature of a PSBT the stories judge (`psbt_signatures_match`, in the Robot suite of tier B); of the "
                   "other kinds, where each is judged is the column `who judges the value` of the category `stand-in`." if judged_real else ""),
              ""]

    L += ["", "## Work units", ""]
    L += table(["#", "work unit", "closes", "claimed", "acceptance", "tier"],
               [[u["n"], u["title"], len(u["closes"]), u["claimed"], u["acceptance"], u["tier"]] for u in units])
    L += ["", "The obligations each unit closes:", ""] + \
         [f"- **{u['n']}.** " + ", ".join(f"`{x}`" for x in u["closes"][:14]) + (f" and {len(u['closes']) - 14} more" if len(u["closes"]) > 14 else "") for u in units]
    return "\n".join(L) + "\n"


def probe_cell(a: OrderedDict) -> str:
    """One answer of a probe as a table cell: the verdict, and the start of what the device said."""
    if a.get("error"):
        return f"error `{a['error'][:40]}`"
    text = str(a.get("answer") or "")
    return f"{a['verdict']} `{text[:28]}`" + (" ..." if len(text) > 28 else "")


def probe_request(a: OrderedDict, name: str) -> str:
    """The request of a probe as a table cell: its first words."""
    text = str(a.get("request") or name)
    return f"`{text[:40]}`" + (" ..." if len(text) > 40 else "")


ABSOLUTE = re.compile(r"(?<![\w:/])/(?:[A-Za-z0-9_.+-]+/)+[A-Za-z0-9_.+-]+")   # `/a/b`: the path of some machine, this one or another


def texts(ledger: OrderedDict, root: Path = ROOT) -> dict[str, str]:
    """The two generated files. Neither names an absolute path: the path of one machine
    is no evidence in another."""
    out = {LEDGER: json.dumps(ledger, indent=1, ensure_ascii=False) + "\n", DOC: render(ledger)}
    for path, text in out.items():
        if str(root) in text:
            raise Refused(f"the generated {path} names the checkout it was made in ({root}): a path is cited as the tree names it")
        absolute = ABSOLUTE.search(text)
        if absolute:
            raise Refused(f"the generated {path} names an absolute path ({absolute.group(0)}): a path is cited as the tree names it")
    return out


def owed(ledger_or_ids) -> set[str]:
    if isinstance(ledger_or_ids, (set, frozenset)):
        return set(ledger_or_ids)
    return {e["id"] for e in ledger_or_ids["obligations"] if e["status"] != "waived"}


def summary(ledger: OrderedDict, added: list, closed: list) -> str:
    c, pc = ledger["counts"], ledger["counts"]["port_map"]
    L = [f"obligations: {c['not_waived']} owed ({c['open']} open, {c['in_course']} in course), {c['waived']} waived; {len(ledger['backlog'])} work units"]
    for cat, n in c["by_category"].items():
        L.append(f"  {ledger['categories'][cat]}: {n['open'] + n['in_course']}" + (f" ({n['in_course']} in course)" if n["in_course"] else "")
                 + (f", {n['waived']} waived" if n["waived"] else ""))
    L.append("tiers on record, the stories each vouches for:")
    for k, v in ledger["tiers"].items():
        L.append(f"  {k} {v['name']}: " + ", ".join(f"{n} {s}" for s, n in v["stories"].items()) + f" ({v['run']})")
    s, b = c["stories"], ledger["beside"]
    L.append(f"stories: {s['on_a_stand_in']} pass at tier A on a stand-in ({s['in_the_gate']} in the gate, {s['in_the_nightly']} in the "
             f"nightly suite; {s['blind']} blind, {s['comparing']} comparing the answer, "
             f"{s['comparing_a_shape']} a shape of it, "
             f"{s['judged_elsewhere']} judged elsewhere, {s['judged_nowhere']} nowhere)")
    L.append(f"port map: {pc['rows']} rows, {pc['done']} done, {pc['done_on_a_stand_in']} done on a stand-in, {pc['no_evidence']} no evidence")
    L.append("beside tools/status.py: "
             f"transitions {b['transitions']['status_fired']} fired of {b['transitions']['total']} there, "
             f"{b['transitions']['ledger_never']} never fired here; "
             f"states {b['states']['status']} seen there, {b['states']['ledger']} reached here; "
             f"host commands {b['host_commands']['status']} exercised there, {b['host_commands']['ledger']} sent here"
             + (f" ({', '.join(f'{c} as {p}' for c, p in b['host_commands']['by_prefix'].items())}, by the prefix of its row)"
                if b["host_commands"]["by_prefix"] else ""))
    units = ledger["backlog"]
    L.append(f"work units: {len(units)}; the first: " + "; ".join(f"{u['n']}. {u['title'][:80]}" for u in units[:3]) + " ...")
    if added or closed:
        L.append(f"against the committed ledger: {len(added)} added, {len(closed)} closed")
        L += [f"  + {i}" for i in added] + [f"  - {i}" for i in closed]
    return "\n".join(L)


def navigation(ledger: OrderedDict, root: Path = ROOT) -> OrderedDict:
    """Where every citation of every obligation is today: path, line and end, by the
    resolver. Derived data for humans and agents that want to click: build/, never
    committed, regenerated whenever it is asked for. A citation that does not resolve
    is said so - the page and the JSON it came from are the truth, not this."""
    symbols = symbols_of(root)
    out = OrderedDict()
    for e in ledger["obligations"]:
        rows = []
        for c in e.get("evidence", []):
            # a record of a run (`path (tier B, ...)`) or a frozen file:line needs no
            # resolving - it already says where it is
            if not is_citation(c):
                continue
            said = resolve_citation(c, root, symbols)
            # a string of several proofs (`; `-joined) is one row each: each has its own place
            for part in said["parts"] or [said]:
                rows.append(OrderedDict(citation=part["citation"], status=part["status"],
                                        location=OrderedDict(part["location"]), detail=part["detail"]))
        if rows:
            out[e["id"]] = rows
    return OrderedDict(schema="navigation/1", obligations=out)


NAVIGATION = "build/navigation.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The obligations ledger (generated status, never a hand-written status).")
    ap.add_argument("--write", action="store_true", help="write port/obligations.json and docs/coordination/OBLIGATIONS.md")
    ap.add_argument("--check", action="store_true", help="exit 1 when the committed ledger is not what the tree gives")
    ap.add_argument("--list", nargs="*", metavar="CATEGORY", help="what is owed, one line each, by category")
    ap.add_argument("--accept-additions", action="store_true", help="let --write write a ledger that owes more than the committed one")
    ap.add_argument("--journal", action="store_true",
                    help="record the journal of the stand-ins again (the crate's replay of the stories), then do what --write or --check says")
    ap.add_argument("--locations", action="store_true",
                    help=f"write {NAVIGATION}: where every citation of every obligation is today (derived, not committed)")
    ap.add_argument("--root", type=Path, default=ROOT, help="another tree (the tests)")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.journal:
            path = root / load(root / NOTES)["journal"]
            path.write_text(record_journal(root), encoding="utf-8")
            print(f"wrote {path.relative_to(root)}")
        ledger = build(root)
        written = texts(ledger, root)
    except Refused as e:
        print(f"obligations: refused: {e}", file=sys.stderr)
        return 2
    old: set[str] = set()
    if (root / LEDGER).is_file():
        old = owed(json.loads((root / LEDGER).read_text(encoding="utf-8")))
    new = owed(ledger)
    added, closed = sorted(new - old), sorted(old - new)
    if args.locations:
        nav = root / NAVIGATION
        nav.parent.mkdir(parents=True, exist_ok=True)
        nav.write_text(json.dumps(navigation(ledger, root), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {nav.relative_to(root)}")
    if args.write:
        if old and added and not args.accept_additions:
            print(f"obligations: refused: {len(added)} added for {len(closed)} closed: nothing is added without "
                  "--accept-additions, whatever was closed.", file=sys.stderr)
            print("\n".join("  + " + i for i in added), file=sys.stderr)
            return 1
        for path, text in written.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text, encoding="utf-8")
        print(f"wrote {LEDGER} and {DOC}")
    if args.check:
        stale = [p for p, text in written.items()
                 if not (root / p).is_file() or (root / p).read_text(encoding="utf-8") != text]
        if stale:
            print(f"obligations: not what the tree gives: {', '.join(stale)} (tools/obligations.py --write)", file=sys.stderr)
            return 1
        print(f"obligations: {LEDGER} and {DOC} are what the tree gives")
    if args.list is not None:
        if [x for x in args.list if x not in CATEGORIES]:
            print("obligations: categories are " + ", ".join(CATEGORIES), file=sys.stderr)
            return 2
        for e in sorted((e for e in ledger["obligations"] if e["status"] != "waived" and (not args.list or e["category"] in args.list)),
                        key=lambda e: e["id"]):
            print(f"{e['id']}\t{e['status']}\t{e['title']}")
        return 0
    if not args.check:
        print(summary(ledger, added, closed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
