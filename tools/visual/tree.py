"""The elements of a screen: what each implementation instantiated, said in the words of the spec.

Three things are told apart for a screen. The model is what the device says of it (its title,
its texts, its buttons); the elements are the widgets instantiated, each with its box; the
pixels are what was drawn. The measures of the pixels say that something stands at another
place; the elements say what. The elements say what is instantiated, not what is seen: the
port tells a label wrapped over lines with a box of no height, and draws it (seen on
2026-12-26, an alert's message); so nothing here is concluded of a box of no size.

The two sides tell their elements their own way: the legacy by the LVGL objects the trace of
the simulator walks (`btn`, `label`, the class of a widget), the port by what its renderer
holds (`button`, `label`, a key of a keypad). Both are read here into the vocabulary of the
spec: the `type` of the rows of `spec/screens.json`, which are the widget types of
`port/rendered.json`. Each element is then given the role of the spec row whose box holds it,
so that a difference is said of a role: `policy` is not drawn on the port; `title` stands
lower on the legacy.
"""
from __future__ import annotations

import numpy as np

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORT_TYPES = {"label": "label", "button": "btn", "switch": "sw", "area": "ta", "key": "btnm",
              "qr": "qrcode", "arc": "arc", "mbox": "mbox", "page": "page"}
CONTAINERS = ("page", "cont", "obj", "img")
HOLDERS = ("table", "btnm", "page")       # one object on a side that holds many elements on the other
NOT_TEXT = ("qrcode", "btnm", "key")      # what is drawn is not a text: a code, a keypad
NEAR_PX = 160
_ROWS: dict = {}


def spec_rows(template: str | None) -> list[dict]:
    """The rows of a template of the spec: role, type, box, the text it is given."""
    if template not in _ROWS:
        screens = json.loads((ROOT / "spec" / "screens.json").read_text())["screens"]
        rows = (screens.get(template) or {}).get("widgets") or []
        _ROWS[template] = [{"role": r.get("role"), "type": r.get("type"), "box": r.get("box"), "text": r.get("text")}
                           for r in rows]
    return _ROWS[template]


def legacy_type(kind: str) -> str:
    k = kind.lower()
    if "qrcode" in k:
        return "qrcode"
    if "keyboard" in k or k == "btnm":
        return "btnm"
    if "table" in k:
        return "table"
    return k


def _text(value) -> str | None:
    if value is None:
        return None
    cells = value if isinstance(value, list) else [value]
    out = [str(c).strip() for c in cells if c not in (None, "", False)]
    return "\n".join(out) or None


def _inside(inner: list, outer: list, tol: int = 2) -> bool:
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[0] + inner[2] <= outer[0] + outer[2] + tol and inner[1] + inner[3] <= outer[1] + outer[3] + tol)


def _center(box: list) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def _role_of(node: dict, rows: list[dict]) -> str | None:
    """The role of the spec row of the same type whose box holds the element's centre."""
    cx, cy = _center(node["box"])
    best = None
    for row in rows:
        if row["box"] is None or row["type"] != node["type"]:
            continue
        x, y, w, h = row["box"]
        if x <= cx <= x + w and y <= cy <= y + h and (best is None or (w * h) < (best[1][2] * best[1][3])):
            best = (row["role"], row["box"])
    return best[0] if best else None


def normalize(nodes: list[dict] | None, side: str, template: str | None) -> list[dict]:
    """The elements of one side, in the words of the spec, in reading order."""
    rows = spec_rows(template)
    out = []
    for w in nodes or []:
        if not isinstance(w, dict) or not w.get("box") or None in w["box"]:
            continue
        if side == "b":
            kind = PORT_TYPES.get(w.get("kind", ""), w.get("kind", "").lower())
            size = w.get("size")
        else:
            kind = legacy_type(w.get("kind", ""))
            size = w.get("size")
            m = re.search(r"(\d+)$", w.get("font") or "")
            size = int(m.group(1)) if size is None and m else size
        if kind in CONTAINERS and not w.get("text"):
            continue
        drawn = w.get("text")
        if side == "b" and kind == "sw":
            drawn = None                  # a switch says what a tap does (its action); it draws no text
        node = {"type": kind, "role": None, "box": [int(v) for v in w["box"][:4]], "text": _text(drawn)}
        if w.get("hidden"):
            node["hidden"] = True
        if w.get("ina"):
            node["off"] = True
        if w.get("on") is not None:
            node["on"] = bool(w["on"])
        if size:
            node["size"] = size
        out.append(node)
    # a table, a page: one object on a side, a line an element on the other
    lines = []
    for n in out:
        parts = (n.get("text") or "").split("\n") if n["type"] in ("table", "page") else [n.get("text")]
        if len(parts) > 1:
            step = n["box"][3] / len(parts)
            for k, part in enumerate(parts):
                lines.append({**n, "box": [n["box"][0], round(n["box"][1] + k * step), n["box"][2], round(step)], "text": part})
        else:
            lines.append(n)
    out = lines
    # the caption of a button is a label of its own on the legacy: said of the button
    buttons = [n for n in out if n["type"] == "btn"]
    for label in [n for n in out if n["type"] == "label"]:
        for button in buttons:
            if _inside(label["box"], button["box"]):
                button["text"] = button.get("text") or label.get("text")
                button.setdefault("size", label.get("size"))
    out = [n for n in out if not (n["type"] == "label" and any(_inside(n["box"], b["box"]) for b in buttons))]
    for n in out:
        n["role"] = _role_of(n, rows)
    return sorted(out, key=lambda n: (round(n["box"][1] / 8), n["box"][0], n["box"][1]))


def key_(text: str | None) -> str:
    return re.sub(r"\s+", "", text or "")


def _same_text(a: str | None, b: str | None) -> bool:
    fold = lambda t: re.sub(r"\s+", " ", (t or "")).strip().casefold()
    return fold(a) == fold(b)


def _gap(a: dict, b: dict) -> tuple[int, int, int, int]:
    return b["box"][0] - a["box"][0], b["box"][1] - a["box"][1], b["box"][2] - a["box"][2], b["box"][3] - a["box"][3]


def _say(node: dict) -> dict:
    said = {"role": node["role"], "type": node["type"], "box": node["box"]}
    if node.get("text"):
        said["text"] = node["text"][:80]
    for key in ("hidden", "off", "on", "size"):
        if node.get(key) is not None:
            said[key] = node[key]
    return said


def _pair(a: dict, b: dict) -> dict:
    said = _say(a)
    said.update(dict(zip(("dx", "dy", "dw", "dh"), _gap(a, b))))
    if not _same_text(a.get("text"), b.get("text")):
        said["text_b"] = (b.get("text") or "")[:80]
    if b.get("hidden"):
        said["hidden_b"] = True
    for key in ("on", "size"):
        if a.get(key) != b.get(key) and (a.get(key) is not None or b.get(key) is not None):
            said[f"{key}_a"], said[f"{key}_b"] = a.get(key), b.get(key)
    return said


def _overlaps(x: dict, y: dict) -> bool:
    ix = max(0, min(x["box"][0] + x["box"][2], y["box"][0] + y["box"][2]) - max(x["box"][0], y["box"][0]))
    iy = max(0, min(x["box"][1] + x["box"][3], y["box"][1] + y["box"][3]) - max(x["box"][1], y["box"][1]))
    least = min(x["box"][2] * x["box"][3], y["box"][2] * y["box"][3])
    return least > 0 and ix * iy / least >= 0.6


def duplicates(nodes: list[dict]) -> tuple[list[dict], set[int]]:
    """One element drawn at two places on one side (a button at its row of the spec and again
    where another row is): one of the two hides something. Said with the elements it takes,
    which are no one side's alone. Said of controls and of the rows of the spec only: a word
    twice in a recovery phrase, a caption twice in a list of settings, is content."""
    out, taken = [], set()
    for i, a in enumerate(nodes):
        for j, b in enumerate(nodes):
            if j <= i or a["type"] != b["type"] or a["box"] == b["box"] or not _same_text(a.get("text"), b.get("text")):
                continue
            if a.get("text") is None or not (a.get("role") or a["type"] == "btn"):
                continue
            pair = {"type": a["type"], "text": a["text"][:40], "boxes": [a["box"], b["box"]]}
            if pair not in out:
                out.append(pair)
            taken.update((i, j))
    return out, taken


INK = 48                                                # a channel's distance from the box's own ground


def shows_ink(img, box: list) -> bool:
    """Is anything drawn in this box of the screen? An element may be instantiated and not seen
    (the words of a PIN screen before a digit is typed): what is not seen is not said."""
    if img is None:
        return False
    x, y, w, h = [int(round(v)) for v in box]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(img.shape[1], x + w), min(img.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return False
    crop = img[y0:y1, x0:x1].reshape(-1, img.shape[-1]).astype("int16")
    far = (abs(crop - np.median(crop, axis=0)).max(axis=1) > INK)
    return bool(far.any())


def unsaid(fact: dict, semantic: list[dict] | None) -> list[dict]:
    """Of the elements one side has and the other has not, those that draw a text no other
    element draws on the other side: the model may say the same on both (the port says of its
    screen an address it does not draw), so the comparison of the snapshots could not see it.
    What that comparison already says of the texts (`semantic`) is not said twice. A keypad is
    drawn by one object on the legacy and key by key on the port: not a text. A field of the
    policy's security-critical kinds is named."""
    from visual.semantics import FIELD_PATTERNS, key

    said = {"a": set(), "b": set()}
    for d in semantic or []:
        said["a"].update(key(t) for t in d.get("missing_on_b") or [])
        said["b"].update(key(t) for t in d.get("extra_on_b") or [])
    out = []
    for side in ("a", "b"):
        for n in fact[f"only_{side}"]:
            text = n.get("text") or ""
            if not key(text) or n["type"] in NOT_TEXT or key(text) in said[side]:
                continue
            out.append({"side": side, "role": n.get("role"), "type": n["type"], "box": n["box"], "text": text,
                        "field": next((name for name, pattern in FIELD_PATTERNS.items() if pattern.search(text)), None)})
    return out


def diff(a_nodes: list[dict] | None, b_nodes: list[dict] | None, template: str | None) -> dict | None:
    """The elements of the two sides matched: by text, then by role, then by kind and place."""
    if a_nodes is None or b_nodes is None:
        return None
    a, b = normalize(a_nodes, "a", template), normalize(b_nodes, "b", template)
    matched, used_a, used_b = [], set(), set()

    def nearest(x: dict, same) -> tuple[float, int] | None:
        best = None
        for j, y in enumerate(b):
            if j in used_b or not same(x, y):
                continue
            d = sum((p - q) ** 2 for p, q in zip(_center(x["box"]), _center(y["box"]))) ** 0.5
            if best is None or d < best[0]:
                best = (d, j)
        return best

    def near(x: dict, y: dict) -> bool:
        """The same text to begin with (a message cut short on one side), at the same place."""
        p, q = key_(x.get("text")), key_(y.get("text"))
        return bool(p) and bool(q) and p[:24] == q[:24] and x["type"] == y["type"]

    # the text first: a role is where the spec puts a row, and the legacy puts its controls
    # where the legacy puts them, so a role falls on the control next to it (mnemonic_export:
    # `save_sd` on 'Show as QR code'). Two elements of one role that say another thing are
    # paired after the texts, and said to say another thing (text_b).
    passes = (("text", lambda x, y: bool(x.get("text")) and _same_text(x["text"], y["text"]), None),
              ("role", lambda x, y: bool(x.get("role")) and x.get("role") == y.get("role"), None),
              ("near", near, None),
              ("kind", lambda x, y: x["type"] == y["type"], NEAR_PX))
    for how, same, limit in passes:
        for i, x in enumerate(a):
            if i in used_a:
                continue
            best = nearest(x, same)
            if best is not None and (limit is None or best[0] <= limit):
                pair = _pair(x, b[best[1]])
                pair["by"] = how
                matched.append(pair)
                used_a.add(i)
                used_b.add(best[1])
    twice_a, over_a = duplicates(a)
    twice_b, over_b = duplicates(b)
    # what one side draws inside what the other side has as one object (a table, a keypad) is
    # the content of that object: said of neither side alone
    held = 0
    for x, x_used, y, y_used, y_over in ((a, used_a, b, used_b, over_b), (b, used_b, a, used_a, over_a)):
        holders = [i for i in range(len(x)) if i not in x_used and x[i]["type"] in HOLDERS]
        for j in range(len(y)):
            if j in y_used or j in y_over:
                continue
            hit = next((i for i in holders if _inside(y[j]["box"], x[i]["box"], 4)), None)
            if hit is not None:
                x_used.add(hit)
                y_used.add(j)
                held += 1
    return {"a": len(a), "b": len(b),
            "matched": sorted(matched, key=lambda m: (m["box"][1], m["box"][0])),
            "only_a": [_say(x) for i, x in enumerate(a) if i not in used_a and i not in over_a],
            "only_b": [_say(y) for j, y in enumerate(b) if j not in used_b and j not in over_b],
            "held": held, "twice_a": twice_a, "twice_b": twice_b}
