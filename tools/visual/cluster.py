"""The differences that are not accepted, grouped by what most likely causes them.

One screen has one class and may have findings of several measures (classify.findings). A
cluster is made of findings that look like one cause: the same measure, the same code, the
same screen of the spec and, for a text, the same text; for a colour, the same colour on any
screen. A cluster names an example to look at first, counts its screens and stories, and is
reconciled with what is already recorded before it is called new: the registry of known
divergences (tools/differential/known_divergences.json), the obligations of the port
(port/obligations.json), the stories that record a divergence (spec/stories/divergences_v1.json)
and the accepted divergences of the policy. A cluster that matches none of them is a candidate
for an issue; the atlas lists it, and whether to open one is a person's decision."""

from __future__ import annotations

import json
import re
from collections import Counter

from visual.classify import PRIORITIES
from visual.policy import ROOT, accepted_for, load_accepted

MEASURE_PRIORITY = {"security": 0, "capture": 1, "semantic": 2, "layout": 2, "legibility": 2, "pixels": 2,
                    "color": 3, "legibility_both": 3}
SHORT = {"a_only": "a thing on a and not on b", "b_only": "a thing on b and not on a", "moved": "moved",
         "resized": "resized", "font_size": "a line of text in another size of font"}


def _short(text: str, n: int = 60) -> str:
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= n else text[:n - 1] + "…"


def key_of(finding: dict, rec: dict) -> tuple:
    measure, code = finding["measure"], finding["code"]
    template = rec.get("template") or "-"
    if measure == "layout":
        for item in (rec.get("layout") or {}).get("items", []):
            if item["status"] == code:
                return ("layout", code, template, item.get("a", item.get("b", {})).get("kind", ""))
        return ("layout", code, template, "")
    if measure == "color":
        return ("color", tuple(finding.get("rgb", ())))
    if measure == "legibility":
        return ("legibility", template, finding.get("side"))
    if measure in ("security", "semantic"):
        if code.startswith("field:"):
            return (measure, code, template)
        if code in ("texts", "buttons", "button_order"):
            first = str((finding.get("missing_on_b") or finding.get("extra_on_b") or finding.get("a") or [""])[0])[:60]
            side = "missing_on_b" if finding.get("missing_on_b") else "extra_on_b"
            return (measure, code, template, first, side)
        if code == "security_template":
            first = str((finding.get("missing_on_b") or finding.get("extra_on_b") or [""])[0])[:60]
            return (measure, code, template, first)
        return (measure, code, template)
    if measure == "capture":
        return ("capture", code, template)
    if measure == "legibility_both":
        return ("legibility_both", template)
    if measure == "tree":
        return ("tree", code, template, finding.get("role") or str(finding.get("text", ""))[:40])
    return (measure, code, template)


def title_of(key: tuple, finding: dict, rec: dict) -> str:
    measure = key[0]
    template = rec.get("template") or "-"
    if measure == "layout":
        what = {"block": "a block (a button, a bar)", "ink": "a line of text"}.get(key[3], "a thing")
        box = ""
        for item in (rec.get("layout") or {}).get("items", []):
            if item["status"] == key[1] and (key[1] not in ("moved", "font_size", "resized") or "a" in item):
                b = item.get("a" if key[1] != "b_only" else "b")
                if b:
                    box = f" near {b['bbox']}"
                break
        if key[1] in ("a_only", "b_only"):
            return f"{template}: {what} on {key[1][0].upper()} and not on {'b' if key[1] == 'a_only' else 'a'}{box}"
        if key[1] == "font_size":
            return f"{template}: lines of text in another size of font"
        if key[1] == "moved":
            return f"{template}: {what} at another place"
        if key[1] == "resized":
            return f"{template}: {what} of another size"
        return f"{template}: {SHORT.get(key[1], key[1])}"
    if measure == "color":
        return f"a colour on any screen: {list(key[1])} on a"
    if measure == "legibility":
        return f"{template}: text that does not stand out on {key[2]}"
    if measure == "legibility_both":
        return f"{template}: text low in contrast on both (the legacy's own)"
    if measure in ("security", "semantic"):
        if key[1].startswith("field:"):
            return f"{template}: the {key[1][6:]} is not the same"
        if key[1] in ("texts", "buttons", "button_order", "security_template"):
            what = "a text" if key[1] == "texts" else "the controls"
            where = "shown on a and not on b" if key[-1] == "missing_on_b" else "shown on b and not on a"
            if key[1] == "button_order":
                return f"{template}: the controls in another order"
            if key[1] == "security_template":
                return f"{template} (security-critical screen): a text {where}: {_short(str(key[3]), 50)}"
            return f"{template}: {what} {where}: {_short(str(key[3]), 50)}"
        return f"{template}: {key[1]}"
    if measure == "capture":
        return f"{template}: content drawn at random (left out)"
    if measure == "tree":
        if key[1] == "drawn_twice":
            return f"{template}: an element drawn at two places (one hides something)"
        return f"{template}: a text drawn by a widget on {'a' if key[1].endswith('_a') else 'b'} only, unseen of the model: {_short(str(key[3]), 50)}"
    if measure == "pixels":
        return f"{template}: pixels differ beyond the budget" + ("" if finding.get("decides") else " (reported: not what decides here)")
    return " ".join(str(k) for k in key)


def cluster_id(key) -> str:
    """The id of a cluster: its key in small letters and dashes, and six signs of its digest: an id
    names one cluster, whatever two keys lose in the shortening (two texts in capitals alone were
    the same id before 2026-12-26)."""
    import hashlib

    slug = "-".join(re.sub(r"[^a-z0-9]+", "-", str(k).lower()).strip("-")[:28] for k in key).strip("-")[:64] or "cluster"
    return f"C-{slug}-{hashlib.sha1(repr([str(k) for k in key]).encode()).hexdigest()[:6]}"


def priorities(text: str) -> set[int]:
    """The priorities a command names: `0`, `0,2`, `0-2`."""
    out: set[int] = set()
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = (int(p) for p in part.split("-", 1))
            out.update(range(lo, hi + 1))
        elif part:
            out.add(int(part))
    return out


def cluster(records: list[dict], accepted: list[dict] | None = None) -> list[dict]:
    """The clusters of the findings of `records`, most important first.

    A finding is *deciding* on a screen when it is why that screen has its class. A cluster's
    priority is the most severe class its finding decided; a finding that decided nothing on
    any screen (the pixels under a policy where they do not decide, a colour under a class
    that a layout difference decided) is a P3 cluster: there to be seen, not to be triaged."""
    accepted = load_accepted() if accepted is None else accepted
    groups: dict[tuple, dict] = {}
    for rec in records:
        if rec.get("class") in ("EXACT_MATCH", "WITHIN_TOLERANCE") and not rec.get("findings"):
            continue
        for finding in rec.get("findings") or []:
            key = key_of(finding, rec)
            g = groups.setdefault(key, {"key": [list(k) if isinstance(k, tuple) else k for k in key],
                                        "records": [], "screens": set(), "classes": Counter(), "deciding": Counter(),
                                        "stories": set(), "details": Counter(), "measure": finding["measure"],
                                        "code": finding["code"]})
            screen = (rec["story"], rec["step"], rec.get("phase"), rec.get("k", 0))
            if screen in g["screens"]:        # a screen with sixty lines off is one screen, said once
                continue
            g["screens"].add(screen)
            g["records"].append(rec)
            g["classes"][rec["class"]] += 1
            codes = rec.get("codes") or []
            if finding["code"] in codes and not (finding["measure"] == "semantic" and "security_template" in codes):
                g["deciding"][rec["class"]] += 1
            g["stories"].add(rec["story"])
            g["details"][_short(finding["detail"], 160)] += 1
            g["title"] = title_of(key, finding, rec)
    out = []
    for key, g in groups.items():
        if g["measure"] == "security" and (g["code"].startswith("field:") or g["code"] == "qr"):
            priority = 0
        elif g["deciding"]:
            priority = min(3, min(PRIORITIES[c] for c in g["deciding"]))
        else:
            priority = 3
        example = sorted(g["records"], key=lambda r: (PRIORITIES[r["class"]], r["story"], r["step"]))[0]
        classes = set(g["classes"])
        entry = None if classes == {"ACCEPTED_DIVERGENCE"} else \
            accepted_for(accepted, example["class"], [g["code"]], example.get("kind"), example.get("template"), example["story"])
        out.append({
            "id": cluster_id(key),
            "priority": priority, "measure": g["measure"], "code": g["code"], "title": g["title"],
            "screens": len(g["records"]), "decided": sum(g["deciding"].values()),
            "stories": sorted(g["stories"]),
            "classes": dict(g["classes"]), "details": [d for d, _ in g["details"].most_common(3)],
            "example": {"story": example["story"], "step": example["step"], "phase": example["phase"],
                        "k": example.get("k", 0), "triplet": example.get("triplet"), "class": example["class"]},
            "members": [{"story": r["story"], "step": r["step"], "phase": r["phase"], "k": r.get("k", 0),
                         "class": r["class"], "template": r.get("template")} for r in g["records"]],
            "accepted": ({"id": entry["id"], "reference": entry["reference"]} if entry else None),
        })
    out.sort(key=lambda c: (c["priority"], -c["decided"], -c["screens"], c["title"]))
    if len({c["id"] for c in out}) != len(out):
        raise ValueError("two clusters with one id")
    return out


# ------------------------------------------------------------ what is already recorded
def _records() -> tuple[list, list, list]:
    known = json.loads((ROOT / "tools" / "differential" / "known_divergences.json").read_text())
    obligations = json.loads((ROOT / "port" / "obligations.json").read_text()).get("obligations", [])
    divs = []
    path = ROOT / "spec" / "stories" / "divergences_v1.json"
    if path.is_file():
        divs = json.loads(path.read_text())
        divs = divs.get("stories", divs) if isinstance(divs, dict) else divs
    return known, obligations, divs


def reconcile(clusters: list[dict], records: list[dict] | None = None,
              sources: tuple[list, list, list] | None = None) -> list[dict]:
    """For each cluster, what is already recorded, and whether that is a decision.

    A record *names* a cluster when it is about the screen or the story: an obligation of the
    renderer about the spec's screen (`UI.<screen>....`), an obligation of a divergence or a
    story of the divergences that names one of the cluster's stories. Such a record says the
    difference is known and open: the status is `recorded, open`. Nothing else is a decision:
    the known divergences of `tools/differential/known_divergences.json` are about behaviour
    (a verdict under a tag), and the stand-ins are about what other tools cannot see on a
    story; both are shown as related, and neither accepts a look. A cluster is `accepted`
    only through `accepted-divergences.json`, which is a person's decision with its
    reference, and `new` when nothing names it. Nothing is matched on words of a title: a
    word like "text" is in everything, and a match that means nothing is worse than none. A
    record of one story does not name a cluster of a hundred: it has to name half of them."""
    known, obligations, divs = sources if sources else _records()
    tags: dict[str, set[str]] = {}
    for story_file in (ROOT / "spec" / "stories").glob("*.json"):
        try:
            doc = json.loads(story_file.read_text())
        except ValueError:
            continue
        items = doc.get("stories", doc) if isinstance(doc, dict) else doc
        for st in items if isinstance(items, list) else []:
            if isinstance(st, dict) and st.get("id"):
                tags[st["id"]] = {str(t) for t in st.get("tags", [])}

    def names(text: str, stories: list[str]) -> bool:
        return any(re.search(rf"(?<![\w.]){re.escape(s)}(?![\w.])", text) for s in stories)

    for c in clusters:
        story_tags = set().union(*(tags.get(s, set()) for s in c["stories"])) if c["stories"] else set()
        screens = {m.get("template") for m in c["members"] if m.get("template")}
        naming, related = [], []
        for d in known:
            tag = (d.get("when") or {}).get("tag")
            if tag and tag in story_tags:
                related.append({"where": "known divergence of behaviour on these stories", "id": d.get("id"),
                                "state": d.get("state"), "reference": d.get("reference")})
        for o in obligations:
            oid, category = o.get("id", ""), o.get("category")
            text = json.dumps(o, ensure_ascii=False)
            if category == "renderer" and (any(oid.split(".")[1:2] == [t] for t in screens)
                                           or any(f"`{t}`" in (o.get("title") or "") for t in screens)):
                naming.append({"where": "obligation of the renderer on this screen", "id": oid,
                               "state": o.get("status"), "title": _short(o.get("title", ""), 110)})
            elif category == "divergence" and 2 * sum(bool(names(text, [s])) for s in c["stories"]) >= len(c["stories"]):
                naming.append({"where": "obligation of a divergence on these stories", "id": oid,
                               "state": o.get("status"), "title": _short(o.get("title", ""), 110)})
            elif any(oid.endswith("." + s) for s in c["stories"]):
                related.append({"where": "stand-in: what the other tools cannot see on a story", "id": oid,
                                "state": o.get("status"), "title": _short(o.get("title", ""), 110)})
        for d in divs:
            did = d.get("id") if isinstance(d, dict) else None
            if did and did in c["stories"] and 2 * len(set(c["stories"]) & {x.get("id") for x in divs}) >= len(c["stories"]):
                naming.append({"where": "story of the divergences", "id": did, "state": d.get("state"),
                               "title": _short(d.get("title", ""), 110)})
        c["known"] = naming[:6]
        c["related"] = related[:6]
        if c.get("accepted"):
            c["status"] = "accepted"
        elif naming:
            c["status"] = "recorded, open"
        else:
            c["status"] = "new"
    return clusters


def summary(clusters: list[dict], records: list[dict]) -> dict:
    count = Counter(r["class"] for r in records)
    return {"screens": len(records), "stories": len({r["story"] for r in records}),
            "classes": dict(count),
            "clusters": len(clusters),
            "clusters_by_priority": dict(Counter(f"P{c['priority']}" for c in clusters)),
            "clusters_by_status": dict(Counter(c["status"] for c in clusters))}
