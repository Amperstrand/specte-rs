#!/usr/bin/env python3
"""Seeded-defect experiment for the specte-rs gates (IMP-008).

Injects known defects, one at a time, into an isolated copy of the repository
and records which check notices each one:

  tools/validate_spec.py       spec integrity + every story replayed in the
                               Python model (what gate.sh runs first, and the
                               same expectations the Robot suites check on
                               the spec, rust_sim and legacy_sim targets)
  cargo test -p specte-model   every story replayed in the Rust model

A defect no story notices is "alive": the suites would let it through. A
defect noticed only by the nightly edge stories passes the regular gate.
A plant that changes nothing a story could see, because the line it removes
is never false, is "equivalent": there is no defect, so it is neither.

The script then sends malformed and unusual host requests to both models and
prints what each answers (the legacy firmware refuses them: specter.py raises
"Invalid command", xpubs.py raises "Invalid path").

Nothing here touches a development tree: the copy must not be a git checkout
and every changed file is restored from --pristine and verified by hash.

  mkdir -p /tmp/x/tree /tmp/x/pristine
  git -C <repo> archive <commit> | tar -x -C /tmp/x/tree
  git -C <repo> archive <commit> | tar -x -C /tmp/x/pristine
  python3 seeded_defects.py --tree /tmp/x/tree --pristine /tmp/x/pristine \
      --python <repo>/.venv/bin/python --out /tmp/x/results.json
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

FLOWS = ("core", "keys", "host", "wallets")
TOUCHED = ([f"spec/flows/{n}.json" for n in FLOWS]
           + ["spec/menus.json", "python/specter_harness/spec.py", "rust/model/src/lib.rs",
              "rust/model/spec.json", "rust/model/tests/zz_probe.rs"])


class NotApplicable(Exception):
    pass


class Equivalent(NotApplicable):
    """The plant is equivalent to the pristine tree: the guard it removes is
    true in every state of every story. Nothing is run: not alive, and not
    killed either. Counted apart in the summary."""


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def flow(tree: Path, name: str) -> dict:
    return load(tree / "spec/flows" / f"{name}.json")


def one(transitions: list, **match) -> dict:
    hits = [t for t in transitions if all(t.get(k) == v for k, v in match.items())]
    if len(hits) != 1:
        raise NotApplicable(f"{len(hits)} transitions match {match}")
    return hits[0]


def command(tree: Path, cid: str) -> dict:
    hits = [c for c in flow(tree, "host")["commands"] if c.get("id") == cid]
    if len(hits) != 1:
        raise NotApplicable(f"{len(hits)} commands named {cid}")
    return hits[0]


def sd01_missing_confirm(tree: Path) -> str:
    fl = flow(tree, "core")
    one(fl["transitions"], **{"from": "prompt.wipe", "arg": "Confirm"})
    fl["transitions"] = [t for t in fl["transitions"] if not (t["from"] == "prompt.wipe" and t.get("arg") == "Confirm")]
    save(tree / "spec/flows/core.json", fl)
    return "prompt.wipe: the Confirm button does nothing (its transition is gone)"


def sd02_cancel_wipes(tree: Path) -> str:
    fl = flow(tree, "core")
    conf = one(fl["transitions"], **{"from": "prompt.wipe", "arg": "Confirm"})
    canc = one(fl["transitions"], **{"from": "prompt.wipe", "arg": "Cancel"})
    canc["to"] = conf["to"]
    if conf.get("set"):
        canc["set"] = conf["set"]
    conf["to"] = "$pop"
    conf.pop("set", None)
    save(tree / "spec/flows/core.json", fl)
    return "prompt.wipe: Cancel wipes the device, Confirm returns"


def sd03_wipe_keeps_secrets(tree: Path) -> str:
    fl = flow(tree, "core")
    conf = one(fl["transitions"], **{"from": "prompt.wipe", "arg": "Confirm"})
    assigns = conf.get("set") or {}
    removed = [k for k in ("pin_set", "key_saved", "mnemonic_loaded") if assigns.pop(k, None) is not None]
    if not removed:
        raise NotApplicable("wipe transition has no secret flags")
    save(tree / "spec/flows/core.json", fl)
    return "a confirmed wipe no longer clears " + ", ".join(removed)


def sd04_menu_guard(tree: Path) -> str:
    menus = load(tree / "spec/menus.json")
    item = next((i for i in menus["menus"]["home.main"]["items"] if i.get("label") == "Blinding key"), None)
    if item is None or "when" not in item:
        raise NotApplicable("Blinding key item or its guard not found")
    del item["when"]
    save(tree / "spec/menus.json", menus)
    return "home menu: 'Blinding key' is offered on every network (guard removed)"


def sd05_extra_button(tree: Path) -> str:
    menus = load(tree / "spec/menus.json")
    items = menus["menus"]["home.main"]["items"]
    at = next((i for i, it in enumerate(items) if it.get("label") == "Wallets"), -1) + 1
    items.insert(at, {"label": "Wipe device", "value": "app:bip85"})
    save(tree / "spec/menus.json", menus)
    return "home menu: an extra button 'Wipe device' the legacy firmware does not have"


def sd06_pin_mismatch(tree: Path) -> str:
    fl = flow(tree, "core")
    t = one(fl["transitions"], **{"from": "pin.setup.confirm", "when": "pin == pin_tmp"})
    del t["when"]
    save(tree / "spec/flows/core.json", fl)
    return "PIN setup: a mismatching confirmation PIN is accepted"


def sd07_fingerprint(tree: Path) -> str:
    py = tree / "python/specter_harness/spec.py"
    text, n = re.subn(r'self\.host_result = self\.spec\["story_meta"\]\["test_mnemonic"\]\["fingerprint"\] '
                      r'if self\.vars\.get\("test_mnemonic"\) else "73c5da0a"',
                      'self.host_result = "00000000"', py.read_text(encoding="utf-8"))
    if n != 1:
        raise NotApplicable(f"python fingerprint anchor found {n} times")
    py.write_text(text, encoding="utf-8")
    rs = tree / "rust/model/src/lib.rs"
    text, n = re.subn(r'"fingerprint" => self\.spec\.test_mnemonic\["fingerprint"\]\.clone\(\),',
                      '"fingerprint" => "00000000".to_string(),', rs.read_text(encoding="utf-8"))
    if n != 1:
        raise NotApplicable(f"rust fingerprint anchor found {n} times")
    rs.write_text(text, encoding="utf-8")
    return "USB command 'fingerprint' answers 00000000 in both models"


def sd08_cancel_signs_psbt(tree: Path) -> str:
    w = flow(tree, "wallets")
    signed = command(tree, "sign")["example"]["response"]
    t = one(w["transitions"], **{"from": "tx.confirm", "arg": "Cancel"})
    t["host_result"] = signed
    save(tree / "spec/flows/wallets.json", w)
    return "transaction confirmation: Cancel answers the host with the signed PSBT"


def sd09_cancel_signs_message(tree: Path) -> str:
    h = flow(tree, "host")
    t = one(h["transitions"], **{"from": "prompt.signmessage", "arg": "Cancel"})
    t["host_result"] = "<base64 signature>"
    save(tree / "spec/flows/host.json", h)
    return "signmessage prompt: Cancel answers the host with a signature"


def sd11_title_typo(tree: Path) -> str:
    menus = load(tree / "spec/menus.json")
    title = menus["menus"]["home.main"]["title"]
    menus["menus"]["home.main"]["title"] = "What would you like to do?"
    save(tree / "spec/menus.json", menus)
    return f"home menu title {title!r} changed"


def constant_true(tree: Path, var: str) -> bool:
    """True when `var` is True in every state of every story, in both models:
    no transition gives it a value, no story sets it up, and both models start
    it at True (python/specter_harness/spec.py; the compiled spec the Rust
    model reads) and never name it elsewhere. A guard that is only such a
    variable is never false, and the line under it is not guarded."""
    needle = json.dumps(var) + ":"
    for f in sorted((tree / "spec/flows").glob("*.json")):
        if any(needle in json.dumps(t) for t in load(f)["transitions"]):
            return False
    for f in sorted((tree / "spec/stories").glob("*.json")):
        if any(needle in json.dumps(s.get("setup") or {}) for s in load(f).get("stories", [])):
            return False
    quoted = json.dumps(var)
    harness = [p.read_text(encoding="utf-8") for p in sorted((tree / "python/specter_harness").rglob("*.py"))]
    if sum(t.count(quoted) for t in harness) != 1 or not re.search(re.escape(quoted) + r"\s*:\s*True\b", "".join(harness)):
        return False
    if any(quoted in p.read_text(encoding="utf-8") for p in (tree / "rust/model/src").rglob("*.rs")):
        return False
    spec = load(tree / "rust/model/spec.json")
    return any(isinstance(v, dict) and v.get(var) is True for v in spec.values())


def sd12_show_mnemonic_guard(tree: Path) -> str:
    menus = load(tree / "spec/menus.json")
    item = next((i for i in menus["menus"]["settings"]["items"] if i.get("label") == "Show recovery phrase"), None)
    if item is None or "when" not in item:
        raise NotApplicable("Show recovery phrase item or its guard not found")
    guard = item["when"]
    if constant_true(tree, guard):
        raise Equivalent(f"the guard {guard!r} is never false: nothing gives it a value and both models start it "
                         "at True, so the item is offered without the guard exactly as with it")
    item.pop("when")
    save(tree / "spec/menus.json", menus)
    return f"settings: 'Show recovery phrase' is offered without its guard ({guard})"


def sd13_no_wipe_on_attempts(tree: Path) -> str:
    fl = flow(tree, "core")
    t = one(fl["transitions"], **{"from": "pin.enter", "arg": "wrong", "when": "attempts_left <= 1"})
    t["when"] = "attempts_left < 0"
    save(tree / "spec/flows/core.json", fl)
    return "the device never wipes after too many wrong PINs"


def sd14_wipe_button_dead(tree: Path) -> str:
    fl = flow(tree, "core")
    one(fl["transitions"], **{"from": "settings.device", "arg": "Wipe the device"})
    fl["transitions"] = [t for t in fl["transitions"]
                         if not (t["from"] == "settings.device" and t.get("arg") == "Wipe the device")]
    save(tree / "spec/flows/core.json", fl)
    return "device settings: 'Wipe the device' does nothing"


NO_APP = "error: Can't find matching app for this request:"


def _edit(path: Path, old: str, new: str) -> None:
    s = path.read_text(encoding="utf-8")
    if s.count(old) != 1:
        raise NotApplicable(f"anchor not found once in {path.name}: {old[:50]!r}")
    path.write_text(s.replace(old, new), encoding="utf-8")


def sd15_malformed_xpub_accepted(tree: Path) -> str:
    _edit(tree / "python/specter_harness/spec.py", "self.host_result = xpub_path_error(request)", "self.host_result = None")
    _edit(tree / "rust/model/src/lib.rs", '"xpub" => xpub_path_error(request)', '"xpub" => None')
    return "xpub answers with a key for a path that does not parse"


def sd16_unknown_data_imported(tree: Path) -> str:
    _edit(tree / "python/specter_harness/spec.py",
          '    return None if carrier else "error: Can\'t find matching app for this request:"', "    return None")
    _edit(tree / "rust/model/src/lib.rs", "    if carrier {\n        None\n", "    if true {\n        None\n")
    return "any host data opens the mnemonic import prompt"


def _ownership(tree: Path, value: str) -> None:
    _edit(tree / "python/specter_harness/spec.py",
          '        meta = self.spec["story_meta"].get("test_mnemonic", {})\n',
          f'        return {value}\n        meta = self.spec["story_meta"].get("test_mnemonic", {{}})\n')
    _edit(tree / "rust/model/src/lib.rs", "    fn any_key_is_ours(&self, request: &str) -> bool {\n",
          f"    fn any_key_is_ours(&self, request: &str) -> bool {{\n        return {value};\n")


def sd17_foreign_key_never_warns(tree: Path) -> str:
    _ownership(tree, "True")
    _edit(tree / "rust/model/src/lib.rs", "    fn any_key_is_ours(&self, request: &str) -> bool {\n        return True;\n",
          "    fn any_key_is_ours(&self, request: &str) -> bool {\n        return true;\n")
    return "a wallet with no key of the device is added without the warning"


def sd18_own_key_warns(tree: Path) -> str:
    _ownership(tree, "False")
    _edit(tree / "rust/model/src/lib.rs", "    fn any_key_is_ours(&self, request: &str) -> bool {\n        return False;\n",
          "    fn any_key_is_ours(&self, request: &str) -> bool {\n        return false;\n")
    return "the warning is also shown when the keys belong to the device"


def sd19_stale_navigation_frame(tree: Path) -> str:
    _edit(tree / "python/specter_harness/spec.py",
          "        # no popup was opened: the frame pushed above must not keep Back on the same screen\n"
          "        self.stack.pop()\n", "")
    return "after a host request without popup, Back returns to the same screen (Python model)"


def sd20_cancelled_request_no_answer(tree: Path) -> str:
    py = tree / "python/specter_harness/spec.py"
    _edit(py, '        if was_in_host and target == "$pop" and self.host_result is None:\n'
              '            # a host request closed without a result: the USB host answers so (src/hosts/usb.py:78)\n'
              '            self.host_result = "error: User cancelled"\n', "")
    _edit(py, '            if confirm == "Cancel":\n'
              '                self.host_result = "error: User cancelled"  # no result: the USB host answers so\n', "")
    _edit(tree / "rust/model/src/lib.rs",
          '        if was_in_host && target == "$pop" && self.host_result.is_none() {\n'
          '            // a host request closed without a result: the USB host answers so (src/hosts/usb.py:78)\n'
          '            self.host_result = Some("error: User cancelled".into());\n        }\n', "")
    return "a cancelled host request gets no answer from the device"


def sd21_wipe_prompt_shortened(tree: Path) -> str:
    fl = flow(tree, "core")
    fl["states"]["prompt.wipe"]["message"] = fl["states"]["prompt.wipe"]["message"].replace("\n\nAre you sure?", "")
    save(tree / "spec/flows/core.json", fl)
    return "the wipe prompt does not ask for confirmation"


def sd22_pin_alert_wrong_count(tree: Path) -> str:
    fl = flow(tree, "core")
    fl["states"]["alert.pin_error"]["message"] = fl["states"]["alert.pin_error"]["message"].replace("{{attempts_left}} of", "{{attempts_max}} of")
    save(tree / "spec/flows/core.json", fl)
    return "the PIN error alert shows a wrong number of attempts left"


def sd23_bare_descriptor_claimed(tree: Path) -> str:
    _edit(tree / "python/specter_harness/spec.py", 'any(m in request[:40] for m in ("&", "tr(", "wsh(", "sh("))',
          'any(m in request[:40] for m in ("&", "tr(", "wsh(", "sh(", "wpkh("))')
    _edit(tree / "rust/model/src/lib.rs", 'if ["&", "tr(", "wsh(", "sh("].iter().any(|m| head.contains(m))',
          'if ["&", "tr(", "wsh(", "sh(", "wpkh("].iter().any(|m| head.contains(m))')
    return "a bare wpkh descriptor without a name is treated as addwallet"


def sd24_wallet_name_wrong(tree: Path) -> str:
    _edit(tree / "python/specter_harness/spec.py",
          '    return "&".join(parts[:-1]) if len(parts) > 1 else "Untitled"', '    return "Imported"')
    _edit(tree / "rust/model/src/lib.rs", '        None => "Untitled".to_string(),', '        None => "Imported".to_string(),')
    return "a wallet added over USB gets the wrong name"


MUTANTS = [
    ("SD-01", "missing confirmation button", sd01_missing_confirm),
    ("SD-02", "cancellation that incorrectly performs the action", sd02_cancel_wipes),
    ("SD-03", "incorrect state after an action (wipe keeps secrets)", sd03_wipe_keeps_secrets),
    ("SD-04", "guard removed (menu item shown when it must not be)", sd04_menu_guard),
    ("SD-05", "extra dangerous button", sd05_extra_button),
    ("SD-06", "confirmation check bypassed (PIN mismatch accepted)", sd06_pin_mismatch),
    ("SD-07", "incorrect wallet fingerprint", sd07_fingerprint),
    ("SD-08", "cancellation that incorrectly produces a signature (PSBT)", sd08_cancel_signs_psbt),
    ("SD-09", "cancellation that incorrectly produces a signature (message)", sd09_cancel_signs_message),
    ("SD-11", "wrong text on a main screen", sd11_title_typo),
    ("SD-12", "guard removed (recovery phrase offered without a key)", sd12_show_mnemonic_guard),
    ("SD-13", "security threshold removed (no wipe after wrong PINs)", sd13_no_wipe_on_attempts),
    ("SD-14", "button without function", sd14_wipe_button_dead),
    ("SD-15", "malformed request accepted (xpub path)", sd15_malformed_xpub_accepted),
    ("SD-16", "malformed request accepted (unknown data treated as a mnemonic)", sd16_unknown_data_imported),
    ("SD-17", "missing warning (no key of the wallet belongs to the device)", sd17_foreign_key_never_warns),
    ("SD-18", "warning shown when it must not be", sd18_own_key_warns),
    ("SD-19", "navigation frame left behind by a host request", sd19_stale_navigation_frame),
    ("SD-20", "cancelled request answers nothing", sd20_cancelled_request_no_answer),
    ("SD-21", "wrong text on a confirmation prompt (wipe)", sd21_wipe_prompt_shortened),
    ("SD-22", "wrong number on an alert (PIN attempts left)", sd22_pin_alert_wrong_count),
    ("SD-23", "request claimed by the wrong app (bare wpkh descriptor)", sd23_bare_descriptor_claimed),
    ("SD-24", "wrong text on a confirmation prompt (wallet name)", sd24_wallet_name_wrong),
]

PROBE_PY = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from specter_harness.spec import SpecModel, load_spec
from specter_harness.expectations import snapshot_template
spec = load_spec()
start = next(s for s, d in spec["states"].items() if d.get("menu") == "home.main")
def fresh():
    return SpecModel(spec, start=start, variables={"network": "regtest", "pin_set": True, "first_boot": False, "test_mnemonic": True})
for request, confirm in json.load(open(sys.argv[2], encoding="utf-8")):
    try:
        first = fresh().act({"do": "host", "request": request, "confirm": confirm, "stop_at_prompt": True})
        first_desc = "popup=%s title=%r" % (snapshot_template(first), first.get("title"))
    except Exception as e:
        first_desc = "first screen: %s: %s" % (type(e).__name__, e)
    try:
        m = fresh()
        m.act({"do": "host", "request": request, "confirm": confirm})
        answer = "state=%s result=%r" % (m.state, m.host_result)
    except Exception as e:
        answer = "%s: %s" % (type(e).__name__, e)
    print("PROBE " + json.dumps({"first": first_desc, "answer": answer}, ensure_ascii=False))
'''

PROBE_RS = r'''use specte_model::*;

fn fresh() -> Model {
    let spec = Spec::load();
    let mut vars = std::collections::BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(true));
    vars.insert("first_boot".to_string(), Var::Bool(false));
    vars.insert("test_mnemonic".to_string(), Var::Bool(true));
    Model::new(spec, "menu.main", vars)
}

#[test]
fn probe() {
    let probes: Vec<(String, Option<String>)> =
        serde_json::from_str(&std::fs::read_to_string(std::env::var("SPECTE_PROBES").unwrap()).unwrap()).unwrap();
    for (request, confirm) in probes {
        let first = match fresh().host_begin(&request) {
            Some(s) => format!("popup={} title={:?}", s.template, s.title),
            None => "no popup (table answer)".to_string(),
        };
        let mut m = fresh();
        let answer = match m.act(&Action::Host { request: request.clone(), confirm: confirm.clone() }) {
            Ok(_) => format!("state={} result={:?}", m.state, m.host_result),
            Err(e) => format!("error: {}", e),
        };
        println!("PROBE {} | {} || {}", request, first, answer);
    }
}
'''


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore(tree: Path, pristine: Path) -> None:
    for rel in TOUCHED:
        src, dst = pristine / rel, tree / rel
        if src.exists():
            shutil.copyfile(src, dst)
            if sha(src) != sha(dst):
                raise SystemExit(f"restore failed for {rel}")
        elif dst.exists():
            dst.unlink()


def run(cmd: list[str], cwd: Path, env: dict, timeout: int = 1800) -> tuple[int, str, float]:
    started = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        out = p.stdout + p.stderr
        rc = p.returncode
    except subprocess.TimeoutExpired:
        out, rc = "", 124
    return rc, out, round(time.monotonic() - started, 1)


def validate(tree: Path, env: dict, python: str) -> dict:
    rc, out, secs = run([python, "tools/validate_spec.py"], tree, env)
    failed = re.findall(r"^story (\S+): FAIL", out, re.M)
    m = re.search(r"^integrity errors: (\d+), stories failed: (\d+)/(\d+)", out, re.M)
    return {"rc": rc, "seconds": secs, "integrity_errors": int(m.group(1)) if m else None,
            "stories_failed": failed, "first_error": next((l.strip() for l in out.splitlines() if l.startswith("  - ")), "")[:220]}


def cargo(tree: Path, env: dict, extra: list[str] | None = None) -> dict:
    rc, out, secs = run(["cargo", "test", "-q", "-p", "specte-model", "--offline"] + (extra or []), tree / "rust", env)
    m = re.findall(r"test result: \w+\. \d+ passed; \d+ failed", out)
    return {"rc": rc, "seconds": secs, "result": " | ".join(m), "out": out}


def tiers(tree: Path) -> dict:
    out = {}
    for f in sorted((tree / "spec/stories").glob("*.json")):
        for s in load(f).get("stories", []):
            out[s["id"]] = "nightly" if f.name.startswith("recorded_edges") else ("recorded" if f.name.startswith("recorded") else "hand-written")
    return out


MASTER_XPUB = "tpubD6NzVbkrYhZ4XYa9MoLt4BiMZ4gkt2faZ4BcmKu2a9te4LDpQmvEz2L2yDERivHxFPnxXXhqDRkUNnQCpZggCyEZLBktV7VaSmwayqMJy1s"
XPUB_84 = "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M"
NOT_A_MNEMONIC = "Alpha, Beta, Gamma, Delta, Epsilon, Zeta, Eta, Theta, Iota, Kappa, Lambda, Mu"
# answers of the legacy firmware in the simulator, one fresh device per request (2026-12-06)
LEGACY_ANSWERS = {
    ("xpub m", "Confirm"): MASTER_XPUB,
    ("xpub m/84h/1h/0h", "Confirm"): XPUB_84,
    ("xpub m/44h/1h/xyz", "Confirm"): 'error: Invalid path: "m/44h/1h/xyz"',
    ("xpub", "Confirm"): 'error: Invalid path: ""',
    ("hello", "Confirm"): NO_APP,
    ("a" * 17, "Confirm"): NO_APP,
    (NOT_A_MNEMONIC, "Confirm"): NO_APP,
    ("9" * 48, "Confirm"): NO_APP,
    ("frobnicate 1 2 3", "Cancel"): "error: User cancelled",
    ("0" * 48, "Cancel"): "error: User cancelled",
}
KNOWN_GAPS = {("xpub m", "Confirm"), ("xpub m/84h/1h/0h", "Confirm")}   # the models hold one xpub (IMP-007)


def probe_answer(line: str) -> str | None:
    """What the model answered to the host; None when it answered nothing."""
    if line.startswith("{"):
        try:
            line = json.loads(line)["answer"]
        except ValueError:
            pass
    m = re.search(r"result=(.*)$", line)
    if not m:
        return line[:140]
    raw = m.group(1)
    inner = re.match(r"Some\((.*)\)$", raw)
    if inner:
        raw = inner.group(1)
    if raw in ("None", "None)"):
        return None
    try:
        v = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return raw[:140]
    return v if isinstance(v, str) else raw[:140]


def legacy_answers(tree: Path) -> dict:
    meta = load(tree / "spec/stories/legacy_v1.json")["test_mnemonic"]
    own = "wpkh([%s/44h/1h/0h]%s/0/*)" % (meta["fingerprint"], meta["xpub_m44h1h0h"])
    out = dict(LEGACY_ANSWERS)
    out.update({
        (meta["phrase"], "Cancel"): "error: User cancelled",
        (own, "Confirm"): NO_APP,                      # no name marker, no multisig wrapper
        ("sh(" + own + ")", "Confirm"): "success",     # detected by the wrapper, named "Untitled"
        ("X&" + own, "Cancel"): "error: User cancelled",
    })
    return out


def build_probes(tree: Path) -> list[list]:
    ex = next((st["request"] for f in sorted((tree / "spec/stories").glob("*.json"))
               for s in load(f).get("stories", []) for st in s["steps"]
               if st.get("action") == "host" and st["request"].startswith("addwallet")), None)
    sign = command(tree, "sign")["example"]["request"]
    foreign = (lambda origin: re.sub(r"\[[0-9a-f]{8}/[^]]+\]", lambda _m: "[f5b2a08c" + origin + "]", ex, count=1)) if ex else None
    own = [re.sub(r"\[[0-9a-f]{8}/[^]]+\]", lambda _m: "[f5b2a08c/44h/1h/0h]", ex, count=1), "Confirm"] if ex else []
    meta = load(tree / "spec/stories/legacy_v1.json")["test_mnemonic"]
    return [
        ["xpub m/44h/1h/0h", "Confirm"],
        ["xpub m", "Confirm"],
        ["xpub m/84h/1h/0h", "Confirm"],
        ["xpub m/44h/1h/xyz", "Confirm"],
        ["xpub", "Confirm"],
        ["hello", "Confirm"],
        ["a" * 17, "Confirm"],
        [NOT_A_MNEMONIC, "Confirm"],
        ["9" * 48, "Confirm"],
        ["frobnicate 1 2 3", "Cancel"],
        ["0" * 48, "Cancel"],
        [meta["phrase"], "Cancel"],
        ["wpkh([%s/44h/1h/0h]%s/0/*)" % (meta["fingerprint"], meta["xpub_m44h1h0h"]), "Confirm"],
        ["sh(wpkh([%s/44h/1h/0h]%s/0/*))" % (meta["fingerprint"], meta["xpub_m44h1h0h"]), "Confirm"],
        ["X&wpkh([%s/44h/1h/0h]%s/0/*)" % (meta["fingerprint"], meta["xpub_m44h1h0h"]), "Cancel"],
    ] + ([own, [foreign("/49h/1h/0h"), "Confirm"], [foreign("/44h/1h/0h"), "Confirm"], [foreign("/84h/1h/0h"), "Confirm"]] if ex else []) + [
        [sign, "Cancel"],
    ]


def compare_to_legacy(tree: Path, probes: list[list], py_lines: list[str], rs_lines: list[str]) -> list[dict]:
    """One row per probe whose legacy answer is known: do the models answer the same?"""
    expected = legacy_answers(tree)
    rows = []
    for (request, confirm), a, b in zip(probes, py_lines, rs_lines):
        key = (request, confirm or "Confirm")
        if key not in expected:
            continue
        py_ans, rs_ans = probe_answer(a), probe_answer(b)
        row = {"request": request[:90], "confirm": confirm, "legacy": expected[key], "python": py_ans, "rust": rs_ans}
        first = lambda line: (re.search(r"popup=(\S+)", line).group(1) if re.search(r"popup=(\S+)", line) else "none")
        if request.startswith("addwallet"):
            # the models cannot verify an xpub: compare the first popup only
            # (legacy: warning for a foreign fingerprint, none for the test fingerprint)
            want = "prompt" if "f5b2a08c" in request else "wallet_confirm"
            row.update(python_matches=first(a) == want, rust_matches=first(b) == want)
        else:
            row.update(python_matches=py_ans == expected[key], rust_matches=rs_ans == expected[key])
        row["known_gap"] = key in KNOWN_GAPS
        rows.append(row)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    ap.add_argument("--pristine", required=True)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    tree, pristine = Path(args.tree).resolve(), Path(args.pristine).resolve()
    if (tree / ".git").exists() or (pristine / ".git").exists():
        raise SystemExit("refusing to run inside a git checkout: use a plain copy (git archive)")
    if tree == pristine:
        raise SystemExit("--tree and --pristine must be different directories")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CARGO_TARGET_DIR=str(tree.parent / "target"), CARGO_BUILD_JOBS="6")
    py = [args.python]
    results = {"tree": str(tree), "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "baseline": {}, "mutants": [], "probes": {}}

    restore(tree, pristine)
    base_val = validate(tree, env, py[0])
    base_cargo = cargo(tree, env)
    results["baseline"] = {"validate_spec": {k: v for k, v in base_val.items() if k != "first_error"},
                           "cargo": {k: v for k, v in base_cargo.items() if k != "out"}}
    print("baseline:", json.dumps(results["baseline"]))
    if base_val["rc"] != 0 or base_cargo["rc"] != 0:
        print("baseline is not green, stopping")
        print(base_val["first_error"], base_cargo["out"][-600:])
        return 1

    tier = tiers(tree)
    for mid, defect, apply in MUTANTS:
        restore(tree, pristine)
        rec = {"id": mid, "defect": defect}
        try:
            rec["change"] = apply(tree)
            rec["compile_rc"], _, _ = run([py[0], "tools/compile_spec.py"], tree, env)
            val = validate(tree, env, py[0])
            car = cargo(tree, env)
            rec.update(validate_rc=val["rc"], integrity_errors=val["integrity_errors"], stories_failed=val["stories_failed"],
                       first_error=val["first_error"], cargo_rc=car["rc"], cargo_result=car["result"],
                       seconds=val["seconds"] + car["seconds"])
            killers = {tier.get(s, "?") for s in val["stories_failed"]}
            rec["killed_by"] = sorted(killers)
            if val["rc"] == 0 and car["rc"] == 0:
                rec["verdict"] = "alive"
            elif killers and killers <= {"nightly"} and val["integrity_errors"] == 0 and car["rc"] == 0:
                rec["verdict"] = "nightly only"
            else:
                rec["verdict"] = "killed"
        except Equivalent as e:
            rec.update(verdict="equivalent", change=str(e))
        except NotApplicable as e:
            rec.update(verdict="not applicable", change=str(e))
        results["mutants"].append(rec)
        print(f"{mid:6} {rec['verdict']:14} {len(rec.get('stories_failed', [])):3} stories  cargo rc {rec.get('cargo_rc')}  "
              f"{rec.get('seconds', 0):6.1f}s  {defect}")

    restore(tree, pristine)
    probes = build_probes(tree)
    probe_file = tree.parent / "probes.json"
    probe_file.write_text(json.dumps(probes), encoding="utf-8")
    rc, out, _ = run([py[0], "-c", PROBE_PY, str(tree / "python"), str(probe_file)], tree, env)
    results["probes"]["python_model"] = [l[6:] for l in out.splitlines() if l.startswith("PROBE ")]
    (tree / "rust/model/tests/zz_probe.rs").write_text(PROBE_RS, encoding="utf-8")
    penv = dict(env, SPECTE_PROBES=str(probe_file))
    rc, out, _ = run(["cargo", "test", "-q", "-p", "specte-model", "--offline", "--test", "zz_probe", "--", "--nocapture"],
                     tree / "rust", penv)
    results["probes"]["rust_model"] = [l[6:] for l in out.splitlines() if l.startswith("PROBE ")]
    comparison = compare_to_legacy(tree, probes, results["probes"]["python_model"], results["probes"]["rust_model"])
    results["probes"]["legacy_comparison"] = comparison
    results["probes"]["python_matches"] = sum(1 for r in comparison if r["python_matches"])
    results["probes"]["rust_matches"] = sum(1 for r in comparison if r["rust_matches"])
    results["probes"]["compared"] = len(comparison)
    restore(tree, pristine)
    dirty = [rel for rel in TOUCHED if (pristine / rel).exists() and sha(pristine / rel) != sha(tree / rel)]
    results["restored"] = not dirty
    results["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    Path(args.out).write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    alive = [r["id"] for r in results["mutants"] if r["verdict"] == "alive"]
    nightly = [r["id"] for r in results["mutants"] if r["verdict"] == "nightly only"]
    same = [r["id"] for r in results["mutants"] if r["verdict"] == "equivalent"]
    same_part = f", equivalent {len(same)} {same}" if same else ""
    print(f"\nseeded defects: {len(results['mutants'])}, alive {len(alive)} {alive}, nightly only {len(nightly)} {nightly}"
          f"{same_part}, tree restored: {results['restored']}")
    print("\nprobes (python model | rust model):")
    for req, a, b in zip(probes, results["probes"]["python_model"], results["probes"]["rust_model"]):
        print(f"  {req[:70]!r}\n    py: {a[:230]}\n    rs: {b[:230]}")
    print(f"\nprobes with a recorded legacy answer: {results['probes']['compared']}; "
          f"python model answers like legacy: {results['probes']['python_matches']}, "
          f"rust model: {results['probes']['rust_matches']} (known gaps included)")
    for r in comparison:
        if not (r["python_matches"] and r["rust_matches"]):
            tag = "differs (known gap)" if r["known_gap"] else "differs"
            print("  %s: %r %s | legacy %r | py %r | rs %r" % (
                tag, r["request"][:60], r["confirm"], r["legacy"][:90], str(r["python"])[:90], str(r["rust"])[:90]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
