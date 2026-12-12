#!/usr/bin/env python3
"""The legacy simulator's own answers over its host port for the test mnemonic of the spec: the
canonical key of each derivation whose screen of a master public key was recorded (#199), and the
fingerprint. Read-only: it drives nothing but the recovered vector.

    python3 docs/research/experiments/2026-12-11-qr-payloads/199/legacy_xpub_answers.py > legacy-xpub-answers.json

Run from the root of the worktree, where the simulator can start (one at a time); the first five
steps of the story `qr.xpub_multisig` recover the vector through the harness."""
import json
import sys

sys.path.insert(0, "python")
sys.path.insert(0, "tools")
from specter_harness.device import DeviceSession  # noqa: E402
import crawl_legacy as C  # noqa: E402
import run_stories as R  # noqa: E402

story = next(s for s in json.load(open("spec/stories/qr_payloads_v1.json"))["stories"] if s["id"] == "qr.xpub_multisig")
d = DeviceSession(target="legacy_sim", fresh=True, screenshots=False)
try:
    d.current_screen(timeout=60)
    for st in story["steps"][:5]:
        C.perform(d, [{"do": st["action"], **{k: v for k, v in st.items() if k in ("label", "value")}}])
        cur = R.observe(d, R.FIRST_WAIT)[-1]
    assert cur.get("title") == "What do you want to do?", cur.get("title")
    out = {}
    for path in ("m/84h/1h/0h", "m/86h/1h/0h", "m/49h/1h/0h", "m/48h/1h/0h/2h", "m/48h/1h/0h/1h", "m/84h/1h/5h/7h", "m/44h/1h/0h"):
        out[path] = d.host_query("xpub " + path).decode()
    out["fingerprint"] = d.host_query("fingerprint").decode()
    print(json.dumps(out, indent=1))
finally:
    d.close()
