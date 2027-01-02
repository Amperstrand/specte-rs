"""The behavioural catalogue of an upstream wallet: its schema, its ids, its validation and its drift.

A catalogue is one JSON file per wallet (``spec/catalogue/<wallet>.json``), written by
``tools/wallets/run.py inventory --write`` from the upstream sources at the pin of the wallet's
card (``spec/catalogue/wallets.json``). It says what the upstream *can* do, read by its AST:
nothing in it comes from the Rust implementation or from the spec of this repository. What this
repository does with it is the evidence file (``coverage.py``): which stories and recordings
reach which records.

The schema is ``wallet-catalogue/1``. It is validated by code (``validate``), as every format of
this tree is: there is no JSON schema file and no schema library.

Records and their ids (stable logical ids; a symbol, a view, a control, a setting and a security
candidate carry their source location and a fingerprint of their source text, so that a
regenerated catalogue can be diffed by id; a transition and a capability are told by their id,
which is a hash of what they say, and by their content):

============  ================================  ==========================================
collection   id                                 what one record says
============  ================================  ==========================================
modules      (path)                             digest and line count of a source file
symbols      sym:<path>#<qualname>             a class, a function or a method
views        view:<Class>                      a screen, page or view the source defines
controls     ctl:<View>:<slug>[#n]             one actionable control of a view
transitions  tr:<hash8>                        an edge: view, action, the view it leads to
capabilities cap:<menu/path>[#n]              a menu item, with the path of labels to it
settings     set:<name>                        a setting, its default and its choices
security     sec:<path>#<line>:<kind>          a place the source decides something of security
strings      (path group, [line, kind, text])  a literal a user can read, with its kind, grouped by file
============  ================================  ==========================================

A security record is a *candidate*: it is found by a named rule (``rule``), and it is not a
reviewed semantic contract until someone reviews it (``status``). A transition is what the
source says statically (a ``return`` of a destination, a page a handler opens); what a device
does is observed, never read from here.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "wallet-catalogue/1"
CARDS_SCHEMA = "wallet-cards/1"
CARDS_FILE = ROOT / "spec" / "catalogue" / "wallets.json"
CATALOGUE_DIR = ROOT / "spec" / "catalogue"

COLLECTIONS = ("modules", "symbols", "views", "controls", "transitions", "capabilities", "settings", "security", "strings")
COUNTED = ("modules", "symbols", "views", "controls", "transitions", "capabilities", "settings", "security", "strings")
# what a transition may lead to besides a view
SPECIAL_TARGETS = {"home", "back", "exit", "stay", "pop", "unknown"}
FP = re.compile(r"^[0-9a-f]{16}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
PREFIX = {"symbols": "sym:", "views": "view:", "controls": "ctl:", "transitions": "tr:",
          "capabilities": "cap:", "settings": "set:", "security": "sec:"}


# --------------------------------------------------------------------------- ids and slugs
def slug(text: str) -> str:
    """A label as a stable id fragment: lower case, words joined by '-', nothing else."""
    s = re.sub(r"[^0-9A-Za-z]+", "-", text.strip()).strip("-").lower()
    return s or "x"


def sym_id(path: str, qualname: str) -> str:
    return f"sym:{path}#{qualname}"


def view_id(name: str) -> str:
    return f"view:{name}"


def ctl_id(view: str, label: str, n: int = 1) -> str:
    base = f"ctl:{view.split(':', 1)[1] if ':' in view else view}:{slug(label)}"
    return base if n <= 1 else f"{base}#{n}"


def tr_id(source: str, view: str, action: str, target: str) -> str:
    """An id that survives a shift of lines: a hash of the file, the views and the action."""
    h = hashlib.sha256(f"{source}|{view}|{action}|{target}".encode()).hexdigest()[:8]
    return f"tr:{h}"


def sec_id(path: str, line: int, kind: str) -> str:
    p = re.sub(r"[^0-9A-Za-z.]+", "-", path).strip("-")
    return f"sec:{p}#{line}:{kind}"


def cap_id(menu_path: list[str]) -> str:
    return "cap:" + "/".join(slug(p) for p in menu_path)


# --------------------------------------------------------------------------- the cards
def load_cards(path: Path = CARDS_FILE) -> dict:
    cards = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = validate_cards(cards)
    if problems:
        raise ValueError("the cards file does not validate: " + "; ".join(problems))
    return cards


CARD_KEYS = ("repository", "commit", "tag", "license", "language", "ui_toolkit", "inputs", "display",
             "host_links", "sources", "profile", "pin_named_in")


def validate_cards(cards: dict) -> list[str]:
    out = []
    if cards.get("schema") != CARDS_SCHEMA:
        out.append(f"cards: schema is {cards.get('schema')!r}, not {CARDS_SCHEMA!r}")
    wallets = cards.get("wallets")
    if not isinstance(wallets, dict) or not wallets:
        return out + ["cards: no wallets"]
    profiles = set()
    for wallet, card in wallets.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", wallet):
            out.append(f"cards: {wallet!r} is not a wallet id")
        for key in CARD_KEYS:
            if key not in card:
                out.append(f"cards: {wallet} has no {key}")
        if not HEX40.fullmatch(str(card.get("commit", ""))):
            out.append(f"cards: {wallet}: commit is not a 40-hex sha")
        if not str(card.get("repository", "")).startswith("https://github.com/"):
            out.append(f"cards: {wallet}: repository is not an https github url")
        if card.get("profile") in profiles:
            out.append(f"cards: two wallets share the profile {card.get('profile')}")
        profiles.add(card.get("profile"))
        if not card.get("pin_named_in"):
            out.append(f"cards: {wallet}: no place names its pin")
    return out


# --------------------------------------------------------------------------- a new catalogue
def new_catalogue(wallet: str, card: dict, comment: str) -> dict:
    """The envelope of a catalogue, before the profile fills the collections."""
    cat = {
        "$comment": comment,
        "schema": SCHEMA,
        "wallet": wallet,
        "upstream": {k: card[k] for k in ("repository", "commit", "tag", "license", "language", "ui_toolkit",
                                          "inputs", "display", "host_links", "sources")},
        "counts": {},
    }
    for name in COLLECTIONS:
        cat[name] = []
    return cat


def count_strings(cat: dict) -> int:
    """The strings are grouped by module; what is counted is the literals."""
    return sum(len(g["strings"]) for g in cat.get("strings", []))


def recount(cat: dict) -> dict:
    cat["counts"] = {name: (count_strings(cat) if name == "strings" else len(cat.get(name, []))) for name in COUNTED}
    return cat["counts"]


# --------------------------------------------------------------------------- validation
def _fingerprinted(record: dict) -> bool:
    fp = record.get("fingerprint")
    return isinstance(fp, str) and bool(FP.fullmatch(fp))


def validate(cat: dict, cards: dict | None = None) -> list[str]:
    """What is wrong with a catalogue, as lines; empty when it is well formed."""
    out = []
    if cat.get("schema") != SCHEMA:
        out.append(f"schema is {cat.get('schema')!r}, not {SCHEMA!r}")
    wallet = cat.get("wallet")
    if cards is not None:
        card = cards.get("wallets", {}).get(wallet)
        if card is None:
            out.append(f"wallet {wallet!r} has no card")
        else:
            up = cat.get("upstream", {})
            if up.get("commit") != card["commit"]:
                out.append(f"upstream pin drift: the catalogue names {up.get('commit')}, the card {card['commit']}")
            for key in ("repository", "tag", "license", "language"):
                if up.get(key) != card[key]:
                    out.append(f"upstream.{key} is {up.get(key)!r}, the card says {card[key]!r}")
    for name in COLLECTIONS:
        if name not in cat:
            out.append(f"collection {name} is missing")
    if out:
        return out
    counts = cat.get("counts", {})
    for name in COUNTED:
        n = count_strings(cat) if name == "strings" else len(cat[name])
        if counts.get(name) != n:
            out.append(f"counts.{name} says {counts.get(name)}, the file has {n}")
    ids: dict[str, dict[str, int]] = {}
    for name in ("symbols", "views", "controls", "transitions", "capabilities", "settings", "security"):
        seen: dict[str, int] = {}
        for rec in cat[name]:
            rid = rec.get("id")
            if not isinstance(rid, str) or not rid.startswith(PREFIX[name]):
                out.append(f"{name}: a record has no id of its own ({rid!r})")
            seen[rid] = seen.get(rid, 0) + 1
        for rid, n in seen.items():
            if n > 1:
                out.append(f"{name}: id {rid} appears {n} times")
        ids[name] = seen
    if out:
        return out
    symbols = ids["symbols"]
    views = ids["views"]
    controls = ids["controls"]
    for rec in cat["symbols"] + cat["views"] + cat["controls"]:
        if not _fingerprinted(rec):
            out.append(f"{rec['id']}: fingerprint is not 16 hex")
    for view in cat["views"]:
        if view.get("symbol") and view["symbol"] not in symbols:
            out.append(f"{view['id']}: symbol {view['symbol']} does not exist")
    for ctl in cat["controls"]:
        if ctl.get("view") not in views:
            out.append(f"{ctl['id']}: view {ctl.get('view')} does not exist")
        if ctl.get("handler") and ctl["handler"] not in symbols and not ctl["handler"].startswith("dynamic:"):
            out.append(f"{ctl['id']}: handler {ctl['handler']} does not exist")
        if not isinstance(ctl.get("label"), str):
            out.append(f"{ctl['id']}: label is not a string")
    for tr in cat["transitions"]:
        if tr.get("from") not in views and tr.get("from") != "boot":
            out.append(f"{tr['id']}: from {tr.get('from')} is neither a view nor boot")
        to = tr.get("to")
        if to not in views and to not in SPECIAL_TARGETS:
            out.append(f"{tr['id']}: to {to!r} is neither a view nor a special target")
        action = tr.get("action")
        if not (isinstance(action, str) and action):
            out.append(f"{tr['id']}: action is empty")
        elif action.startswith("ctl:") and action not in controls:
            out.append(f"{tr['id']}: action {action} does not exist")
    for cap in cat["capabilities"]:
        if cap.get("control") not in controls:
            out.append(f"{cap['id']}: control {cap.get('control')} does not exist")
        path = cap.get("menu_path")
        if not (isinstance(path, list) and path and all(isinstance(p, str) for p in path)):
            out.append(f"{cap['id']}: menu_path is not a list of labels")
        elif cap["id"] != cap_id(path) and not re.fullmatch(re.escape(cap_id(path)) + r"#[2-9][0-9]*", cap["id"]):
            out.append(f"{cap['id']}: its id is not the id of its menu_path")
    for sec in cat["security"]:
        if sec.get("status") != "candidate":
            out.append(f"{sec['id']}: status is {sec.get('status')!r}; an inventory writes 'candidate' only")
        if not sec.get("rule"):
            out.append(f"{sec['id']}: no rule named")
    for group in cat["strings"]:
        if not isinstance(group.get("path"), str) or not isinstance(group.get("strings"), list):
            out.append(f"strings: a malformed group {str(group)[:80]}")
            continue
        for row in group["strings"]:
            if not (isinstance(row, list) and len(row) == 3 and isinstance(row[0], int) and isinstance(row[1], str) and isinstance(row[2], str)):
                out.append(f"strings: a malformed row {str(row)[:80]}")
    return out


# --------------------------------------------------------------------------- drift
def content_hash(record: dict) -> str:
    """What makes two records of the same id the same: everything but their line numbers."""
    flat = {k: v for k, v in record.items() if k not in ("line", "end", "lines")}
    return hashlib.sha256(json.dumps(flat, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def diff(old: dict, new: dict) -> dict:
    """By id, between two catalogues of one wallet: added, removed, changed (by content)."""
    out = {}
    for name in ("symbols", "views", "controls", "transitions", "capabilities", "settings", "security"):
        a = {r["id"]: r for r in old.get(name, [])}
        b = {r["id"]: r for r in new.get(name, [])}
        out[name] = {
            "added": sorted(set(b) - set(a)),
            "removed": sorted(set(a) - set(b)),
            "changed": sorted(i for i in set(a) & set(b) if content_hash(a[i]) != content_hash(b[i])),
        }
    return out


def diff_is_empty(d: dict) -> bool:
    return all(not v["added"] and not v["removed"] and not v["changed"] for v in d.values())


# --------------------------------------------------------------------------- files
def catalogue_path(wallet: str) -> Path:
    return CATALOGUE_DIR / f"{wallet}.json"


def load(wallet: str) -> dict:
    return json.loads(catalogue_path(wallet).read_text(encoding="utf-8"))


ROWS = ("modules", "symbols", "views", "controls", "transitions", "capabilities", "settings", "security", "strings", "inputs")


def dumps(data: dict) -> str:
    """The file as text: the envelope on lines of its own, one record of a long collection on one
    line (a catalogue is read by tools and diffed by id, never line by line)."""
    out = ["{"]
    items = list(data.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        if k in ROWS and isinstance(v, list) and v:
            out.append(f" {json.dumps(k)}: [")
            out += ["  " + json.dumps(rec, ensure_ascii=False) + ("," if j < len(v) - 1 else "") for j, rec in enumerate(v)]
            out.append(" ]" + comma)
        else:
            out.append(" " + json.dumps(k) + ": " + json.dumps(v, ensure_ascii=False, indent=1).replace("\n", "\n ") + comma)
    out.append("}")
    return "\n".join(out) + "\n"


def dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(data), encoding="utf-8")


def pins_named_elsewhere(root: Path = ROOT) -> dict[str, list[tuple[str, str]]]:
    """Every place in the tree that names an upstream pin, read mechanically: wallet -> [(where, commit)]."""
    out: dict[str, list[tuple[str, str]]] = {}
    spec = root / "spec"
    inv = spec / "legacy" / "inventory.json"
    if inv.exists():
        out.setdefault("specter-diy", []).append(("spec/legacy/inventory.json:legacy_commit",
                                                  json.loads(inv.read_text()).get("legacy_commit", "")))
    gen = root / "tools" / "krux" / "gen_stories.py"
    if gen.exists():
        m = re.search(r'UPSTREAM\s*=\s*"[^"]*?([0-9a-f]{40})', gen.read_text())
        if m:
            out.setdefault("krux", []).append(("tools/krux/gen_stories.py:UPSTREAM", m.group(1)))
    ki = root / "docs" / "krux-inventory.json"
    if ki.exists():
        m = re.search(r"([0-9a-f]{40})", ki.read_text())
        if m:
            out.setdefault("krux", []).append(("docs/krux-inventory.json:upstream", m.group(1)))
    for doc, wallet in (("docs/seedsigner.md", "seedsigner"), ("docs/krux.md", "krux")):
        p = root / doc
        if p.exists():
            m = re.search(r"([0-9a-f]{40})", p.read_text())
            if m:
                out.setdefault(wallet, []).append((f"{doc} (first 40-hex)", m.group(1)))
    return out


def check_pins(cards: dict, root: Path = ROOT) -> list[str]:
    out = []
    elsewhere = pins_named_elsewhere(root)
    for wallet, card in cards["wallets"].items():
        for where, commit in elsewhere.get(wallet, []):
            if commit != card["commit"]:
                out.append(f"{wallet}: {where} names {commit}, the card {card['commit']}")
        if not elsewhere.get(wallet):
            out.append(f"{wallet}: no other place in the tree names its pin")
    return out


def main(argv: list[str] | None = None) -> int:
    """Validate the cards and the catalogues on the tree."""
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]) if argv else ROOT
    cards = load_cards(root / "spec" / "catalogue" / "wallets.json")
    bad = check_pins(cards, root)
    for wallet in cards["wallets"]:
        p = root / "spec" / "catalogue" / f"{wallet}.json"
        if not p.exists():
            bad.append(f"{wallet}: no catalogue at {p}")
            continue
        bad += validate(json.loads(p.read_text(encoding="utf-8")), cards)
    for line in bad:
        print(line)
    print("catalogues: " + ("OK" if not bad else f"{len(bad)} problems"))
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
