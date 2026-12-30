#!/usr/bin/env python3
"""Compile the UX spec into the normalized form consumed by the Rust model
(rust/model/spec.json) and by any other backend.

  python3 tools/compile_spec.py            # writes rust/model/spec.json
  python3 tools/compile_spec.py --check    # exit 1 when the committed file is stale

What the compiler does:
  - merges spec/flows/*.json, menus.json, screens.json, theme.json
  - turns the `when` guards (Python-ish boolean expressions over model
    variables) into S-expressions so a backend needs no parser:
        pin == pin_tmp and attempts_left > 1   ->   ["and", ["==", ["var","pin"], ["var","pin_tmp"]],
                                                           [">", ["var","attempts_left"], ["lit",1]]]
  - turns `set` assignments into typed operations ({"op": "set"|"add"|"remove"|"append"|"clear_stack", ...})
  - keeps templates as {{name}} strings; the backend fills them from its variables

Every backend (Rust model, firmware, simulator) reads this one file, so the
Python spec interpreter, the Robot suites and the Rust code cannot drift apart
as long as `--check` runs in CI.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from specter_harness.spec import DEFAULT_VARS, load_spec  # noqa: E402

OUT = ROOT / "rust" / "model" / "spec.json"

_TOKEN = re.compile(r"\s*(>=|<=|==|!=|>|<|\(|\)|!|and\b|or\b|not\b|\"[^\"]*\"|'[^']*'|[A-Za-z_][\w.]*|-?\d+)")


def tokenize(expr: str) -> list[str]:
    toks, pos = [], 0
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m:
            rest = expr[pos:].strip()
            if rest:
                toks.append(("prose", rest.rstrip(")")))
                pos = len(expr)
            continue
        toks.append(("tok", m.group(1)))
        pos = m.end()
    return toks


def compile_guard(expr: str | None):
    """Python-ish boolean expression -> S-expression."""
    if not expr:
        return True
    # same rule as the Python evaluator: a guard made of plain words names an action flag
    if not re.search(r">=|<=|==|!=|>|<|\(|\)|\band\b|\bor\b|\bnot\b|!", expr) and " " in expr.strip():
        return ["flag", expr.strip()]
    toks = tokenize(expr)
    if all(k == "prose" for k, _ in toks):
        return ["flag", " ".join(t for _, t in toks)]

    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else (None, None)

    def take():
        t = peek()
        pos[0] += 1
        return t

    def parse_or():
        node = parse_and()
        while peek() == ("tok", "or"):
            take()
            node = ["or", node, parse_and()]
        return node

    def parse_and():
        node = parse_cmp()
        while peek() == ("tok", "and"):
            take()
            node = ["and", node, parse_cmp()]
        return node

    def parse_cmp():
        node = parse_atom()
        while peek()[0] == "tok" and peek()[1] in (">=", "<=", "==", "!=", ">", "<"):
            op = take()[1]
            node = [op, node, parse_atom()]
        return node

    def parse_atom():
        kind, t = take()
        if t in ("not", "!"):
            return ["not", parse_atom()]
        if t == "(":
            node = parse_or()
            if peek() == ("tok", ")"):
                take()
            return node
        if kind == "prose":
            return ["flag", t]
        if t[0] in "\"'":
            return ["lit", t[1:-1]]
        if re.fullmatch(r"-?\d+", t):
            return ["lit", int(t)]
        if t in ("True", "true"):
            return ["lit", True]
        if t in ("False", "false"):
            return ["lit", False]
        return ["var", t]

    return parse_or()


def compile_set(assigns: dict | None) -> list[dict]:
    ops = []
    for key, val in (assigns or {}).items():
        if key == "stack" and val == "clear":
            ops.append({"op": "clear_stack"})
        elif key == "wallets":
            if isinstance(val, list):
                ops.append({"op": "set", "key": "wallets", "value": val})
            elif val.startswith("remove"):
                ops.append({"op": "wallet_remove_current", "key": "wallet.name"})
            elif val.startswith("add"):
                ops.append({"op": "wallet_append", "key": "new_wallet_name"})
        elif isinstance(val, str) and val.startswith("$"):
            ops.append({"op": "set_from", "key": key, "from": val[1:]})
        elif isinstance(val, str) and val in ("12 + 6*item for mnemonics", "m/$text"):
            ops.append({"op": "set_from", "key": key, "from": val})
        elif isinstance(val, str) and val in ("-1", "+1"):
            ops.append({"op": "dec" if val == "-1" else "inc", "key": key})
        elif isinstance(val, str) and val in ("$index+1", "$index-1"):
            ops.append({"op": "index+1" if val == "$index+1" else "index-1", "key": key})
        elif isinstance(val, str) and val in ("$account_input or 0", "$account_input or account"):
            ops.append({"op": "account_from_input", "key": key, "fallback": 0 if val.endswith("or 0") else "account"})
        elif isinstance(val, str) and val == "m/$text":
            ops.append({"op": "derive_path", "key": key})
        else:
            ops.append({"op": "set", "key": key, "value": val})
    return ops


def repeat_kind(repeat: str) -> str:
    """What a repeated entry of a menu repeats over, as the models name it."""
    if repeat.startswith("saved key files"):
        return "key files"
    if repeat == "files on the card":
        return "card files"
    if repeat.startswith("specterdiy"):
        return "sd key files"
    return "watchonly" if "watchonly" in repeat.split("not")[-1] and "not watchonly" not in repeat else "wallets"


def compile_spec(spec: dict) -> dict:
    states = {}
    for sid, st in spec["states"].items():
        states[sid] = {
            "screen": st.get("screen"), "title": st.get("title"), "note": st.get("note"), "message": st.get("message"),
            "modal": bool(st.get("modal")), "menu": st.get("menu"),
            "buttons": [b for b in (st.get("buttons") or [])],
            "with_cancel": st.get("with_cancel", False), "source": st.get("source"),
            # the controls of a screen of settings: each a `label` and a `hint`, and a switch
            # (`HostSettings(controls)`, src/gui/screens/settings.py:6-22)
            "controls": list(st.get("controls") or []),
        }
    menus = {}
    for mid, m in spec["menus"]["menus"].items():
        items = []
        for it in list(m.get("items", [])) + list(m.get("then", [])):
            if "repeat" in it:
                # a repeated entry is shown where its `when` says, as any other entry (the files on
                # the SD card of the keystore: with that keystore and a card there)
                shown = {"when": compile_guard(it.get("when"))}
                # what the entry says of what it repeats travels with its kind: the section it
                # repeats under, the label and the value of one of its items, and the line the
                # legacy shows where there is none (load_files, src/keystore/flash.py:277-292;
                # select_file, src/hosts/sd.py:88-95)
                shown.update({k: it[k] for k in ("section", "label", "value", "empty_section", "color") if k in it})
                items.append({"repeat": repeat_kind(it["repeat"]), **shown})
                continue
            items.append({
                "section": it.get("section"), "label": it.get("label"), "value": it.get("value"), "color": it.get("color"),
                "when": compile_guard(it.get("when")), "enabled_when": compile_guard(it.get("enabled_when")),
            })
        menus[mid] = {"title": m.get("title"), "note": m.get("note"), "items": items,
                      "back": m.get("back"), "source": m.get("source")}
    transitions = []
    for t in spec["transitions"]:
        transitions.append({
            "from": t["from"], "do": t.get("do"), "arg": t.get("arg"), "to": t.get("to"), "depth": t.get("depth", 1),
            "push": t.get("push"), "when": compile_guard(t.get("when")), "set": compile_set(t.get("set")),
            "host_result": t.get("host_result"), "pipeline": t.get("pipeline"), "error": t.get("error"),
            "source": t.get("source"),
        })
    out = {
        "legacy_commit": spec["theme"]["legacy_commit"],
        # what a renderer needs: the display, the design tokens and every template's widget tree
        "theme": {k: spec["theme"].get(k) for k in ("display", "colors", "network_colors", "fonts", "styles", "layout")},
        "templates": {tid: {"legacy_class": t.get("legacy_class"),
                            "widgets": [{k: w[k] for k in (("role", "type", "style", "box", "repeat", "pitch", "optional", "follows", "gap", "text")
                                                           if w.get("type") == "label"
                                                           else ("role", "type", "style", "box", "repeat", "pitch", "optional")) if k in w}
                                        for w in t.get("widgets", [])]}
                      for tid, t in sorted(spec["screens"]["screens"].items())},
        "template_to_legacy_class": {"menu": "Menu", "alert": "Alert", "prompt": "Prompt", "qr_alert": "QRAlert",
                                     "progress": "Progress", "host_settings": "HostSettings", "input": "InputScreen",
                                     "pin": "PinScreen", "derivation_input": "DerivationScreen", "numeric_input": "NumericScreen",
                                     "mnemonic": "MnemonicScreen", "mnemonic_new": "NewMnemonicScreen",
                                     "mnemonic_recover": "RecoverMnemonicScreen", "mnemonic_export": "ExportMnemonicScreen",
                                     "mnemonic_prompt": "MnemonicPrompt", "transaction": "TransactionScreen",
                                     "wallet_address": "WalletScreen", "xpub": "XPubScreen", "wallet_confirm": "ConfirmWalletScreen",
                                     "wallet_info": "WalletInfoScreen", "bip85_mnemonic": "Bip85MnemonicScreen",
                                     "qr_with_sd": "QRWithSD", "exit_dialog": "mbox"},
        "network_names": spec["menus"]["network_names"],
        "network_short_names": spec["menus"].get("network_short_names", {}),
        "default_variables": copy.deepcopy(DEFAULT_VARS),
        "states": states, "menus": menus, "transitions": transitions,
        "pipelines": {name: {"stages": [{"state": st["state"], "when": compile_guard(None if st.get("when") == "always" else st.get("when"))}
                                          for st in pipe["stages"]]}
                      for name, pipe in spec["pipelines"].items()},
        "commands": {cid: {"gui": c.get("gui", []), "example": c.get("example", {}), "prefix": c.get("prefix")}
                     for cid, c in spec["commands"].items()},
        "symbol_aliases": {"<BACK>": "\uf053 Back", "<DONE>": "\uf00c Done", "<CANCEL>": "\uf053 Cancel",
                           "<NEXT>": "Next \uf054", "<SETTINGS>": "\uf013 Settings", "<SAVE>": "\uf0c7 Save to SD",
                           "<PLUS>": "\uf067 Create wallet", "<EDIT>": "\uf040 Change the name",
                           "<TRASH>": "\uf014 Delete wallet", "<LEFT>": "\uf053", "<RIGHT>": "\uf054"},
        "stories": [{"id": s["id"], "title": s["title"], "tags": s.get("tags", []), "setup": s.get("setup", {}), "steps": s["steps"]}
                    for s in spec["stories"]],
        "test_mnemonic": spec["story_meta"]["test_mnemonic"],
    }
    # a box the legacy sets inactive under a condition is enabled where the condition holds
    # (`self.prv.set_state(lv.btn.STATE.INA)` on the first address of a wallet,
    # src/apps/wallets/screens.py:53-54): its `enabled_when` is compiled as the `when` of a
    # row, and only where the template writes it
    for tid, t in spec["screens"]["screens"].items():
        for widget, source in zip(out["templates"][tid]["widgets"], t.get("widgets", [])):
            if "enabled_when" in source:
                widget["enabled_when"] = compile_guard(source["enabled_when"])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    compiled = compile_spec(load_spec())
    text = json.dumps(compiled, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"stale: {OUT} (run tools/compile_spec.py)")
            return 1
        print(f"{OUT.relative_to(ROOT)} up to date")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"compiled spec -> {OUT.relative_to(ROOT)} ({len(compiled['states'])} states, {len(compiled['transitions'])} transitions, {len(compiled['stories'])} stories)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
