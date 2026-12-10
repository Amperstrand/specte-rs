#!/usr/bin/env python3
"""The obligations ledger (generated status, never a hand-written status).

  .venv/bin/python tools/obligations.py                 # what is owed, and the work units the ledger gives
  .venv/bin/python tools/obligations.py --write         # write port/obligations.json and docs/coordination/OBLIGATIONS.md
  .venv/bin/python tools/obligations.py --check         # exit 1 when the committed ledger is not what the tree gives
  .venv/bin/python tools/obligations.py --list [CATEGORY ...]   # what is owed, one line each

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

What a pass proves is read through four tiers (A: the characterization gate, on recorded
answers; B: the simulator with the real wallet; C: the firmware compiled and the device crate
on the host; D: the board), for every story and every port-map row, from the runs the tree has
a record of.

The count only goes down. `--write` refuses a ledger that owes more than the committed one
unless `--accept-additions` is given, and says what was added and what was closed; `--check`
exits 1 when the committed ledger is not what the tree gives.

What no generator can know is hand-written in port/ledger.json: the invariants and their
proofs, the divergences, the runs, the journeys, and a note per obligation (a claim in course,
a waiver). The tree is asked before a note is believed: a proof is a test function the file
has, a divergence is an entry the registry still carries, a run is a record in the tree. A
waiver without a reason and who gave it is refused; so is a note on an obligation the tree no
longer gives (it is stale), and a note that says `done` of an obligation the tree still gives.
"""

from __future__ import annotations

import argparse
import json
import re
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

# How a story or a row gets its answers, in the words of the owner. The last is not a kind of
# answer: it says that no run says anything.
KINDS = OrderedDict([
    ("synthetic", "a predictable synthetic test input (the test mnemonic, the PIN 1234, regtest): not a problem in itself"),
    ("recorded", "a recorded fixture: the legacy's own answer, copied, where a computation would be"),
    ("placeholder", "a placeholder: nothing computed (a made-up shape, or a rule of the tables in place of the request)"),
    ("genuine", "a genuine computation of the real wallet (rust/crypto), in a run of tier B, C or D"),
    ("navigation", "nothing of the wallet is asked: screens and navigation only"),
    ("unsupported", "functionality the port does not have"),
    ("no evidence", "no run on main says anything about it"),
])
JOURNAL_KINDS = {"recorded": "recorded", "placeholder": "placeholder", "shaped": "placeholder", "rule": "placeholder"}
KEY_FIXTURE = "generate"  # the words of the new-mnemonic screen are the test vector's: a test input

CATEGORIES = OrderedDict([
    ("invariant", dict(
        label="a security invariant without a test",
        executors=["rust_sim+wallet", "loopback", "board"],
        acceptance="the test that would prove the invariant is in the tree, passes, and fails when the property is broken",
        verification="the tier the invariant names")),
    ("capability", dict(
        label="a capability the board does not report having",
        executors=["board"],
        acceptance="`!status` or `!identity` of the firmware reports it present, and a story or a journey that needs it passes on the board",
        verification="D (C for the first half: the loopback says it is there and a story passes)")),
    ("stand-in", dict(
        label="a story whose pass rests on a stand-in",
        executors=["rust_sim+wallet", "loopback", "board"],
        acceptance="the story passes with the real wallet at tier B, C and D, and what it cannot see today is judged where it can be seen (the story compares it, or a journey or a table of the board tools does)",
        verification="B, then C, then D")),
    ("host-command", dict(
        label="a host command no story sends",
        executors=["spec", "rust_sim", "legacy_sim", "rust_sim+wallet"],
        acceptance="a story sends the command and judges its answer and its panel",
        verification="A for the shape of the answer and the panel, B for the value")),
    ("renderer", dict(
        label="an interaction or a row the view model does not have",
        executors=["rust_sim", "board"],
        acceptance="the row is in the view model and a pixel or story assertion sees it, or the input is driven by a transition a story fires",
        verification="A for the view model and the pixels of the Slint window, D for the panel")),
    ("transition", dict(
        label="a transition of the spec no story fires",
        executors=["spec", "rust_sim", "legacy_sim", "board"],
        acceptance="a story fires the transition and judges the screen it leads to",
        verification="A; D too when the transition needs a peripheral")),
    ("state", dict(
        label="a state of the spec no story reaches",
        executors=["spec", "rust_sim", "legacy_sim", "board"],
        acceptance="a story reaches the state and judges what it shows",
        verification="A; D too when the state needs a peripheral")),
    ("port-map-row", dict(
        label="a row of the port map no story proves",
        executors=["spec", "rust_sim", "legacy_sim"],
        acceptance="port/map.json names a story in the row's `tests`: one that passed on the three executors of the gate",
        verification="A")),
    ("legacy-item", dict(
        label="an item of the legacy map stubbed, specified or missing",
        executors=["spec", "rust_sim", "legacy_sim"],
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
               executors="the spec model, rust_sim (the recorded answers), legacy_sim",
               command="tools/gate.sh",
               rests_on="recorded expectations and recorded answers: a pass says the port behaves as the legacy did, not that it computes")),
    ("B", dict(name="the simulator with the real wallet",
               executors="rust_sim built with the feature `wallet`, SPECTER_WALLET=real",
               command="cargo build -p specte-sim --features wallet; SPECTER_RUST_SIM=<binary> SPECTER_WALLET=real tools/netns-exec .venv/bin/robot --pythonpath python --variable SPECTER_TARGET:rust_sim tests/robot/generated",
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
              "mnemonic_is_valid": "commands.backup", "phrase": "states.mnemonic_export"}
DRAWN_ROLES = {"title", "note", "message", "progress"}  # rust/model/src/lib.rs, the `("label", role)` arm


class Refused(Exception):
    """What the hand-written half says and the tree contradicts, or what is not allowed."""


# --------------------------------------------------------------------------- the tree

def load(path: Path):
    if not path.is_file():
        raise Refused(f"{path} is not in the tree")
    return json.loads(path.read_text(encoding="utf-8"))


def quoted(text) -> str:
    return json.dumps(text, ensure_ascii=False)


def find_line(path: Path, needle: str, start: int = 1) -> int:
    """The first line of a text file, from `start` on, that holds `needle` (1-based)."""
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if i >= start and needle in line:
            return i
    raise Refused(f"{path}: no line holds {needle!r}")


def test_line(path: Path, test: str) -> int:
    """The line of `fn <test>` in a Rust file, where a `#[test]` stands above it."""
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if re.search(r"\bfn %s\(" % re.escape(test), line):
            if "#[test]" in "\n".join(lines[max(0, i - 6):i]):
                return i + 1
            raise Refused(f"{path}:{i + 1}: `{test}` is there, but no #[test] stands above it")
    raise Refused(f"{path}: no test function `{test}`")


def cite(root: Path, ref) -> str:
    """A reference of port/ledger.json as the ledger cites it: a file and a line, checked."""
    if isinstance(ref, str):
        return ref
    path = root / ref["file"]
    if not path.is_file():
        raise Refused(f"{NOTES} cites {ref['file']}, which is not in the tree")
    if "test" in ref:
        return f"{ref['file']}:{test_line(path, ref['test'])} (`{ref['test']}`)"
    if "find" in ref:
        return f"{ref['file']}:{find_line(path, ref['find'])}"
    return ref["file"]


def slug(text, part: bool = False) -> str:
    """A name as it goes into an id: its letters, digits, `_` and `.` stay, anything else becomes
    `-`. A part of a compound id loses its dots too (`part`)."""
    if text is None:
        return "none"
    return re.sub(r"[^A-Za-z0-9_.]+" if not part else r"[^A-Za-z0-9_]+", "-", str(text)).strip("-._") or "none"


def read_journal(path: Path) -> dict[str, set]:
    """The journal of the stand-ins: a story, and the (kind, call, what) it passed through."""
    out: dict[str, set] = {}
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        cols = line.split("\t")
        if not line or cols[0] == "story":
            continue
        if len(cols) != 5:
            raise Refused(f"{path}:{i}: a line of the journal has five columns")
        out.setdefault(cols[0], set()).add(tuple(cols[2:]))
    return out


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


ALIAS = {"bip39:": "backup"}  # the backup app of the legacy answers `bip39:` and a phrase: the spec's command `backup`


def asked(story: dict, compared: bool = False) -> set[str]:
    """The host commands a story sends (only those whose answer it compares, when asked so):
    the first word of the request, which is the prefix of the command in the spec's table."""
    out = set()
    for step in story["steps"]:
        if step.get("action") == "host" and (not compared or any(k.startswith("response") for k in (step.get("expect") or {}))):
            out.add(ALIAS.get(step["request"].split(" ")[0].split("&")[0], step["request"].split(" ")[0].split("&")[0]))
    return out


def sent_commands(story: dict) -> set[str]:
    return asked(story)


def compared_commands(story: dict) -> list[str]:
    return sorted(asked(story, compared=True))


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
    if not hardware_transition(t, {}):
        return None
    return peripheral(" ".join(str(t.get(k) or "") for k in ("from", "to", "push", "pipeline")))


def transition_line(path: Path, t: dict) -> int:
    """The line a transition of a flow file starts on: the block of its `from` that has its
    `do`, its `arg` and its `when` (two ways of one key differ by their guards)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if '"from": ' in line]
    for n, i in enumerate(starts):
        block = "\n".join(lines[i:starts[n + 1] if n + 1 < len(starts) else len(lines)])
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


def command_table(path: Path) -> dict[str, list[str]]:
    """The table a run of rust/board/tools/commands.py wrote: where each command was sent, and
    how the host judged it (a hand-run table: no story sends these again)."""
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
        out.setdefault({"bip39": "backup"}.get(cmd, cmd), []).append(f"{path}:{i} ({cols[5]})")
    return out


def row_line(root: Path, table: str, rid: str) -> str:
    """The line of a row of port/map.json: searched from its table on (ids repeat across tables)."""
    return str(find_line(root / PORT_MAP, quoted(rid) + ": {", find_line(root / PORT_MAP, quoted(table) + ": {")))


def family(name: str) -> str:
    """The first word of a name of the spec: the screen family a state or a transition is of."""
    return name.split(".")[0].split("_")[0]


def asked_by(stand: tuple) -> set[str]:
    """The host commands whose answer a stand-in of the journal stands for."""
    kind, call, what = stand
    words = {"answer": {what}, "sign": {"sign"}, "review": {"sign"}, "sign_message": {"signmessage"}, "show_message": {"signmessage"},
             "check_wallet": {"addwallet"}, "mnemonic_is_valid": {"backup", "import_mnemonic"}, "phrase": {"backup"},
             "wallet_address": {"showaddr", "verify_address"}}
    return words.get(call, set())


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
    fired, seen = replay_stories(spec)
    fired_keys = set().union(*fired.values()) if fired else set()
    seen_states = set().union(*seen.values()) if seen else set()
    by_key: dict[tuple, list] = OrderedDict()
    for t in transitions:
        by_key.setdefault(key(t), []).append(t)

    # ---- the runs: what a tier says of a story, from a record the tree has
    runs = []
    for run in notes["runs"]:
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
        said = run["stories"]
        for sid in list(said.get("skipped", {})) + list(said.get("failed", {})):
            if sid not in stories:
                raise Refused(f"run {run['id']!r}: unknown story {sid!r}")
        outcome = {}
        for sid in (s for s in stories if suites[s] in run["suites"]):
            if sid in said.get("failed", {}):
                outcome[sid] = "failed"
            elif sid in said.get("skipped", {}):
                outcome[sid] = "skipped"
            elif said["passed"] == "all" or sid in said["passed"]:
                outcome[sid] = "pass"
        runs.append(dict(run, outcome=outcome))
    proven = {t for table in ("states", "menus", "commands") for e in port[table].values() for t in e.get("tests", [])}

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
        compares = compared_commands(story)
        judged = [s for s in rests if asked_by(s) & set(compares)]
        if "pass" not in tiers.values():
            kind = "no evidence"
        elif not rests:
            kind = "navigation"
        elif any(tiers[k] == "pass" for k in "BCD"):
            kind = "genuine"
        else:
            kind = "placeholder" if cannot_see else "recorded"
        story_file = root / "spec" / "stories" / story["file"]
        story_rows[sid] = OrderedDict(
            suite=suites[sid], kind=kind, tiers=tiers, rests_on=[list(s) for s in rests],
            key_fixture=any(s[1] == KEY_FIXTURE for s in stands),
            cannot_see=[list(s) for s in cannot_see], compares=compares, compares_value=[list(s) for s in judged],
            skipped_for={run["tier"]: run["stories"]["skipped"][sid] for run in vouched if run["outcome"][sid] == "skipped"},
            evidence=[f"spec/stories/{story['file']}:{find_line(story_file, quoted(sid))}"]
            + [f"{run['record']} (tier {run['tier']}, {run['commit']}: {run['executor']})" for run in vouched],
        )

    out: list[OrderedDict] = []

    # ---- invariants: the proof is a test function the tree has, or `none`
    invariants = []
    for inv in notes["invariants"]:
        proofs = inv["proof"] if isinstance(inv["proof"], list) else [inv["proof"]]
        proof = "none" if proofs == ["none"] else "; ".join(cite(root, p) for p in proofs)
        sources = [cite(root, r) for r in inv["source"]]
        invariants.append(OrderedDict(inv, proof_where=proof, sources=sources))
        if proof == "none":
            out.append(entry("invariant", inv["id"], inv["statement"], tier=inv["tier"], executors=inv["executors"],
                             evidence=sources, partial=inv.get("partial", "nothing tests it today")))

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
            evidence.append(f"{FIRMWARE}:{find_line(root / FIRMWARE, f'fn {fn}(&mut self) -> J')} (`!{fn}`: {named})")
        out.append(entry("capability", cap_of[cid], title, tier="D", evidence=evidence, fields=fields, use=use,
                         today="`!status` says it is not there" if "false" in said else "neither `!status` nor `!identity` says a thing of it"))
    cap_ids = {e["id"] for e in out if e["category"] == "capability"}

    def waits_on(need: str | None) -> list[str]:
        return [cap_of[need]] if need in cap_of and cap_of[need] in cap_ids else []

    # ---- stand-ins: a story whose pass rests on an answer nothing computed
    elsewhere = {k: [cite(root, r) for r in v] for k, v in notes.get("elsewhere", {}).items() if k != "$comment"}
    for sid, row in story_rows.items():
        if row["rests_on"]:
            out.append(entry("stand-in", f"STANDIN.{sid}", f"a story whose pass rests on a stand-in: {sid}",
                             evidence=row["evidence"], story=sid, stands=row["rests_on"], cannot_see=row["cannot_see"],
                             compares=row["compares"], compares_value=row["compares_value"],
                             judged_elsewhere=sorted({e for s in row["cannot_see"] for e in elsewhere.get(s[1], [])}),
                             kind_today=row["kind"],
                             why="in the gate " + "; ".join(f"`{w or c}` is a {JOURNAL_KINDS[k]}" for k, c, w in row["rests_on"])))
    # ---- host commands no story sends
    sent = set().union(*(sent_commands(s) for s in stories.values())) if stories else set()
    not_in_build = refused_commands((root / WALLET).read_text(encoding="utf-8"))
    by_hand = command_table(root / notes["command_table"])
    command_file = {c["id"]: f.name for f in sorted((root / "spec" / "flows").glob("*.json")) for c in load(f).get("commands", [])}
    for cmd in sorted(set(commands) - sent):
        c, need = commands[cmd], command_peripheral(cmd)
        cpath = root / "spec" / "flows" / command_file[cmd]
        at = f"spec/flows/{command_file[cmd]}:{find_line(cpath, quoted('id') + ': ' + quoted(cmd))}"
        evidence = [at] + ([f"{WALLET}:{find_line(root / WALLET, 'refused(' + quoted('not in this build') + ')')}"] if cmd in not_in_build else [])
        evidence += by_hand.get(cmd, [])
        out.append(entry("host-command", f"CMD.{slug(cmd)}", f"no story sends `{c.get('request', cmd)}`", evidence=evidence,
                         needs_peripheral=PERIPHERAL.get(need), waits_on=waits_on(need),
                         kind="unsupported" if cmd in not_in_build else "never sent", sent_by_hand=by_hand.get(cmd, []),
                         answer_in_the_gate="the real wallet refuses it: not in this build" if cmd in not_in_build else
                         "`success`, the rule of the table" if "response" not in (c.get("example") or {}) else "the example of the spec"))
    # ---- the renderer: a row never drawn, an input with nothing behind it
    switches = spec["theme"].get("layout", {}).get("switches", {})
    screens_path, view_model = root / "spec" / "screens.json", root / VIEW_MODEL
    plain_row = f"{VIEW_MODEL}:{find_line(view_model, 'let plain_row = ')}"
    for tpl, template in spec["screens"]["screens"].items():
        widgets = template.get("widgets", [])
        at = f"spec/screens.json:{find_line(screens_path, quoted(tpl) + ': {')}"
        for i, w in enumerate(widgets):
            nxt = widgets[i + 1] if i + 1 < len(widgets) else {}
            caption = nxt.get("type") == "sw" and switches.get(tpl, {}).get(nxt.get("role"), {}).get("label")
            if w.get("type") == "label" and w.get("role") not in DRAWN_ROLES and not caption:
                out.append(entry("renderer", f"UI.{tpl}.row.{slug(w.get('role'))}",
                                 f"a label row the view model never draws: `{tpl}`, role `{w.get('role')}`", evidence=[at, plain_row], kind="row"))
        of_template = {s for s, st in states.items() if st.get("screen") == tpl}
        for inp in template.get("inputs", []):
            do = "toggle" if inp.startswith("toggle ") else "scroll" if inp == "scroll" else None
            if do and not any(t["from"] in of_template and t.get("do") == do for t in transitions):
                out.append(entry("renderer", f"UI.{tpl}.input.{slug(inp)}", f"an input with no transition behind it: `{tpl}`, `{inp}`",
                                 evidence=[at, f"spec/screens.json:{find_line(screens_path, quoted(inp))}"], kind="input"))
    # ---- transitions and states no story reaches
    used: Counter = Counter()
    for k, ts in by_key.items():
        if k in fired_keys:
            continue
        need = next((transition_peripheral(t) for t in ts if transition_peripheral(t)), None)
        base = f"TRANS.{slug(k[0], True)}.{slug(k[1], True)}.{slug(k[2], True)}"
        used[base] += 1
        ways = list(dict.fromkeys(str(t.get("to") or t.get("push") or t.get("pipeline")) for t in ts))
        evidence = [f"spec/flows/{t['file']}:{transition_line(root / 'spec' / 'flows' / t['file'], t)}" for t in ts]
        out.append(entry("transition", base if used[base] == 1 else f"{base}-{used[base]}",
                         f"a transition no story fires: `{k[0]}` {k[1]} `{k[2] or ''}` -> {' | '.join(ways)}",
                         tier="A" if need is None else "A, D", needs_peripheral=PERIPHERAL.get(need), waits_on=waits_on(need),
                         evidence=evidence, ways=len(ts), why="no story takes this way"))
    for s in sorted(set(states) - seen_states):
        need = peripheral(s)
        spath = root / "spec" / "flows" / states[s]["file"]
        out.append(entry("state", f"STATE.{s}", f"a state no story reaches: `{s}`", tier="A" if need is None else "A, D",
                         needs_peripheral=PERIPHERAL.get(need), waits_on=waits_on(need),
                         evidence=[f"spec/flows/{states[s]['file']}:{find_line(spath, quoted(s) + ': {')}"]))
    # ---- the rows of the port map
    port_rows = OrderedDict()
    for table in ("states", "menus", "commands"):
        for rid, e in port[table].items():
            name = f"{table}.{rid}"
            status = row_status(e, set(stories))
            exercise = [s for s in e.get("exercised_by", []) if s in story_rows]
            passed = {k: [s for s in exercise if story_rows[s]["tiers"][k] == "pass"] for k in TIERS}
            kind = "no evidence"
            for k in "DCBA":
                resting = [s for s in passed[k] if story_rows[s]["rests_on"]]
                if not passed[k]:
                    continue
                kind = ("navigation" if not resting else "genuine" if k != "A"
                        else "placeholder" if any(story_rows[s]["cannot_see"] for s in resting) else "recorded")
                break
            own = sorted({tuple(x) for s in e.get("tests", []) for x in story_rows[s]["rests_on"]
                          if OWN_ANSWER.get(x[1], "").format(what=x[2]) == name})
            compared = [s for s in exercise if story_rows[s]["compares_value"]
                        and any(OWN_ANSWER.get(x[1], "").format(what=x[2]) == name for x in story_rows[s]["compares_value"])]
            computed = [k for k in "BCD" if any(OWN_ANSWER.get(x[1], "").format(what=x[2]) == name
                                                  for s in passed[k] for x in story_rows[s]["rests_on"])]
            evidence = [f"{PORT_MAP}:{row_line(root, table, rid)}"] + (story_rows[exercise[0]]["evidence"][1:] if exercise else [])
            port_rows[name] = OrderedDict(port_map=status, kind=kind, tiers=OrderedDict((k, len(v)) for k, v in passed.items()),
                                          own_answer_in_the_gate=[list(x) for x in own], own_answer_compared_by=compared,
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
            at = f"{LEGACY_MAP}:{find_line(legacy_path, quoted(item['id']))}"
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
        if div["registry"] and not any(div["registry"] in f for f in follow_up):
            raise Refused(f"divergence {div['id']!r}: the registry no longer carries {div['registry']!r}: say it is closed, or drop it")
        evidence = [cite(root, r) for r in div.get("evidence", [])]
        divergences.append(OrderedDict(div, evidence=evidence or [f"{REGISTRY}: {div['registry']}"]))
        if div["status"] == "open":
            out.append(entry("divergence", f"DIV.{div['id']}", div["what"], tier=div.get("tier", ""), evidence=divergences[-1]["evidence"],
                             acceptance=div["closes_when"], verification=div.get("verification", "as the entry says"),
                             executors=div.get("executors", []), kind=div.get("kind", "finding"), between=div["between"],
                             issue=div.get("issue", ""), about=div.get("about", []),
                             why=f"between {div['between'][0]} and {div['between'][1]}"))
    for f in follow_up:
        if f.startswith("EXP-") and not any(d["registry"] and d["registry"] in f for d in notes["divergences"]):
            raise Refused(f"a follow-up of the registry is in no divergence of {NOTES}: {f[:90]!r}")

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
    # ---- the journeys
    journeys = []
    for j in notes["journeys"]:
        for b in j["blocked_by"]:
            if b not in by_id or by_id[b]["status"] == "waived":
                raise Refused(f"journey {j['id']!r} is blocked by {b!r}, which is not owed: drop it from blocked_by")
        journeys.append(OrderedDict(j, evidence=[cite(root, r) for r in j.get("evidence", [])], blocked=[by_id[b]["title"] for b in j["blocked_by"]]))

    by_category = OrderedDict()
    for c in CATEGORIES:
        es = [e for e in out if e["category"] == c]
        by_category[c] = OrderedDict(total=len(es), open=sum(e["status"] == "open" for e in es),
                                     in_course=sum(e["status"] == "in course" for e in es),
                                     waived=sum(e["status"] == "waived" for e in es))
    owed = [e for e in out if e["status"] != "waived"]
    tier_count = OrderedDict((k, dict(sorted(Counter(r["tiers"][k] or "not run" for r in story_rows.values()).items()))) for k in TIERS)
    ledger = OrderedDict(
        counts=OrderedDict(not_waived=len(owed), open=sum(e["status"] == "open" for e in owed),
                           in_course=sum(e["status"] == "in course" for e in owed),
                           waived=sum(e["status"] == "waived" for e in out), by_category=by_category,
                           stories=OrderedDict(total=len(story_rows), on_a_stand_in=sum(bool(r["rests_on"]) for r in story_rows.values()),
                                               blind=sum(bool(r["cannot_see"]) for r in story_rows.values()),
                                               comparing=sum(bool(r["compares_value"]) for r in story_rows.values()))),
        kinds=KINDS, categories=OrderedDict((c, CATEGORIES[c]["label"]) for c in CATEGORIES),
        tiers=OrderedDict((k, OrderedDict(v, stories=tier_count[k],
                                          run=next((r["id"] for r in reversed(runs) if r["tier"] == k), f"the gate of {port['evidence']['gate_run']}" if k == "A" else "none recorded")))
                          for k, v in TIERS.items()),
        gate_run=port["evidence"]["gate_run"],
        backlog=build_units(out, journeys), journeys=journeys,
        runs=[OrderedDict((k, v) for k, v in r.items() if k != "outcome") for r in runs],
        obligations=out, stories=story_rows, port_map_rows=port_rows, invariants=invariants, divergences=divergences,
    )
    ledger.move_to_end("kinds", last=False)
    ledger.move_to_end("counts", last=False)
    ledger["$comment"] = ("Generated by tools/obligations.py --write from the tree and from port/ledger.json; never edited "
                          "by hand. One obligation is one thing the port owes. A status is `open`, `in course` (a lane "
                          "claimed it: who and where) or `waived` (a reason and who gave it); the tree says `done` by no "
                          "longer giving the obligation. The kinds of answer are in `kinds`, the tiers in `tiers`.")
    ledger.move_to_end("$comment", last=False)
    return ledger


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
            u = unit(f"the test of: {e['title']}", [e["id"]], e["partial"])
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
    group("stand-in", lambda e: tuple(sorted({s[1] for s in e["cannot_see"]})) or ("a recorded answer",),
          lambda k, es: f"{plural(len(es), 'story', 'stories')} that pass the gate on a placeholder for {', '.join('`' + x + '`' for x in k)}: make them see it, or say why the other evidence is enough"
          if k != ("a recorded answer",) else f"{plural(len(es), 'story', 'stories')} that pass the gate on a recorded answer only: make them compare it", taken)
    group("host-command", lambda e: (), lambda k, es: f"{plural(len(es), 'host command')} no story sends: a story for each, judging its answer and its panel", taken)
    group("renderer", lambda e: e["kind"],
          lambda k, es: f"the {len(es)} label rows the view model never draws: draw them, or take them out of the template" if k == "row"
          else f"the {len(es)} inputs with no transition behind them: a transition each, and a story that drives it", taken)
    group("transition", lambda e: (family(e["id"].split(".")[1]), bool(e.get("needs_peripheral"))),
          lambda k, es: f"stories for the {len(es)} transitions of `{k[0]}` no story fires" + (" (they need a peripheral)" if k[1] else ""), taken)
    group("state", lambda e: (family(e["id"].split(".")[1]), bool(e.get("needs_peripheral"))),
          lambda k, es: f"stories for the {len(es)} states of `{k[0]}` no story reaches" + (" (they need a peripheral)" if k[1] else ""), taken)
    group("port-map-row", lambda e: e["port_map"], lambda k, es: f"port/map.json: the {len(es)} rows that are `{k}`: a story in each row's `tests`", taken)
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


def render(ledger: OrderedDict) -> str:
    c, cats = ledger["counts"], ledger["categories"]
    sc = c["stories"]
    rows = ledger["stories"]
    by_cat = OrderedDict((cat, [e for e in ledger["obligations"] if e["category"] == cat]) for cat in cats)
    units = ledger["backlog"]
    L = ["# The obligations ledger", ""]
    L += ["Generated by `tools/obligations.py --write` from the tree and from `" + NOTES + "`; never edited by hand. An "
          "obligation is one thing the port owes: work that needs doing, a gap in the verification, or a decision to take. "
          "Each one is taken from what the tree says (the port map, the legacy map, the journal of the stand-ins, the spec, "
          "the firmware's source, the research registry), and what a pass proves is read through the tiers below.", ""]
    L += [f"**{c['not_waived']} obligations are owed** ({c['open']} open, {c['in_course']} in course); {c['waived']} waived. "
          f"They give {len(units)} work units.", ""]
    t = ledger["tiers"]
    L += ["Of the "
          f"{sc['total']} stories, {t['A']['stories'].get('pass', 0)} are proven in the gate (tier A) and "
          f"{t['B']['stories'].get('pass', 0)} pass with the real wallet on the simulator (tier B), "
          f"{t['C']['stories'].get('pass', 0)} on the device crate of the host (tier C) and "
          f"{t['D']['stories'].get('pass', 0)} on the board (tier D). "
          f"{sc['on_a_stand_in']} stories pass the gate through a stand-in beyond the key fixture, {sc['blind']} of them through "
          "a placeholder their expectations cannot see. "
          + (f"Of those {sc['on_a_stand_in']}, {sc['comparing']} compare the value with a `response` expectation, so a pass at tier B "
             "judges the computed answer against the legacy's; " if sc["on_a_stand_in"] else "")
          + (f"{sc['on_a_stand_in'] - sc['comparing']} compare nothing of it." if sc["on_a_stand_in"] else ""), ""]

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
          "The journal of the stand-ins is taken in the gate, where the simulator answers with the recorded answers: it says "
          "of every story what its pass went through. A story that has a `response` expectation on a command it asks through "
          "a stand-in compares what the simulator answered with what the legacy answered: in the gate that is a recorded "
          "answer against itself, and at tiers B, C and D it is the computed answer against the legacy's. A story with a "
          "placeholder and no such expectation proves the screens and nothing of the value.", ""]
    L += table(["tier", "name", "executors", "what a pass rests on", "command", "stories it vouches for"],
               [[k, v["name"], v["executors"], v["rests_on"], v["command"],
                 ", ".join(f"{n} {s}" for s, n in v["stories"].items()) + f" ({v['run']})"] for k, v in t.items()])
    L += ["", f"Tier A is read from `{PORT_MAP}`: a story proves a row only when it passed on the three executors of the gate "
          f"that wrote it (the run of {ledger['gate_run']}). Tiers B, C and D are the runs of this page, each on a commit its "
          "record names.", ""]

    L += ["## Journeys", "", "A journey is what a user does with the device, start to finish. What blocks one is an obligation "
          "of this ledger; when the last of them closes, the journey is one a user can finish.", ""]
    L += table(["journey", "what the user does", "today", "blocked by"],
               [[("the primary journey: " if j.get("primary") else "") + j["title"], j["goal"], j["today"], ", ".join(f"`{b}`" for b in j["blocked_by"]) or "nothing"] for j in ledger["journeys"]])
    L += [f"- {j['id']}: " + "; ".join(j["evidence"]) for j in ledger["journeys"] if j["evidence"]]

    L += ["", "## Every story: what it rests on, and which tier vouches for it", ""]
    L += table(["story", "suite", "what its answers rest on in the gate", "what it cannot see", "what it compares", "A", "B", "C", "D", "best evidence"],
               [[f"`{sid}`", r["suite"], stands_text(r["rests_on"]),
                 "; ".join(f"`{w or call}`" for k, call, w in r["cannot_see"]) or " ",
                 ", ".join(f"`{x}`" for x in r["compares"]) or "nothing",
                 *[MARK[r["tiers"][k]] for k in TIERS], r["kind"]] for sid, r in rows.items()])

    shown = {name: r for name, r in ledger["port_map_rows"].items() if r["port_map"] != "done" or r["own_answer_in_the_gate"]}
    L += ["", "## Every row of the port map: what its own answer rests on", "",
          f"{len(ledger['port_map_rows'])} rows. A row's own answer is the answer a stand-in of the journal gives for that row "
          "itself (`commands.fingerprint`, `states.wallet_address`, ...), not for a screen on the way to it. The numbers are "
          "the stories that reach the row in the replay and pass at that tier.", ""]
    L += table(["row", "port map", "own answer in the gate", "computed at", "compared by", "A", "B", "C", "D", "best evidence"],
               [[f"`{name}`", r["port_map"], stands_text(r["own_answer_in_the_gate"]) or " ",
                 ", ".join(r["own_answer_computed_in"]) or " ", ", ".join(f"`{s}`" for s in r["own_answer_compared_by"]) or "nothing",
                 *[r["tiers"][k] for k in TIERS], r["kind"]] for name, r in shown.items()])

    L += ["", "## By category", ""]
    for cat in cats:
        es = by_cat[cat]
        n = c["by_category"][cat]
        L += [f"### {cats[cat]} ({n['open']} open, {n['in_course']} in course, {n['waived']} waived)", ""]
        claimed = ["", "In course: " + ("; ".join(f"`{e['id']}` {e['in_course']['who']} ({e['in_course']['issue']})" for e in es if e.get("in_course")) or "nothing.")]
        if cat == "invariant":
            L += ["The invariants and their proofs. A proof is a test function the tree has, at the line named; `none` is an obligation.", ""]
            L += table(["invariant", "tier", "statement", "proof", "what there is today"],
                       [[f"`{i['id']}`", i["tier"], i["statement"], i["proof_where"] if i["proof_where"] != "none" else "**none**",
                         i.get("partial", "a test proves it")] for i in ledger["invariants"]])
            L += ["", "The sources of the invariants:", ""] + [f"- `{i['id']}`: " + "; ".join(i["sources"]) for i in ledger["invariants"]]
        elif cat == "capability":
            L += table(["id", "what", "today", "what it is for"],
                       [[f"`{e['id']}`", e["title"], e["today"], e["use"]] for e in es]) + claimed
            L += ["", "The sources: " + " ".join(f"`{e['id']}`: " + "; ".join(e["evidence"]) for e in es), ""]
        elif es:
            pick, heads = {
                "stand-in": (lambda e: [f"`{e['id']}`", e["why"], "; ".join(f"`{w or call}`" for k, call, w in e["cannot_see"]) or " ",
                                          "; ".join(e["judged_elsewhere"]) or "**nowhere**", ", ".join(e["compares"]) or "nothing", e["kind_today"]],
                             ["id", "what it rests on", "what the story cannot see", "judged elsewhere", "compares", "best evidence today"]),
                "host-command": (lambda e: [f"`{e['id']}`", e["title"], e["answer_in_the_gate"], e.get("needs_peripheral") or " ",
                                         "; ".join(e["sent_by_hand"]) or " "],
                                 ["id", "command", "answer in the gate", "needs", "sent by hand on the board (report 5)"]),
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
                L += ["", "The column `judged elsewhere` is where the value a story cannot see is judged today: a test of the "
                      "wallet, or the table of the board tools (`rust/board/tools/commands.py`, report 5). **Nowhere** is what the "
                      "story's pass leaves unjudged."]
            if cat == "host-command":
                L += ["", "The last column is the run of the host's table on the board (report 5): sent by hand once, judged by "
                      "the host; the gate never sends it again."]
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
          "A run counts for a tier when its record is in the tree and its commit was on `main` when it was made. What a run "
          "skipped is said with why; what it failed is said.", ""]
    L += table(["id", "tier", "wallet", "commit", "date", "executor", "suites", "stories", "record"],
               [[f"`{r['id']}`", r["tier"], r["wallet"], f"`{r['commit']}`", r["date"], r["executor"], ", ".join(r["suites"]),
                 ("all pass" if r["stories"]["passed"] == "all" else f"{len(r['stories']['passed'])} pass")
                 + ("; skipped: " + "; ".join(f"{k} ({v})" for k, v in r["stories"].get("skipped", {}).items()) if r["stories"].get("skipped") else "")
                 + ("; failed: " + "; ".join(r["stories"]["failed"]) if r["stories"].get("failed") else ""), r["record"]]
                for r in ledger["runs"]])
    for r in ledger["runs"]:
        if r.get("on_main"):
            L.append(f"- `{r['id']}` was made on {r['on_main']}.")
    L += ["", "## Work units", ""]
    L += table(["#", "work unit", "closes", "claimed", "acceptance", "tier"],
               [[u["n"], u["title"], len(u["closes"]), u["claimed"], u["acceptance"], u["tier"]] for u in units])
    L += ["", "The obligations each unit closes:", ""] + \
         [f"- **{u['n']}.** " + ", ".join(f"`{x}`" for x in u["closes"][:14]) + (f" and {len(u['closes']) - 14} more" if len(u["closes"]) > 14 else "") for u in units]
    return "\n".join(L) + "\n"


def texts(ledger: OrderedDict) -> dict[str, str]:
    return {LEDGER: json.dumps(ledger, indent=1, ensure_ascii=False) + "\n", DOC: render(ledger)}


def owed(ledger_or_ids) -> set[str]:
    if isinstance(ledger_or_ids, (set, frozenset)):
        return set(ledger_or_ids)
    return {e["id"] for e in ledger_or_ids["obligations"] if e["status"] != "waived"}


def summary(ledger: OrderedDict, added: list, closed: list) -> str:
    c = ledger["counts"]
    L = [f"obligations: {c['not_waived']} owed ({c['open']} open, {c['in_course']} in course), {c['waived']} waived; {len(ledger['backlog'])} work units"]
    for cat, n in c["by_category"].items():
        L.append(f"  {ledger['categories'][cat]}: {n['open'] + n['in_course']}" + (f" ({n['in_course']} in course)" if n["in_course"] else "")
                 + (f", {n['waived']} waived" if n["waived"] else ""))
    L.append("tiers on record, the stories each vouches for:")
    for k, v in ledger["tiers"].items():
        L.append(f"  {k} {v['name']}: " + ", ".join(f"{n} {s}" for s, n in v["stories"].items()) + f" ({v['run']})")
    s = c["stories"]
    L.append(f"stories: {s['on_a_stand_in']} pass the gate on a stand-in ({s['blind']} blind, {s['comparing']} comparing the value)")
    L.append(f"host commands: {len([e for e in ledger['obligations'] if e['category'] == 'host-command'])} no story sends")
    units = ledger["backlog"]
    L.append(f"work units: {len(units)}; the first: " + "; ".join(f"{u['n']}. {u['title'][:80]}" for u in units[:3]) + " ...")
    if added or closed:
        L.append(f"against the committed ledger: {len(added)} added, {len(closed)} closed")
        L += [f"  + {i}" for i in added] + [f"  - {i}" for i in closed]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The obligations ledger (generated status, never a hand-written status).")
    ap.add_argument("--write", action="store_true", help="write port/obligations.json and docs/coordination/OBLIGATIONS.md")
    ap.add_argument("--check", action="store_true", help="exit 1 when the committed ledger is not what the tree gives")
    ap.add_argument("--list", nargs="*", metavar="CATEGORY", help="what is owed, one line each, by category")
    ap.add_argument("--accept-additions", action="store_true", help="let --write write a ledger that owes more than the committed one")
    ap.add_argument("--root", type=Path, default=ROOT, help="another tree (the tests)")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    try:
        ledger = build(root)
    except Refused as e:
        print(f"obligations: refused: {e}", file=sys.stderr)
        return 2
    if args.list is not None:
        if [x for x in args.list if x not in CATEGORIES]:
            print("obligations: categories are " + ", ".join(CATEGORIES), file=sys.stderr)
            return 2
        for e in ledger["obligations"]:
            if e["status"] != "waived" and (not args.list or e["category"] in args.list):
                print(f"{e['id']}\t{e['status']}\t{e['title']}")
        return 0
    old: set[str] = set()
    if (root / LEDGER).is_file():
        old = owed(json.loads((root / LEDGER).read_text(encoding="utf-8")))
    new = owed(ledger)
    added, closed = sorted(new - old), sorted(old - new)
    if args.write:
        if old and added and len(added) > len(closed) and not args.accept_additions:
            print(f"obligations: refused: {len(added)} added for {len(closed)} closed: the count rises. "
                  "--accept-additions says that is meant.", file=sys.stderr)
            print("\n".join("  + " + i for i in added), file=sys.stderr)
            return 1
        for path, text in texts(ledger).items():
            (root / path).write_text(text, encoding="utf-8")
        print(f"wrote {LEDGER} and {DOC}")
    if args.check:
        stale = [p for p, text in texts(ledger).items()
                 if not (root / p).is_file() or (root / p).read_text(encoding="utf-8") != text]
        if stale:
            print(f"obligations: not what the tree gives: {', '.join(stale)} (tools/obligations.py --write)", file=sys.stderr)
            return 1
        print(f"obligations: {LEDGER} and {DOC} are what the tree gives")
        return 0
    print(summary(ledger, added, closed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
