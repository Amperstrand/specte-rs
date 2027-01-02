"""What the three profiles share: the rules that find security decisions, the classes of the
strings, and the walk that gives every control the path of labels that leads to it.
"""
from __future__ import annotations

import hashlib
import re

import catalogue
from catalogue import cap_id

# A security candidate is found by a rule; a rule is a regular expression over the names of
# symbols, the bases of views, or the literals a user reads. A hit says "look here": it is not a
# reviewed statement of what the upstream decides (docs/wallets.md, "Security decisions").
SECURITY_RULES: list[dict] = [
    {"rule": "confirmation-call", "kind": "confirmation", "symbol": r"^(prompt|esc_prompt|confirm|confirm_[a-z_]+|[a-z_]+_confirm|ask_[a-z_]+|warning|warn|show_warning)$"},
    {"rule": "warning-screen", "kind": "warning", "base": r"(Warning|DireWarning|Error|Alert|Dialog|Prompt|Confirm)(Screen|View|Page)$"},
    {"rule": "pin-named", "kind": "pin", "symbol": r"(?i)(^|[_:.])(pin|passcode|unlock_code)([_:.]|$)"},
    {"rule": "wipe-named", "kind": "wipe", "symbol": r"(?i)(wipe|erase|factory_reset|format_|clear_flash|reset_device|remove_mnemonic|rm_stored|reset_all|reset_to_defaults)"},
    {"rule": "secret-exposure", "kind": "secret-exposure",
     "symbol": r"(?i)((export|dump|print|reveal|backup|show|display)[a-z_]*_(mnemonic|seed|xpub)s?$"
                r"|(mnemonic|seed|xpub)s?_(backup|export|dump|print|reveal)s?($|_)"
                r"|(mnemonic|seed)(backup|export|view|display|qr)(view|screen|page)$"
                r"|^(backup_mnemonic|export_xpub|dump_mnemonic|mnemonic_backup|seed_backup|print_mnemonic)$)"},
    {"rule": "signing", "kind": "signing",
     "symbol": r"(?i)(^|[_.])(sign|signer|sign_psbt|sign_message|sign_tx|sig_hash|sighash)([_:.]|$)"},
    {"rule": "passphrase", "kind": "passphrase", "symbol": r"(?i)passphrase"},
    {"rule": "entropy", "kind": "entropy", "symbol": r"(?i)(entropy|_rng|random|dice|urandom|trng|hardware_rand|camera_entropy)"},
    {"rule": "encryption", "kind": "encryption", "symbol": r"(?i)(encrypt|decrypt|_kef|kef_|aes_|chacha|keystore)"},
    {"rule": "lock-shutdown", "kind": "lock", "symbol": r"(?i)(auto_shutdown|screensaver|logout|lock_screen|timeout|shutdown|power_off|poweroff)"},
    {"rule": "review-verify", "kind": "review",
     "symbol": r"(?i)((review|verify|validate|check)[a-z_]*(psbt|address|fee|output|tx|signature|word|backup|seed)|(psbt|address|fee|tx)[a-z_]*(review|verify|validate|check))"},
    {"rule": "warning-text", "kind": "warning-text",
     "text": r"(?i)\b(warning|careful|danger|irreversible|cannot be undone|can't be undone|will be lost|at your own risk|are you sure|never type|do not|don't|not recoverable|anyone|privately|sensitive)\b"},
]
_COMPILED = {r["rule"]: {k: re.compile(v) for k, v in r.items() if k in ("symbol", "base", "text")} for r in SECURITY_RULES}

# The keywords and calls whose literal is a text of a certain kind, for every wallet; a profile
# adds its own.
TEXT_KEYWORDS = {
    "title": {"title", "qr_title", "headline"},
    "message": {"note", "message", "info_text", "instructions_text", "status_headline", "bottom_hint", "text", "msg",
                "body", "description", "hint", "tooltip", "status_msg", "flash_text", "error", "warning"},
}
LOOKS_LIKE_TEXT = re.compile(r"[A-Za-z]")
NOT_TEXT = re.compile(r"^(%|/|\{|[a-z0-9_./-]+$|[A-Z0-9_]+$|[a-z0-9_]+@[a-z0-9.]+$|[\'\"#<>\[\]])")
NOT_TEXT_ANYWHERE = re.compile(r"%[a-z(]|\{\w+\}|\b(logger|logging)\b")   # a format string, a log line


def group_strings(flat: list[dict]) -> list[dict]:
    """The strings of the catalogue, grouped by module to keep the file small:
    ``[{"path": p, "strings": [[line, kind, text], ...]}]``."""
    by: dict[str, list[dict]] = {}
    for s in flat:
        by.setdefault(s["path"], []).append(s)
    return [{"path": p, "strings": [[s["line"], s["kind"], s["text"]] for s in sorted(v, key=lambda s: (s["line"], s["text"]))]}
            for p, v in sorted(by.items())]


def iter_strings(grouped: list[dict]):
    for g in grouped:
        for line, kind, text in g["strings"]:
            yield {"text": text, "path": g["path"], "line": line, "kind": kind}


def security_candidates(symbols: list[dict], views: list[dict], strings: list[dict], symbol_at) -> list[dict]:
    """Every place a rule fires, once per (path, line, kind): a symbol's name, a view's base, a literal."""
    out: dict[str, dict] = {}
    for s in symbols:
        name = s["qualname"].rsplit(".", 1)[-1].split("~")[0]
        for rule in SECURITY_RULES:
            rx = _COMPILED[rule["rule"]].get("symbol")
            if rx and rx.search(name):
                rid = catalogue.sec_id(s["path"], s["line"], rule["kind"])
                out.setdefault(rid, {"id": rid, "kind": rule["kind"], "rule": rule["rule"], "path": s["path"], "line": s["line"],
                                     "symbol": s["id"], "texts": [], "status": "candidate", "fingerprint": s["fingerprint"]})
    for v in views:
        for base in v.get("bases", []):
            for rule in SECURITY_RULES:
                rx = _COMPILED[rule["rule"]].get("base")
                if rx and rx.search(base):
                    rid = catalogue.sec_id(v["path"], v["line"], rule["kind"])
                    out.setdefault(rid, {"id": rid, "kind": rule["kind"], "rule": rule["rule"], "path": v["path"], "line": v["line"],
                                         "symbol": v.get("symbol"), "texts": [], "status": "candidate", "fingerprint": v.get("fingerprint", "0" * 16)})
    for st in iter_strings(strings):
        if st["kind"] in ("title", "message", "menu", "button", "warning"):
            for rule in SECURITY_RULES:
                rx = _COMPILED[rule["rule"]].get("text")
                if rx and rx.search(st["text"]):
                    rid = catalogue.sec_id(st["path"], st["line"], rule["kind"])
                    rec = out.setdefault(rid, {"id": rid, "kind": rule["kind"], "rule": rule["rule"], "path": st["path"], "line": st["line"],
                                               "symbol": symbol_at(st["path"], st["line"]), "texts": [], "status": "candidate",
                                               "fingerprint": ""})
                    if st["text"] not in rec["texts"] and len(rec["texts"]) < 6:
                        rec["texts"].append(st["text"])
                    rec["fingerprint"] = hashlib.sha256("\n".join(rec["texts"]).encode()).hexdigest()[:16]
    return sorted(out.values(), key=lambda r: (r["path"], r["line"], r["kind"]))


def kind_of_string(text: str, call: str | None, keyword: str | None, in_doc: bool, menu_calls: set[str], button_calls: set[str]) -> str | None:
    """The class of a literal, or None when it is not something a user reads."""
    if in_doc or not text or len(text) > 200 or "\n" in text:
        return None
    if not LOOKS_LIKE_TEXT.search(text) or NOT_TEXT.match(text) or "__" in text or NOT_TEXT_ANYWHERE.search(text):
        return None
    if keyword in TEXT_KEYWORDS["title"]:
        return "title"
    if keyword in TEXT_KEYWORDS["message"]:
        return "message"
    if call in menu_calls:
        return "menu"
    if call in button_calls:
        return "button"
    if " " in text and text[0].isupper() and len(text) >= 4:
        return "message" if not text.endswith("?") else "prompt"
    return None


def menu_paths(views: dict[str, dict], controls_of: dict[str, list[dict]], edges: dict[str, list[dict]],
               roots: list[str], max_depth: int = 10) -> list[dict]:
    """One capability per control (two controls of one label: ``#2``): the shortest path of
    labels from a root of the menus to it.
    A control no root reaches keeps one record, under a path that starts at its own view:
    ``["(Tools)", "Flash Tools"]`` (``unrooted``)."""
    out: dict[str, dict] = {}
    seen: set[str] = set()
    queue = [(r, [], 0) for r in roots if r in views]
    for root in queue:
        seen.add(root[0])
    while queue:
        view, path, depth = queue.pop(0)
        for ctl in controls_of.get(view, []):
            label = ctl["label"]
            cid = _capability_id(out, path + [label], ctl)
            if cid not in out:
                out[cid] = {"id": cid, "label": label, "control": ctl["id"], "view": view,
                            "menu_path": path + [label], "line": ctl["line"]}
        if depth >= max_depth:
            continue
        for tr in edges.get(view, []):
            to = tr.get("to")
            if to in views and to not in seen:
                seen.add(to)
                label = tr.get("label") or "?"
                queue.append((to, path + [label], depth + 1))
    for view, ctrls in controls_of.items():
        if view not in seen:
            for ctl in ctrls:
                if any(c["control"] == ctl["id"] for c in out.values()):
                    continue
                start = view.split(":", 1)[1]
                cid = _capability_id(out, [f"({start})", ctl["label"]], ctl)
                out[cid] = {"id": cid, "label": ctl["label"], "control": ctl["id"], "view": view,
                            "menu_path": [f"({start})", ctl["label"]], "line": ctl["line"], "unrooted": True}
    return sorted(out.values(), key=lambda c: (c["menu_path"], c["control"]))


def _capability_id(out: dict, path: list[str], ctl: dict) -> str:
    """The id of the capability of one control: the path's id, ``#2`` where a second control of
    the same view carries the same label (SeedSigner's two "New seed")."""
    base, n = cap_id(path), 1
    while base in out and out[base]["control"] != ctl["id"]:
        n += 1
        base = f"{cap_id(path)}#{n}"
    return base


def edges_by_from(transitions: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for tr in transitions:
        if tr.get("label"):
            out.setdefault(tr["from"], []).append(tr)
    return out


def controls_by_view(controls: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for c in controls:
        out.setdefault(c["view"], []).append(c)
    return out
