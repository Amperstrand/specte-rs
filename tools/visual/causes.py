"""The causes: what in the two implementations makes the clusters of differences.

A cluster is made of findings that look alike (cluster.py); a cause is what stands behind the
clusters: a row of a template that the port does not draw, the letters of its font, the
buttons of a bar drawn twice, a line the port words with a comma where the legacy breaks it,
a failure of the legacy's own simulator. Ten causes are read where there were a hundred and
seventy clusters, and each says where to look.

A cause is read here, not guessed: from what its clusters say (the measure, the template, the
roles of the findings, the texts), from the spec (the row of a template and its text, the
state's source in the legacy), from the map of the port (what renders a state) and from its
obligations. Every rule says why it matched (`evidence`). Nothing here changes a class or a
priority of a screen: `triage` is where a cause is to be looked at, which is not what the
comparison came to.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "specte-visual-causes/1"
SYMBOL = "\ue000"                                   # LVGL's symbols start at U+F000: an icon, not a word
ROWS, COLS = 6, 4


def _json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def slug(text: str, width: int = 28) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:width]


def cause_id(kind: str, subject: str) -> str:
    return f"K-{slug(kind)}-{slug(subject, 24)}-{hashlib.sha1(f'{kind}|{subject}'.encode()).hexdigest()[:6]}"


class Inventories:
    """What the repository already says: not inventoried again, read."""

    def __init__(self, root: Path = ROOT):
        self.rendered = _json(root / "port" / "rendered.json")["templates"]
        self.obligations = _json(root / "port" / "obligations.json")
        items = self.obligations.get("obligations") if isinstance(self.obligations, dict) else self.obligations
        self.ui = {}
        for o in items:
            m = re.fullmatch(r"UI\.(.+?)\.row\.(.+)", str(o.get("id", "")))
            if m:
                self.ui.setdefault((m.group(1), m.group(2)), []).append(o["id"])
        self.screens = _json(root / "spec" / "screens.json")["screens"]
        self.states = {}
        for name in ("core", "host", "keys", "wallets"):
            for sid, state in (_json(root / "spec" / "flows" / f"{name}.json").get("states") or {}).items():
                if state.get("screen"):
                    self.states.setdefault(state["screen"], []).append({"id": f"{name}.{sid}", **{k: state.get(k) for k in ("source", "title")}})
        self.map = _json(root / "port" / "map.json")["states"]
        self.theme = _json(root / "rust" / "model" / "spec.json")["theme"]

    def rows_not_drawn(self, template: str) -> dict:
        return {r.get("role"): r.get("text") for r in (self.rendered.get(template) or {}).get("rows_not_drawn") or []}

    def rows_unreached(self, template: str) -> dict:
        """The rows of the template that no path of the port reaches where the stories go (its
        inventory says `unreached`): rows_not_drawn are tracked by an obligation, these are not."""
        return {str(u).split(":")[-1]: str(u) for u in (self.rendered.get(template) or {}).get("unreached") or []}

    def row_text(self, template: str, role: str) -> str | None:
        for row in (self.screens.get(template) or {}).get("widgets") or []:
            if row.get("role") == role:
                return row.get("text")

    def rust_of(self, template: str) -> list[dict]:
        out = []
        for sid, row in self.map.items():
            if row.get("ui") == f"screen:{template}":
                out.append({"state": sid, "rust": row.get("rust"), "source": row.get("source"), "tests": row.get("tests") or []})
        return out

    def nearest_color(self, rgb) -> tuple[str | None, int]:
        best = (None, 10 ** 6)
        for name, hex_ in (self.theme.get("colors") or {}).items():
            if not isinstance(hex_, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", hex_):
                continue
            token = tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))
            d = sum((a - b) ** 2 for a, b in zip(token, rgb))
            if d < best[1]:
                best = (name, d)
        return best


def _words(text) -> str:
    return re.sub(r"\s+", "", re.sub(r"[\s,;:.\-|]", "", str(text))).casefold()


def _icons(text) -> str:
    return "".join(ch for ch in str(text) if not "\ue000" <= ch <= "\uf8ff")


def template_of_title(title: str) -> str | None:
    """The template a cluster's title names (`alert: ...`, `pin (security-critical screen): ...`)."""
    m = re.match(r"([a-z_0-9]+)(?: \(security-critical screen\))?:", title)
    return m.group(1) if m else None


def _place(bbox: list) -> tuple[str, str]:
    """Where a thing is on the panel: a band of the height, and whether it has the full width.
    Coarse on purpose: the signature lets one defect be one cause over many templates (a bar
    at the bottom), where a finer grid made a cause a cluster again."""
    x0, y0, x1, y1 = bbox
    band = min(2, (y0 + y1) * 3 // 1600)
    full = x0 <= 40 and x1 >= 440
    side = "the full width" if full else ("the left" if x1 <= 300 else "the right" if x0 >= 180 else "the middle")
    name = f"{('the top', 'the middle', 'the bottom')[band]}, {side}"
    return name, f"{band}:{'full' if full else 'part'}"


def causes_of(cluster: dict, members: list[dict], inv: Inventories) -> list[dict]:
    """The causes a cluster stands under: one, or one per place for what the layout found."""
    measure, code, title = cluster["measure"], cluster["code"], cluster["title"]
    template = template_of_title(title)
    findings = [f for r in members for f in r.get("findings") or [] if f["measure"] == measure and f["code"] == code]
    missing = [str(t) for f in findings for t in (f.get("missing_on_b") or [])]
    extra = [str(t) for f in findings for t in (f.get("extra_on_b") or [])]
    roles = sorted({f["role"] for f in findings if f.get("role")})
    texts = missing + extra or [str(f.get("text") or "") for f in findings]
    screens = {(r["story"], r["step"], r["phase"], r.get("k", 0)) for r in members}
    reasons = " ".join(reason for r in members for reason in r.get("reasons") or [])
    base = {"clusters": {cluster["id"]}, "priority": cluster["priority"], "screens": screens,
            "templates": {r["template"] for r in members if r.get("template")}, "classes": {r["class"] for r in members},
            "triage": "fix", "where": "port", "symbols": [], "obligations": set(), "parent": None}

    def one(kind: str, subject: str, said: str, where: str = "port", triage: str = "fix", symbols=(), obligations=(), found=screens) -> dict:
        # every set is the cause's own: the causes of one cluster (one per place) must not hold one another's
        return {**base, "clusters": set(base["clusters"]), "templates": set(base["templates"]), "classes": set(base["classes"]),
                "id": cause_id(kind, subject), "kind": kind, "subject": subject, "title": said, "where": where,
                "triage": triage, "symbols": list(dict.fromkeys(symbols)), "obligations": set(obligations), "screens": set(found),
                "evidence": f"{measure}/{code}: {said}"}

    spec_sym = [f"spec#screen.{template}"] if template else []
    rust_sym = ["rust#specte-model::widgets_of", "rust/board/device/src/session/panel.rs"]

    def ui(*roles: str) -> set:
        """The obligations of the template's rows named."""
        return {o for r in roles for o in (inv.ui.get((template, r)) or [])}
    if measure in ("security", "semantic") and any("Traceback" in t or "Something unexpected happened" in t for t in texts):
        return [one("legacy_failure", "traceback", "the legacy's simulator fails: a traceback on its alert; not the port's", "legacy", "record")]
    if any("Firmware version unknown" in t for t in texts):
        return [one("legacy_environment", "firmware-version",
                    "the legacy's simulator reports a commit the device does not know: its environment", "legacy", "record")]
    if any(re.search(r"#[0-9a-fA-F]{6}", t) for t in texts) or (template == "pin" and any(t.startswith("using ") for t in texts)):
        return [one("legacy_markup", f"{template}:{roles[:1] or 'subtitle'}", f"{template}: the legacy shows the colour marks of its theme as text ({texts[0][:40]!r}); the port leaves them out",
                    "legacy", "record", symbols=spec_sym, obligations=ui(*roles))]
    if findings and all(f.get("decides") is False for f in findings):
        said = {"pixels": "pixels differ beyond the budget, where the pixels do not decide", "legibility": "text that does not stand out, reported",
                "capture": "content drawn at random, left out of the comparison"}.get(measure, title[:90])
        return [one("reported", f"{measure}:{code}", said, "tooling", "note")]
    if measure == "tree" and code == "drawn_twice":
        return [one("drawn_twice", template, f"port: {template} draws a control of its bar at two places (one hides something)",
                    symbols=rust_sym + spec_sym, obligations=ui("close", "menubtn"))]
    if measure in ("security", "semantic") and code in ("texts", "security_template") and missing and extra:
        if sorted(_words(t) for t in missing) == sorted(_words(t) for t in extra):
            return [one("wording", f"{template}:{texts[0][:40]}", f"{template}: the same words, broken into lines or punctuated another way",
                        "port", "record", symbols=spec_sym)]
        if sorted(_words(_icons(t)) for t in missing) == sorted(_words(_icons(t)) for t in extra):
            return [one("icon", f"{template}:{_icons(texts[0])[:30]}", f"{template}: the words are the same; an icon (a symbol of LVGL) is drawn "
                        "on the legacy and not on the port", "port", "record", symbols=spec_sym)]
    if any("{{" in t for t in texts):
        return [one("placeholder", f"{template}:{texts[0][:40]}", f"port: a value is not put into the text of {template} ({texts[0][:40]!r})",
                    symbols=["rust/board/device/src/session/panel.rs"] + spec_sym)]
    if template and len(roles) == 1 and roles[0] in inv.rows_not_drawn(template):
        role = roles[0]
        return [one("row_not_drawn", f"{template}.{role}", f"port: {template} does not draw its row `{role}` ({inv.rows_not_drawn(template)[role]})",
                    symbols=rust_sym + spec_sym + [f"spec#screen.{template}.row.{role}"], obligations=ui(role))]
    if code == "does_not_repeat":
        by_design = {"pin": "the keypad is shuffled at every screen (src/gui/screens/input.py: a shuffled keypad)",
                     "mnemonic_new": "the story makes a new key at each run: the words are new at each capture",
                     "mnemonic_export": "the story makes a new key at each run: the words are new at each capture",
                     "xpub": "the story derives a key from a secret made at each run",
                     "wallet_address": "the wallet's keys are made at each run: the address is new at each capture",
                     "bip85_mnemonic": "the words derived are new at each run"}
        if template in by_design:
            return [one("random_by_design", f"{template}:shuffle-or-fresh-secret", f"{template}: two captures of one implementation "
                        f"that differ, by design: {by_design[template]}", "tooling", "record",
                        symbols=[f"spec#screen.{template}"])]
        return [one("does_not_repeat", f"{template}:{(texts[0] if texts else '')[:30]}", f"{template}: two captures of one implementation "
                    f"that differ, and nothing in the story says why: to look at", "tooling", "review")]
    if template and len(roles) == 1 and roles[0] in inv.rows_unreached(template):
        role = roles[0]
        return [one("row_unreached", f"{template}.{role}",
                    f"port: {template}'s row `{role}` is unreached in the port's inventory ({inv.rows_unreached(template)[role]}): "
                    "nothing draws it where the stories go, and no obligation tracks it",
                    symbols=rust_sym + spec_sym + [f"spec#screen.{template}.row.{role}"], obligations=ui(role))]
    if measure == "tree" and code.startswith("text_only_on_"):
        side = code[-1]
        what = roles[0] if roles else texts[0][:30]
        if side == "a":
            said, where_, triage = f"{template}: a text the legacy draws and the port does not (`{what}`): {texts[0][:50]!r}", "port", "fix"
            if roles == ["words"]:
                said, where_, triage = f"{template}: the legacy shows a word drawn at random ({texts[0]!r}) that the port leaves out", "legacy", "record"
        else:
            said, where_, triage = f"{template}: a text the port draws and the legacy does not (`{what}`): {texts[0][:50]!r}", "port", "review"
        return [one("text_only_" + side, f"{template}:{what}", said, where_, triage, rust_sym + spec_sym, ui(*roles))]
    if measure == "layout" and code == "font_size":
        return [one("font", "all", "the letters of the port are another size at the same nominal size", symbols=rust_sym)]
    if measure == "color":
        rgb = findings[0].get("rgb") if findings else None
        token, _ = inv.nearest_color(rgb) if rgb else (None, 0)
        return [one("theme_color", f"{rgb}", f"a colour without a counterpart: {rgb} on a (nearest the theme's `{token}`)",
                    symbols=["spec#theme.colors"] + spec_sym)]
    if measure == "legibility":
        side = findings[0].get("side") if findings else "a"
        return [one("contrast", f"{side}", f"the text of the {'legacy' if side == 'a' else 'port'} does not stand out from its background (its own theme)",
                    "legacy" if side == "a" else "port", "record" if side == "a" else "fix", symbols=spec_sym)]
    if measure == "security" and (code.startswith("field:") or code == "qr"):
        what = code[6:] if code.startswith("field:") else "code on the screen"
        return [one("field", f"{template}:{what}", f"{template}: the {what} is not the same on the two screens", symbols=spec_sym
                    + [s["rust"] for s in inv.rust_of(template)[:1]])]
    if measure in ("security", "semantic") and code == "buttons":
        said = sorted(set(t.strip() for t in (missing or extra)))
        return [one("controls", f"{template}:{'missing' if missing else 'extra'}", f"{template}: the controls are not the same: "
                    f"{'the legacy has' if missing else 'the port has'} {said}", symbols=spec_sym,
                    obligations=ui(*(r for r in ("prev", "next", "menubtn", "close", "cancel", "confirm") if any(r in t for t in said))))]
    if template == "pin" and any(re.fullmatch(r"[a-z]{3,10}", t.strip()) for t in missing):
        return [one("anti_phishing_words", "pin.words", "pin: the legacy shows the words it draws at random (anti-phishing); the port does not",
                    symbols=rust_sym + spec_sym + ["spec#screen.pin.row.words"], obligations=ui("words"))]
    if measure in ("security", "semantic") and code in ("texts", "security_template"):
        kind = "text_missing" if missing else "text_extra"
        return [one(kind, f"{template}:{(missing or extra)[0][:40]}", f"{template}: a text {'the legacy shows and the port does not' if missing else 'the port shows and the legacy does not'}: "
                    f"{(missing or extra)[0][:60]!r}", symbols=spec_sym, obligations=ui(*roles))]
    if measure == "layout":
        out = []
        for r in members:
          for item in (r.get("layout") or {}).get("items", []):
            if item.get("status") != code:
                continue
            side = item.get("a") or item.get("b") or {}
            bbox = side.get("bbox")
            if not bbox:
                continue
            where_, signature = _place(bbox)
            found = {(r["story"], r["step"], r["phase"], r.get("k", 0))}
            what = "a line of text" if side.get("kind") == "ink" else "a block"
            status = {"moved": "at another place", "resized": "of another size", "a_only": "on the legacy and not on the port",
                      "b_only": "on the port and not on the legacy"}.get(code, code)
            cause = one("layout", f"{code}:{side.get('kind')}:{signature}", f"{what} {status}, {where_}",
                        symbols=spec_sym + [s["rust"] for s in inv.rust_of(template)[:1]] if template else [], found=found)
            if side.get("kind") == "ink":
                cause["parent"] = cause_id("font", "all")       # the letters are another size: lines break and stand elsewhere
            out.append(cause)
        return out or [one("layout", f"{code}:{template}", title[:110], symbols=spec_sym)]
    return [one("other", f"{measure}:{code}:{template}", title[:110], symbols=spec_sym, obligations=ui(*roles))]


def _merge(cause: dict, more: dict) -> None:
    # a new set each, never `|=`: what the cause held may be read by another, and is not changed under it
    for k in ("clusters", "screens", "templates", "classes", "obligations"):
        cause[k] = cause[k] | more[k]
    cause["priority"] = min(cause["priority"], more["priority"])
    cause["symbols"] = list(dict.fromkeys(cause["symbols"] + more["symbols"]))
    cause["parent"] = cause["parent"] or more.get("parent")


def attribute(records: list[dict], clusters: list[dict], inv: Inventories | None = None) -> dict:
    """Every cluster under its causes; a cause is one id for what is one thing over many
    clusters, and counts a screen once."""
    inv = inv or Inventories()
    causes: dict[str, dict] = {}
    of_cluster: dict[str, list[str]] = {}
    for c in clusters:
        keys = {(m["story"], m["step"], m["phase"], m.get("k", 0)) for m in c["members"]}
        members = [r for r in records if (r["story"], r["step"], r["phase"], r.get("k", 0)) in keys]
        if not members:
            continue
        found = causes_of(c, members, inv)
        of_cluster[c["id"]] = []
        for one in found:
            of_cluster[c["id"]].append(one["id"])
            if one["id"] in causes:
                _merge(causes[one["id"]], one)
            else:
                causes[one["id"]] = one
    order = {"fix": 0, "review": 1, "record": 2, "note": 3}
    listed = []
    for c in sorted(causes.values(), key=lambda c: (order.get(c["triage"], 9), c["priority"], -len(c["screens"]), c["id"])):
        listed.append({**c, "clusters": sorted(c["clusters"]), "templates": sorted(c["templates"]), "classes": sorted(c["classes"]),
                       "obligations": sorted(c["obligations"]), "screens": len(c["screens"]),
                       "stories": sorted({s for s, _, _, _ in c["screens"]}) if isinstance(next(iter(c["screens"]), None), tuple) else []})
    roots = {c["id"] if not c["parent"] else c["parent"] for c in listed if c["triage"] in ("fix", "review")}
    screens_to_fix = len({s for c in causes.values() if c["triage"] == "fix" for s in c["screens"]})
    return {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "causes": listed,
            "cluster_cause": of_cluster,
            "summary": {"causes": len(listed), **{f"{k}": sum(1 for c in listed if c["triage"] == k) for k in ("fix", "review", "record", "note")},
                        "roots": len(roots), "screens_to_fix": screens_to_fix,
                        "kinds": sorted({c["kind"] for c in listed})}}
