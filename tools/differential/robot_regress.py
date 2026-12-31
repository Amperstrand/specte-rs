#!/usr/bin/env python3
"""Robot regression-test CANDIDATES from minimized counterexamples (SPECTER-DIFF-FUZZ,
specte-rs#442 c8249448863; amperstrand-ops#761).

A finding of the differential run that was confirmed and shrunk is a bug that was there once;
the question is whether it comes back. This tool turns such a finding into a story of the
repository's story schema (`tools/validate_spec.py` is the schema's truth, `tools/gen_robot.py`
renders it), validated by the unmodified validator and rendered by the unmodified generator —
into a candidate, never a test: nothing is written under `tests/robot/`, and a human promotes a
candidate through the gate.

Fail closed. A candidate is made ONLY from a row that proves both:

- **confirmed** — the verdict is `divergent`, or `invariant:<name>` (a property the port broke
  alone, whatever the legacy does), or a corpus entry whose status is `confirmed`;
- **minimized** — `touch.py shrink` says `shrunk: true` and its events are its row's events, or
  a corpus entry says `origin.minimized: true`, or the caller attests it with `--minimized`
  (the header then says the attestation is the caller's, not a shrinker's).

Every other row is refused with a reason in `INDEX.md`. A finding whose steps the story schema
cannot state is refused with `not expressible: <why>` — never a wrong or a weakened test. What a
story can state of a touch sequence: a tap on a named key or button at its center, and the screen
(template and title) shown after it. It cannot state the clock, a hold, a move, a raw point, a
reset, a host line, the length or the mask of a text area, a fingerprint, or one digit of the PIN
pad — each is refused by name. The one invariant mapped today is `disabled-clicked`: a tap on a
button the screen holds disabled, expecting the screen before it to stay; the spec model decides
whether that is a story it can walk.

Nothing here holds a PIN or a mnemonic: the boot variables named for one are dropped, and a
candidate whose text would carry one is refused. Fingerprinted values are never copied.

Determinism: the same rows give the same bytes — names come from the finding's semantic
signature (kind, verdict, mode and the mapped steps, hashed), never from a seed; files are sorted;
no time and no absolute path is written into a file.

    robot_regress.py from-finding --rows shrink.jsonl --profile specter-diy --out-dir tests/robot-candidates/specter-diy
    robot_regress.py validate --dir tests/robot-candidates/specter-diy

The rows: JSON lines (or one JSON array) of `touch.py shrink` output — `{"shrunk": true,
"tried": N, "events": [...], "row": {the row of touch.py check}}` — or those rows themselves
(not minimized without `--minimized`), or the entries of a corpus store (`corpus.py`, status
`confirmed`, `origin.minimized` true). A `corpus.py replay` row carries no verdict and no proof
of shrinking and is refused. Rows of the other kinds of the run are refused: they are asked of one
function on each side, and a story states what a user does and sees.

Test: python3 tools/differential/test_robot_regress.py -v
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

# the validator and the generator are loaded from the tree: they write no bytecode cache into it
sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

PROFILES = {
    # the profile of every state of this tree's spec model (spec/flows): Specter-DIY
    "specter-diy": {"tag": "specter_diy", "modes": None},
    # the SeedSigner frontend: its states are none of this tree's spec/flows (the frontend lands
    # with specte-rs#642-#649); a row is mapped under this profile only for a mode named here AND
    # held by the spec model, so today every row is refused under it, by name
    "seedsigner": {"tag": "seed_signer", "modes": ()},
}
PIN_SCREENS = ("PinScreen",)
DELETE_KEYS = ("\uf053", "\uf00d", "Back", "Delete", "<")
ENTER_KEYS = ("\uf00c",)
NOT_A_FINDING = ("parity", "unreachable-input", "out-of-domain", "known", "oracle-gap", "driver-gap", "not-run")
RUN_FAILED = ("port-crashed", "legacy-crashed", "port-panic")
SECRET_KEYS = ("pin", "pin_tmp", "mnemonic", "passphrase", "seed", "recovery_phrase", "words")
TEST_WORDS = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
WORDS = re.compile(r"[a-z]+(?: [a-z]+){11,23}")
KEY_LIKE = re.compile(r"\b(?:xprv|tprv|dprv)[1-9A-HJ-NP-Za-km-z]{40,}|\b[LK][1-9A-HJ-NP-Za-km-z]{51}\b|\b5[HJK][1-9A-HJ-NP-Za-km-z]{30}\b")
NO_TEST_DIR = ROOT / "tests" / "robot"

# what a touch invariant says, as a story states it — or why it cannot (tools/differential/touch.py, `violations`)
INVARIANTS = {
    "disabled-clicked": "a control the screen holds disabled is not clicked: the screen before the tap stays",
    "pin-unmasked": "not expressible: the story schema (python/specter_harness/expectations.py) has no expectation "
                    "for a masked area, and one digit of the PIN pad is no story step (a PIN is entered whole)",
    "delete-grows": "not expressible: the story schema has no expectation for the length of a text area",
    "digit-length-jump": "not expressible: the story schema has no expectation for the length of a text area",
    "tap-without-press": "not expressible: a lift without a press is pointer state the story schema does not have",
    "digit-routed-as-key": "not expressible: the finding is in what the device acked the console, not in what a user sees",
    "reset-kept-state": "not expressible: the story schema has no reset step",
    "masked-area-leaks-content": "not expressible: the finding needs two cases and a comparison of fingerprints; a story states neither",
}


class Refused(Exception):
    """A row that makes no candidate; the message is the reason."""


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ the tree's validator and generator

def _load(name: str, path: Path):
    if not path.is_file():
        _usage("no %s in this tree" % path.relative_to(ROOT).as_posix())
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_TOOLS = None


def tools():
    """`tools/validate_spec.py` and `tools/gen_robot.py` of this tree, loaded unmodified, as gate.sh runs them."""
    global _TOOLS
    if _TOOLS is None:
        _TOOLS = (_load("validate_spec", ROOT / "tools" / "validate_spec.py"), _load("gen_robot", ROOT / "tools" / "gen_robot.py"))
    return _TOOLS


class Validator:
    """The validator's own `integrity` and `replay` (tools/validate_spec.py, the two functions its
    `main` is judged by in gate.sh), run on the candidate stories in place of the committed ones.
    Nothing here is a story of the spec until the model walks it."""

    def __init__(self):
        self.validate_spec = tools()[0]
        self.spec = self.validate_spec.load_spec()

    def integrity(self, stories: list) -> list:
        return list(self.validate_spec.integrity({**self.spec, "stories": stories}))

    def replay(self, story: dict) -> list:
        try:
            return list(self.validate_spec.replay({**self.spec, "stories": [story]}, story))
        except Exception as e:  # the model itself broke on the story: refused, in its words
            return ["the model raised %s: %s" % (type(e).__name__, e)]


def load_validator() -> Validator:
    return Validator()


def _usage(message: str, code: int = 2):
    print("robot_regress: %s" % message, file=sys.stderr)
    raise SystemExit(code)


# ------------------------------------------------------------------ the rows

def read_rows(path: Path) -> list:
    text = Path(path).read_text(encoding="utf-8")
    body = text.strip()
    if body.startswith("["):
        rows = json.loads(body)
    else:
        rows = [json.loads(line) for line in body.splitlines() if line.strip()]
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        _usage("%s is not a JSON list of row objects" % path)
    return rows


def shape_of(row: dict) -> str:
    if "corpus" in row and "case" in row:
        return "corpus replay row"
    if isinstance(row.get("signature"), dict) and isinstance(row.get("origin"), dict):
        return "corpus entry"
    if isinstance(row.get("row"), dict) and "shrunk" in row:
        return "touch.py shrink output"
    if row.get("kind") == "touch_seq" and isinstance(row.get("case"), dict):
        return "touch.py check row"
    if "kind" in row and "verdict" in row:
        return "run row"
    return "unknown row"


def inner_of(row: dict, shape: str) -> tuple:
    """`(the row as touch.py check writes it, proof of shrinking or None, corpus status or None)`."""
    if shape == "touch.py shrink output":
        inner = row["row"]
        events = row.get("events")
        if row["shrunk"] is not True:
            raise Refused("not minimized: touch.py shrink says %s" % (row.get("why") or "shrunk: false"))
        if isinstance(events, list) and events != (inner.get("case") or {}).get("events"):
            raise Refused("not minimized: the shrunk events are not the events of the row")
        return inner, "proven by touch.py shrink (shrunk: true, tried %s)" % row.get("tried"), None
    if shape == "touch.py check row":
        return row, None, None
    if shape == "corpus entry":
        verdict = row.get("verdict") or ""
        inner = {"id": row.get("id"), "kind": row.get("kind"), "case": row.get("case"), "port": row.get("port"),
                 "verdict": verdict, "known": row.get("known"), "invariants": list(row.get("invariants") or [])}
        if verdict.startswith("invariant:") and verdict[10:] not in inner["invariants"]:
            inner["invariants"].append(verdict[10:])
        origin = row.get("origin") or {}
        proof = "proven by the corpus entry (origin.minimized true, shrank_from %s)" % origin.get("shrank_from") if origin.get("minimized") is True else None
        return inner, proof, row.get("status")
    if shape == "corpus replay row":
        raise Refused("not confirmed: a corpus.py replay row carries id, kind, case and corpus only — no verdict and no "
                      "proof of shrinking; pass the store's entries (corpus.jsonl, status confirmed) or a touch.py shrink output")
    if shape == "run row":
        if row.get("known"):
            raise Refused("not confirmed: a known divergence (ledger %s)" % row["known"])
        raise Refused("not expressible: kind %s is asked of one function on each side; a story states what a user does and sees"
                      % row.get("kind"))
    raise Refused("not a row this tool reads: it is neither a touch.py shrink output, a touch.py check row, nor a corpus entry")


def confirmed_of(inner: dict, status) -> str:
    verdict = inner.get("verdict")
    if status is not None and status != "confirmed":
        raise Refused("not confirmed: the corpus entry's status is %s" % status)
    if inner.get("known"):
        raise Refused("not confirmed: a known divergence (ledger %s)" % inner["known"])
    if verdict in NOT_A_FINDING:
        raise Refused("not a finding: %s" % verdict)
    if verdict in RUN_FAILED:
        raise Refused("not confirmed: the run failed (%s) — a harness error until it is run again" % verdict)
    if verdict == "divergent" or (isinstance(verdict, str) and verdict.startswith("invariant:")):
        return verdict
    if status == "confirmed":
        return verdict
    raise Refused("not confirmed: verdict %r — a row is confirmed by `divergent` or `invariant:<name>`, a corpus entry by its status" % verdict)


# ------------------------------------------------------------------ secrets

def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def _named_secrets(value):
    """Every string under a key named for a secret, at any depth: a shrink output holds its row, the row its case, the case its boot vars."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in SECRET_KEYS:
                if isinstance(item, str) and item:
                    yield item
                elif isinstance(item, (list, tuple)):
                    yield from (one for one in item if isinstance(one, str) and one)
            else:
                yield from _named_secrets(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _named_secrets(item)


def secrets_of(row) -> list:
    """The values a row holds under a name of a secret, and every word run shaped like a mnemonic but the test one."""
    found = set(_named_secrets(row))
    for text in _strings(row):
        for run in WORDS.findall(text.lower()):
            if run != TEST_WORDS:
                found.add(run)
    return sorted(found)


def leaks(text: str, secrets: list) -> bool:
    if KEY_LIKE.search(text):
        return True
    for secret in secrets:
        if len(secret) >= 4 and secret in text:
            return True
        if len(secret) < 4 and ('"%s"' % secret) in text:
            return True
    for run in WORDS.findall(text.lower()):
        if run != TEST_WORDS:
            return True
    return False


# ------------------------------------------------------------------ the mapping

def _expect(obs: dict, where: str) -> dict:
    screen = obs.get("screen") or {}
    if not isinstance(screen, dict) or not isinstance(screen.get("template"), str) or not isinstance(screen.get("title"), str):
        raise Refused("not expressible: the reading after %s names no screen template and title" % where)
    return {"screen": screen["template"], "title": screen["title"]}


def _disabled_click(button, before: dict, after: dict) -> bool:
    """touch.py `violations`: the screen before the tap holds the button disabled, and the lift acked a click."""
    held = any(isinstance(b, dict) and b.get("text") == button and b.get("enabled") is False
               for b in (before.get("widgets") or {}).get("buttons") or [])
    acked = any(isinstance(a, dict) and a.get("event") == "ack" and a.get("cmd") == "click" and a.get("ok")
                for a in after.get("said") or [])
    return button is not None and held and acked


def map_touch(inner: dict, profile: str, spec: dict) -> dict:
    """The finding of a touch row as the steps of a story — or `Refused` with the reason."""
    prof = PROFILES[profile]
    case = inner.get("case") or {}
    boot = case.get("boot") or {}
    events = case.get("events")
    mode = inner.get("mode") or case.get("mode") or boot.get("state")
    if not isinstance(events, list):
        raise Refused("not expressible: the case carries no events")
    allowed = prof["modes"] if prof["modes"] is not None else spec["states"]
    if mode not in allowed or mode not in spec["states"]:
        raise Refused("not expressible: mode %r is not a screen of the %s profile in this tree's spec model"
                      % (mode, profile))
    trace = (inner.get("port") or {}).get("trace")
    if not isinstance(trace, list) or len(trace) != len(events) + 1:
        raise Refused("not expressible: the trace has %s readings for %s events" % (
            len(trace) if isinstance(trace, list) else "no", len(events)))
    verdict = inner.get("verdict") or ""
    invariants = list(inner.get("invariants") or [])
    if verdict.startswith("invariant:") and verdict[10:] not in invariants:
        invariants.append(verdict[10:])
    for name in invariants:
        if name not in INVARIANTS:
            raise Refused("not expressible: unknown invariant %s" % name)
        if INVARIANTS[name].startswith("not expressible"):
            raise Refused("%s (invariant %s)" % (INVARIANTS[name], name))
    if not invariants:
        raise Refused("not confirmed: the row names no invariant")
    variables = {k: v for k, v in (boot.get("vars") or {}).items() if k not in SECRET_KEYS}
    steps, idle, press, finding = [], [], None, None
    for j, ev in enumerate(events):
        t = ev.get("t") if isinstance(ev, dict) else None
        if t == "poll":
            if press is not None:
                raise Refused("not expressible: event %d reads the screen while the finger is down, and that reading ends the tap" % j)
            idle.append("poll")
        elif t == "clock":
            raise Refused("not expressible: event %d advances the clock (%s ns): the story schema has no wait, and the settle "
                          "after boot decides whether a press counts — a candidate without it could pass where the press was refused"
                          % (j, ev.get("ns")))
        elif t == "down":
            if press is not None:
                raise Refused("not expressible: event %d presses while a finger is down" % j)
            if ("key" in ev) == ("button" in ev):
                raise Refused("not expressible: event %d is a press on a raw point, or on nothing named" % j)
            if ev.get("at", "center") != "center":
                raise Refused("not expressible: event %d taps %r of %s, not its center: the story schema has no coordinates"
                              % (j, ev.get("at"), ev.get("key") or ev.get("button")))
            press = (j, ev.get("key"), ev.get("button"))
        elif t == "up":
            if press is None or press[0] != j - 1:
                raise Refused("not expressible: event %d lifts with no press just before it" % j)
            before, after = trace[press[0]], trace[j + 1]
            expect = _expect(after, "event %d" % j)
            key, button = press[1], press[2]
            if button is not None:
                step = {"action": "click", "label": button, "expect": expect}
                if "disabled-clicked" in invariants and _disabled_click(button, before, after):
                    finding = len(steps)
                    step["expect"] = _expect(before, "the reading before event %d" % press[0])
            elif isinstance(key, str) and len(key) == 1 and key.isdigit():
                if (before.get("screen") or {}).get("screen") in PIN_SCREENS:
                    raise Refused("not expressible: event %d taps a digit of the PIN pad; a story enters a PIN whole (action pin)" % press[0])
                step = {"action": "digits", "value": key, "expect": expect}
            elif key in DELETE_KEYS or key in ENTER_KEYS:
                step = {"action": "key", "value": key, "expect": expect}
            elif isinstance(key, str) and len(key) == 1 and key.isprintable() and not "\ue000" <= key <= "\uf8ff":
                step = {"action": "text", "value": key, "expect": expect}
            else:
                raise Refused("not expressible: key %r (event %d) is no key of a story" % (key, press[0]))
            steps.append(step)
            press = None
        else:
            raise Refused("not expressible: event %d is %r (a move, a reset, a host line or unknown): the story schema has no such step" % (j, t))
    if press is not None:
        raise Refused("not expressible: the finger is left down at event %d" % press[0])
    if not steps:
        raise Refused("not expressible: the sequence has no tap on a named key or button")
    if "disabled-clicked" in invariants and finding is None:
        raise Refused("not expressible: the finding (disabled-clicked) is not at a step of the sequence")
    return {"mode": mode, "variables": variables, "steps": steps, "invariants": invariants, "idle": idle}


class Candidate:
    def __init__(self, signature: str, story: dict, meta: dict):
        self.signature, self.story, self.meta = signature, story, meta
        self.sources = 1


def candidate_of(row: dict, profile: str, spec: dict, validator: Validator, attest: bool) -> Candidate:
    shape = shape_of(row)
    inner, minimized, status = inner_of(row, shape)
    verdict = confirmed_of(inner, status)
    if minimized is None:
        if not attest:
            raise Refused("not minimized: a %s carries no proof of shrinking — run touch.py shrink, or pass --minimized to attest it" % shape)
        minimized = "ATTESTED by the caller (--minimized), not by a shrinker"
    if inner.get("kind") != "touch_seq":
        raise Refused("not expressible: kind %s is not a touch sequence; a story states what a user does and sees" % inner.get("kind"))
    mapped = map_touch(inner, profile, spec)
    secrets = secrets_of(row)
    if leaks(canonical(mapped["steps"]), secrets):
        raise Refused("the candidate would carry a PIN, a mnemonic or a key in plaintext")
    signature = "rr-" + digest({"profile": profile, "kind": "touch_seq", "verdict": verdict, "mode": mapped["mode"],
                                "steps": [[s.get("action"), s.get("value", s.get("label")), (s.get("expect") or {}).get("screen")]
                                          for s in mapped["steps"]]})[:16]
    statement = "; ".join("%s: %s" % (name, INVARIANTS[name]) for name in mapped["invariants"])
    story = {
        "id": "rr." + signature,
        "title": "%s (%s, %s)" % (statement, mapped["mode"], profile),
        "tags": [PROFILES[profile]["tag"], "diff_fuzz", "candidate", "touch_seq"],
        "profile": profile,
        "finding": {"kind": "touch_seq", "verdict": verdict, "invariants": mapped["invariants"], "signature": signature},
        "setup": {"state": mapped["mode"], "vars": {"network": "regtest", **mapped["variables"]}},
        "steps": mapped["steps"],
    }
    errors = validator.integrity([story]) + ["story %s: %s" % (story["id"], e) for e in validator.replay(story)]
    if errors:
        raise Refused("the spec model refuses the story: %s" % "; ".join(errors)[:400])
    if leaks(canonical(story), secrets):
        raise Refused("the candidate would carry a PIN, a mnemonic or a key in plaintext")
    meta = {"signature": signature, "profile": profile, "shape": shape, "row_ids": sorted({str(inner.get("id"))}),
            "kind": "touch_seq", "mode": mapped["mode"], "verdict": verdict, "invariants": mapped["invariants"],
            "minimized": minimized, "idle": mapped["idle"]}
    return Candidate(signature, story, meta)


# ------------------------------------------------------------------ the files

def header_lines(meta: dict) -> list:
    return [
        "generated by tools/differential/robot_regress.py from finding signature %s (sha256 of kind, verdict, mode and steps)" % meta["signature"],
        "profile: %s    invariants: %s    verdict: %s    mode: %s" % (meta["profile"], ", ".join(meta["invariants"]), meta["verdict"], meta["mode"]),
        "source: %d row(s) shaped %s (%s); minimized: %s" % (meta["sources"], meta["shape"], ", ".join(meta["row_ids"]), meta["minimized"]),
        "harness events not rendered: %s" % (", ".join("%s x%d" % (name, meta["idle"].count(name)) for name in sorted(set(meta["idle"]))) or "none"),
        "NOT REVIEWED: a candidate, not a test. A human promotes it into tests/robot/ through the gate (tools/validate_spec.py, tools/gen_robot.py --check, the Robot legs).",
    ]


def story_text(candidate: Candidate) -> str:
    meta = {**candidate.meta, "sources": candidate.sources}
    doc = {"$comment": " ".join(header_lines(meta)), "profile": candidate.meta["profile"], "candidate": meta, "stories": [candidate.story]}
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def robot_text(candidate: Candidate, gen_robot, story_meta: dict) -> str:
    meta = {**candidate.meta, "sources": candidate.sources}
    lines = ["*** Comments ***"] + ["# " + line for line in header_lines(meta)]
    return "\n".join(lines) + "\n" + gen_robot.render_suite(Path(candidate.signature + ".story.json"), [candidate.story], story_meta)


def legend_lines() -> list:
    """What this tool maps and what it refuses, said once in every INDEX — the same table the rows are held to."""
    mapped = [name for name, text in sorted(INVARIANTS.items()) if not text.startswith("not expressible")]
    beyond = [name for name, text in sorted(INVARIANTS.items()) if text.startswith("not expressible")]
    return [
        "Maps: a tap on a named key or button at its center and the screen after it (template, title); the invariants %s — "
        "and the unmodified spec model decides whether the story is one it can walk." % ", ".join(mapped),
        "Refused by name (`not expressible`): any clock, move, reset, host line, raw point, a tap not at the center, a digit of the "
        "PIN pad; the invariants %s — the story schema has no wait, no coordinates, no mask, length or fingerprint, no pointer, "
        "reset or ack step." % ", ".join(beyond),
        "Refused as not confirmed: %s, a row the ledger claims (`known`), %s, a corpus entry whose status is not confirmed. "
        "Refused as not minimized: a row without a shrinker's proof unless --minimized attests it." % (", ".join(NOT_A_FINDING), ", ".join(RUN_FAILED)),
        "Confirmed: `divergent`, `invariant:<name>`, or a corpus entry with status `confirmed`. Minimized: `touch.py shrink` "
        "(shrunk true), a corpus entry (`origin.minimized` true), or the caller's `--minimized`.",
    ]


def index_text(profile: str, generated: list, refused: list, read: int, every: bool) -> str:
    out = ["# Robot regression candidates — profile %s" % profile, "",
           "Generated by tools/differential/robot_regress.py: NOT REVIEWED. A human promotes a candidate into tests/robot/ through the gate.", ""]
    out += ["- " + line for line in legend_lines()]
    out += ["", "| signature | invariant | profile | source rows | verdict |", "|---|---|---|---|---|"]
    for c in generated:
        out.append("| %s | %s | %s | %d | generated: %s.story.json, %s.robot |" % (
            c.signature, ", ".join(c.meta["invariants"]), profile, c.sources, c.signature, c.signature))
    if every:
        for label, reason in refused:
            out.append("| (none) | %s | %s | 1 | refused: %s |" % (label, profile, reason.replace("|", "\\|")))
    else:
        counted = {}
        for label, reason in refused:
            counted.setdefault((label, reason), []).append(label)
        for (label, reason), labels in sorted(counted.items()):
            out.append("| (none) | %s | %s | %d | refused: %s |" % (label, profile, len(labels), reason.replace("|", "\\|")))
    out += ["", "rows read: %d; candidates: %d; refused rows: %d." % (read, len(generated), len(refused)), ""]
    return "\n".join(out)


def refused_label(row: dict) -> str:
    shape = shape_of(row)
    verdict = row.get("verdict") if shape != "touch.py shrink output" else (row.get("row") or {}).get("verdict")
    return "%s / %s" % (shape, verdict or "no verdict")


def out_dir_for(profile: str, given) -> Path:
    out = Path(given) if given else ROOT / "tests" / "robot-candidates" / profile
    resolved = out.resolve()
    if resolved == NO_TEST_DIR.resolve() or NO_TEST_DIR.resolve() in resolved.parents:
        _usage("%s is under tests/robot/ — a candidate is never written there" % out)
    return out


def from_finding(rows_path: Path, profile: str, out_dir: Path, attest: bool = False, every: bool = False) -> int:
    if profile not in PROFILES:
        _usage("unknown profile %r (known: %s)" % (profile, ", ".join(sorted(PROFILES))))
    out_dir = out_dir_for(profile, out_dir)
    rows = read_rows(rows_path)
    validate_spec, gen_robot = tools()
    spec = validate_spec.load_spec()
    validate = load_validator()
    generated: dict = {}
    refused = []
    for row in rows:
        try:
            candidate = candidate_of(row, profile, spec, validate, attest)
        except Refused as e:
            refused.append((refused_label(row), str(e)))
            continue
        if candidate.signature in generated:
            held = generated[candidate.signature]
            held.sources += 1
            held.meta["shape"] = " + ".join(sorted(set(held.meta["shape"].split(" + ")) | {candidate.meta["shape"]}))
            held.meta["row_ids"] = sorted(set(held.meta["row_ids"]) | set(candidate.meta["row_ids"]))
        else:
            generated[candidate.signature] = candidate
    ordered = [generated[k] for k in sorted(generated)]
    files = {c.signature + ".story.json": story_text(c) for c in ordered}
    files.update({c.signature + ".robot": robot_text(c, gen_robot, spec["story_meta"]) for c in ordered})
    files["INDEX.md"] = index_text(profile, ordered, refused, len(rows), every)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in sorted(files):
        (out_dir / name).write_text(files[name], encoding="utf-8")
    shown = out_dir.resolve()  # a relative --out-dir is resolved before it is compared with the tree
    print("robot_regress: rows read %d, candidates %d, refused %d -> %s" % (
        len(rows), len(ordered), len(refused),
        shown.relative_to(ROOT).as_posix() if ROOT == shown or ROOT in shown.parents else shown.name))
    for c in ordered:
        print("  generated %s (%s)" % (c.signature, ", ".join(c.meta["invariants"])))
    for label, reason in refused:
        print("  refused %s: %s" % (label, reason))
    return 0


def validate_dir(out_dir: Path) -> int:
    """The existing validator on every story of the dir, judged as gate.sh judges it: the exit status and the
    last line (`integrity errors: N, stories failed: F/M`, M >= 1). Also asks whether every .robot is what the
    generator renders for the story beside it (a stale candidate is refused like gen_robot --check does)."""
    _, gen_robot = tools()
    validator = load_validator()
    spec = tools()[0].load_spec()
    files = sorted(Path(out_dir).glob("*.story.json"))
    stories, docs, stale, errors = [], {}, [], []
    for f in files:
        try:
            docs[f.name] = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            stale.append("%s: not JSON (%s)" % (f.name, e))
            continue
        for s in docs[f.name].get("stories") or []:
            s.setdefault("file", f.name)
            stories.append(s)
    integrity = validator.integrity(stories) if stories else []
    failed = 0
    for s in stories:
        errs = validator.replay(s)
        print("story %s: %s" % (s["id"], "ok" if not errs else "FAIL"))
        for e in errs:
            print("  -", e)
        failed += 1 if errs else 0
    for name, doc in sorted(docs.items()):
        robot = Path(out_dir) / name.replace(".story.json", ".robot")
        if not doc.get("stories"):
            stale.append(name)
            continue
        candidate = Candidate(doc["candidate"]["signature"], doc["stories"][0], doc["candidate"])
        candidate.sources = doc["candidate"].get("sources", 1)
        want = robot_text(candidate, gen_robot, spec["story_meta"])
        if not robot.is_file() or robot.read_text(encoding="utf-8") != want:
            stale.append(name)
    for e in integrity:
        print("  -", e)
    for name in stale:
        print("stale or not renderable: %s" % name)
    print("integrity errors: %d, stories failed: %d/%d" % (len(integrity) + len(stale), failed, len(stories)))
    return 1 if (integrity or failed or stale or not stories) else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    fr = sub.add_parser("from-finding", help="candidates from shrunk-finding rows")
    fr.add_argument("--rows", type=Path, required=True)
    fr.add_argument("--all", action="store_true", help="INDEX.md lists every refused row, not one line per reason")
    fr.add_argument("--minimized", action="store_true", help="attest that the rows were minimized (said in every header)")
    fr.add_argument("--profile", required=True)
    fr.add_argument("--out-dir", type=Path, help="default tests/robot-candidates/<profile>; never under tests/robot/")
    va = sub.add_parser("validate", help="the existing validator on every story of a candidates dir")
    va.add_argument("--dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "from-finding":
        return from_finding(args.rows, args.profile, args.out_dir, args.minimized, args.all)
    return validate_dir(args.dir)


if __name__ == "__main__":
    sys.exit(main())
