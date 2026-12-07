#!/usr/bin/env python3
"""Experiment D: what the firmware answers to `fingerprint` and `xpub <path>` after a recovery
phrase was entered on the device, next to what each wallet core computes for the same phrase.

Usage: wallet_diff.py <tree> <probe binary> <out.json>
"""
import json
import pathlib
import subprocess
import sys

tree = pathlib.Path(sys.argv[1]).resolve()
probe = sys.argv[2]
out = pathlib.Path(sys.argv[3])
sys.path[:0] = [str(tree / "python"), str(tree / "tools")]
import crawl_legacy as C  # noqa: E402

PATHS = ["m/44h/1h/0h", "m/49h/1h/0h", "m/84h/1h/0h", "m/86h/1h/0h", "m/48h/1h/0h/1h", "m/48h/1h/0h/2h",
         "m/44h/1h/0h/0/0", "m/84h/1h/1h"]
PHRASES = {
    "test": "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
    "zoo": "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong",
    "crawler": C.PHRASE,
}
REQUESTS = ["fingerprint", *[f"xpub {p}" for p in PATHS]]


def core_answers(phrase):
    rows = subprocess.run([probe, phrase, "regtest", *REQUESTS], capture_output=True, text=True, check=True).stdout
    return {r["request"]: r for r in map(json.loads, rows.splitlines())}


def buttons(snap):
    return [(C.normalize_label(b.get("text", "")), b.get("text", "")) for b in snap.get("buttons", []) if b.get("text")]


def at_main_menu(snap):
    return snap.get("screen") == "Menu" and not snap.get("popup") and any(n == "Wallets" for n, _ in buttons(snap))


def firmware(phrase):
    rec = {"screens": [], "answers": {}, "error": None}
    d = None
    try:
        d = C.new_session()
        snap = C.boot(d, {"boot_sids": set()})
        rec["screens"].append(C.short(snap))
        d.click(next(t for n, t in buttons(snap) if n == "Enter recovery phrase"))
        snap = C.observe(d)
        rec["screens"].append(C.short(snap) + " " + str([n for n, _ in buttons(snap)]))
        d.enter_mnemonic(phrase)
        snap = C.observe(d, quiet=1.5)
        rec["screens"].append("after the phrase: " + C.short(snap) + " " + str([n for n, _ in buttons(snap)]))
        if not at_main_menu(snap):
            done = next((t for n, t in buttons(snap) if n in ("Done", "<DONE>", "Next")), None)
            if done is None:
                raise RuntimeError("no way on from the recovery screen")
            d.click(done)
            snap = C.observe(d)
            rec["screens"].append(f"after {done!r}: " + C.short(snap) + " " + str([n for n, _ in buttons(snap)]))
        if not at_main_menu(snap):
            raise RuntimeError("not at the main menu")
        for req in REQUESTS:
            rec["answers"][req] = d.host_query(req).decode("utf-8", "replace")
    except Exception as ex:  # noqa: BLE001
        rec["error"] = f"{type(ex).__name__}: {str(ex)[:300]}"
    finally:
        if d is not None:
            try:
                d.close()
            except Exception:  # noqa: BLE001
                pass
    return rec


result = {}
for name, phrase in PHRASES.items():
    fw = firmware(phrase)
    cores = core_answers(phrase)
    rows = []
    for req in REQUESTS:
        c = cores[req]
        fw_answer = fw["answers"].get(req)
        rows.append({"request": req, "firmware": fw_answer, "table": c["table"], "core": c["core"], "core_error": c["core_error"],
                     "table_matches": fw_answer == c["table"], "core_matches": fw_answer == c["core"]})
    result[name] = {"screens": fw["screens"], "error": fw["error"], "rows": rows}
    print(f"== {name}: {fw['screens']} {fw['error'] or ''}", flush=True)
    for r in rows:
        tag = "core" if r["core_matches"] else ("table" if r["table_matches"] else "NEITHER")
        print(f"   {r['request']:22} firmware={str(r['firmware'])[:22]:22} core={r['core'][:22] or 'ERR ' + str(r['core_error']):22} "
              f"table={'same' if r['table_matches'] else 'differs':7} -> {tag}", flush=True)
out.write_text(json.dumps(result, indent=1, ensure_ascii=False))
print(f"wrote {out}")
