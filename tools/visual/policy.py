"""The policy: what a difference is allowed to be, written down before anything is compared.

A policy is a file (tools/visual/policy/<name>.json). It is read here and nothing in the
pipeline changes it: a threshold every screen fails is a finding and is reported as one. Each
number in a file has a `why` next to it that says what was measured when it was chosen; to move
a number is to make a new version of the file and to say so in a commit.

What a difference is allowed to be is also written down: the accepted divergences. An entry
there is a decision somebody made, with who made it, when, and where it is recorded (an issue,
a ledger, a line of the obligations). A difference that matches an entry is classed
ACCEPTED_DIVERGENCE and cites it. Nothing else is ever accepted: not by a score, not by how
often it is seen, not because it is in a corner of the screen.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = Path(__file__).resolve().parent / "policy"
ACCEPTED_FILE = POLICY_DIR / "accepted-divergences.json"

CLASSES = (
    "EXACT_MATCH", "WITHIN_TOLERANCE", "ACCEPTED_DIVERGENCE",
    "COSMETIC_DIFFERENCE", "LAYOUT_DIFFERENCE", "SEMANTIC_DIFFERENCE", "FUNCTIONAL_DIFFERENCE",
    "SECURITY_CRITICAL_DIFFERENCE", "MISSING_SCREEN", "UNMATCHED_STATE", "NONDETERMINISTIC_CAPTURE",
    "INVALID_CAPTURE", "NEEDS_REVIEW",
)
KINDS = ("legacy_vs_port", "port_vs_candidate", "same_implementation", "optical")
SECTIONS = ("pixel", "layout", "color", "legibility")
REFERENCE = re.compile(r"#\d+|[\w./-]+\.(?:md|json|toml|py|rs)")


class Policy:
    """One policy file, read."""

    def __init__(self, doc: dict, path: Path):
        self.doc = doc
        self.path = path
        self.id = doc["id"]
        self.mode = doc.get("mode")

    def get(self, dotted: str, default=None):
        node = self.doc
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def decides(self, section: str, kind: str) -> bool:
        """Does this measure decide the class in this kind of comparison?"""
        flags = self.get(f"{section}.decides", {})
        return bool(flags.get(kind, False))

    def security_template(self, template: str | None) -> bool:
        return template in (self.get("security_critical_templates") or [])

    def security_text(self, template: str | None) -> bool:
        """A security-critical screen whose content is text: there every text is what it says."""
        return template in (self.get("security_text_templates") or [])


# What the code reads of a policy (every `get("section.key")` of tools/visual/). An entry that is
# not here says something nothing does: on 2026-12-26 six entries of the two policies were read by
# no line of the code, and were wired in or taken out. Beside them a section may say why: `why`,
# `note`, and any key that begins with `why_`.
READ = {
    "top": {"$comment", "schema", "id", "mode", "about", "source", "kinds", "capture", "pixel", "layout", "color",
            "legibility", "repeatability", "security_critical_templates", "security_text_templates",
            "why_security_text_templates", "security_critical_fields", "why_security_critical_fields",
            "why_security_critical", "not_caught"},
    "section": {("pixel", "perceptual_threshold"), ("pixel", "include_anti_aliasing"), ("pixel", "changed_ratio_budget"),
                ("pixel", "ssim_min"), ("pixel", "max_channel_diff_exact"), ("pixel", "security_changed_ratio_budget"),
                ("layout", "position_px"), ("layout", "dimension"), ("layout", "font_size"), ("layout", "ink_distance"),
                ("layout", "word_gap"), ("color", "delta_e_2000"), ("color", "palette_min_fraction"),
                ("legibility", "contrast_min"), ("legibility", "contrast_tolerance"), ("legibility", "line_height_min_px"),
                ("repeatability", "changed_channel_threshold"), ("repeatability", "dilate_px"),
                ("repeatability", "self_moving_max_px"), ("capture", "panel"), ("capture", "match_blur_px")},
}


def validate_policy(doc: dict) -> list[str]:
    """What is wrong with a policy file (an empty list: nothing)."""
    problems = []
    if doc.get("schema") != "specte-visual-policy/1":
        problems.append("schema is not specte-visual-policy/1")
    for key in ("id", "mode", "pixel", "layout", "color", "legibility", "security_critical_templates"):
        if not doc.get(key):
            problems.append(f"{key} is missing")
    ranges = {"pixel.perceptual_threshold": (0, 1), "pixel.changed_ratio_budget": (0, 1),
              "pixel.ssim_min": (-1, 1), "layout.position_px": (0, 480), "layout.dimension": (0, 1),
              "layout.font_size": (0, 1), "color.delta_e_2000": (0, 200), "legibility.contrast_min": (1, 21)}
    for dotted, (lo, hi) in ranges.items():
        node = doc
        for part in dotted.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        if not isinstance(node, (int, float)):
            problems.append(f"{dotted} is not a number")
        elif not lo <= node <= hi:
            problems.append(f"{dotted}={node} is outside {lo}..{hi}")
    for section in SECTIONS:
        flags = doc.get(section, {}).get("decides", {})
        if not flags or any(k not in KINDS for k in flags):
            problems.append(f"{section}.decides must name kinds among {KINDS}")
        if not doc.get(section, {}).get("why"):
            problems.append(f"{section} has no why: every threshold says what was measured")
    for key in doc:
        if key not in READ["top"]:
            problems.append(f"{key} is not a key the tool reads")
    for section in SECTIONS + ("repeatability", "capture"):
        for key in doc.get(section) or {}:
            said = key in ("decides", "why", "note") or key.startswith("why_")
            if not said and (section, key) not in READ["section"]:
                problems.append(f"{section}.{key} is not a key the tool reads")
    return problems


def load_policy(name: str = "framebuffer-v1") -> Policy:
    path = POLICY_DIR / f"{name}.json"
    if not path.is_file():
        raise SystemExit(f"visual: no policy {name} under {POLICY_DIR}")
    doc = json.loads(path.read_text())
    problems = validate_policy(doc)
    if problems:
        raise SystemExit(f"visual: policy {name} is not well formed: " + "; ".join(problems))
    return Policy(doc, path)


def all_policies() -> list[Policy]:
    return [Policy(json.loads(p.read_text()), p) for p in sorted(POLICY_DIR.glob("*.json"))
            if not p.name.startswith("accepted-")]


def validate_accepted(doc: dict) -> list[str]:
    """What is wrong with the file of accepted divergences (an empty list: nothing).

    An entry is a decision, or it is nothing: who decided, when, where that is written, and
    what it covers (the classes and reason codes it accepts, and on what screens or stories).
    An entry that accepts everything, or that names no class, accepts nothing and is refused."""
    problems = []
    if doc.get("schema") != "specte-visual-accepted-divergences/1":
        problems.append("schema is not specte-visual-accepted-divergences/1")
    entries = doc.get("entries")
    if not isinstance(entries, list):
        return problems + ["entries is missing"]
    seen = set()
    for n, e in enumerate(entries):
        where = f"entry {n} ({e.get('id')})"
        for key in ("id", "reference", "decided_by", "date", "reason", "match"):
            if not e.get(key):
                problems.append(f"{where}: {key} is missing")
        if e.get("id") in seen:
            problems.append(f"{where}: the id is used twice")
        seen.add(e.get("id"))
        if e.get("reference") and not REFERENCE.search(str(e["reference"])):
            problems.append(f"{where}: the reference names no issue, file or ledger")
        if e.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(e["date"])):
            problems.append(f"{where}: the date is not YYYY-MM-DD")
        match = e.get("match") if isinstance(e.get("match"), dict) else {}
        if not match:
            problems.append(f"{where}: match is empty")
        if "kind" in match and match["kind"] not in KINDS:
            problems.append(f"{where}: match.kind is not one of {KINDS}")
        if "classes" in match:
            allowed = [c for c in match["classes"] if c not in CLASSES]
            if allowed or not match["classes"]:
                problems.append(f"{where}: match.classes names classes outside {CLASSES}")
        if "reason_codes" in match and not match["reason_codes"]:
            problems.append(f"{where}: match.reason_codes is empty")
        if not any(k in match for k in ("templates", "stories", "reason_codes", "classes", "kind")):
            problems.append(f"{where}: the match says nothing of what it accepts")
    return problems


def load_accepted() -> list[dict]:
    if not ACCEPTED_FILE.is_file():
        return []
    doc = json.loads(ACCEPTED_FILE.read_text())
    problems = validate_accepted(doc)
    if problems:
        raise SystemExit("visual: accepted divergences are not well formed: " + "; ".join(problems))
    return doc["entries"]


def accepted_for(entries: list[dict], cls: str, reason_codes: list[str], kind: str,
                 template: str | None, story: str) -> dict | None:
    """The entry that accepts this difference, if one does."""
    for e in entries:
        m = e["match"]
        if "kind" in m and m["kind"] != kind:
            continue
        if "classes" in m and cls not in m["classes"]:
            continue
        if "reason_codes" in m and not any(code in m["reason_codes"] for code in reason_codes):
            continue
        if "templates" in m and template not in m["templates"]:
            continue
        if "stories" in m and story not in m["stories"]:
            continue
        if "templates" not in m and "stories" not in m and "reason_codes" not in m:
            continue
        return e
    return None
