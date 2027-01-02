"""Compares the upstream SeedSigner with the Rust SeedSigner frontend, story by story and key
by key, and writes a browsable report.

Inputs: the recording of the reference executor (the actual upstream application,
``ref/ssref/executor.py``) and the recording of the Rust frontend (the test
``device/tests/seedsigner_stories.rs`` with ``SPECTE_STORY_OUT``), made from the same
stories (``spec/seedsigner/stories/*.json``).

What is compared, step by step (a step is one press of a button, or the screen before the
first): the screen (by the upstream's class name), the title, the buttons and their order,
where the focus is (the selected button, or the top bar), and on the entry of a word the
letters the keyboard takes and the words that match. The pixels are shown side by side and
are not judged: the fonts and the icons differ by design (README, "A mirror, not a fork").

Usage::

    python3 compare.py --reference ref/out --rust evidence/stories-rust --out evidence/comparison
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil


def focus_of(step: dict, side: str) -> str:
    if side == "reference":
        nav = step.get("top_nav") or {}
        if nav.get("selected"):
            return "top"
        sel = step.get("selected_button")
        return "-" if sel is None else str(sel)
    note = step.get("note") or ""
    m = re.search(r"focus=(top|\d+)", note)
    return m.group(1) if m else "-"


def letters_of(step: dict, side: str) -> str:
    if side == "reference":
        return "".join(sorted(step.get("possible_alphabet") or ""))
    keys = [k for k in (step.get("keys") or []) if len(k) == 1]
    return "".join(sorted(keys))


def words_of(step: dict, side: str) -> list:
    if side == "reference":
        return list(step.get("possible_words") or [])
    return list(step.get("labels") or [])


def rows_of(reference: list, rust: list) -> tuple:
    """The steps of both sides by the number of keys played before them."""
    by_keys = {}
    for st in rust:
        by_keys[st["keys_played"]] = st
    out = []
    for ref in reference:
        r = by_keys.get(ref["keys_played"])
        out.append((ref, r))
    return out


def letters_len_of(step: dict, side: str) -> int:
    """How many letters the entry shows: the locked ones and the one over the cursor (the
    upstream's `letters`; the reference keeps the count, never the letters, for they are
    the secret being typed)."""
    if side == "reference":
        return int(step.get("letters_len") or 0)
    m = re.search(r"(\d+) letters", step.get("note") or "")
    return int(m.group(1)) if m else 0


def compare_step(ref: dict, rust: dict) -> dict:
    flags = {}
    # The upstream's View is the identity of a screen on both sides: the reference records
    # the Destination the controller runs, the Rust frontend names the View it mirrors.
    flags["view"] = (ref.get("view") or "") == (rust.get("screen") or "")
    flags["title"] = (ref.get("title") or "").strip() == (rust.get("title") or "").strip()
    # The Rust console marks a keyboard screen with the button "<top>" (its top bar); the
    # upstream lists no buttons there.
    rust_buttons = list(rust.get("buttons") or [])
    if rust_buttons == ["<top>"]:
        rust_buttons = []
    flags["buttons"] = list(ref.get("buttons") or []) == rust_buttons
    nav = ref.get("top_nav") or {}
    flags["top_nav"] = {"back": bool(nav.get("back")), "power": bool(nav.get("power"))} == {
        "back": bool((rust.get("top_nav") or {}).get("back")),
        "power": bool((rust.get("top_nav") or {}).get("power")),
    }
    flags["focus"] = focus_of(ref, "reference") == focus_of(rust, "rust")
    if "possible_alphabet" in ref:
        flags["letters"] = letters_of(ref, "reference") == letters_of(rust, "rust")
        flags["letters_len"] = letters_len_of(ref, "reference") == letters_len_of(rust, "rust")
        flags["words"] = words_of(ref, "reference")[:32] == words_of(rust, "rust")[:32]
    return flags


# The camera is where the reference and the Rust frontend part by construction: the
# reference executor has none (the upstream shows its Hardware Error screen), while the
# Rust simulator has a virtual one (frames come on the console). A story is compared up to
# the first step that needs a camera; the rest is not compared, and said so.
CAMERA_VIEWS = ("ScanView", "CameraConnectionErrorView")


def needs_camera(ref: dict | None, rust: dict | None) -> bool:
    return (ref is not None and ref.get("view") in CAMERA_VIEWS) or (rust is not None and rust.get("screen") == "ScanView")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--rust", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pinned", default="cffdf248151ed1b7fc1984c5ee3aa198db756e3c")
    args = ap.parse_args(argv)
    os.makedirs(os.path.join(args.out, "img"), exist_ok=True)
    stories = sorted(f[:-5] for f in os.listdir(args.reference) if f.endswith(".json") and os.path.exists(os.path.join(args.rust, f)))
    totals = {"stories": 0, "steps": 0, "equal": 0, "divergent": 0}
    kinds: dict = {}
    sections = []
    for name in stories:
        with open(os.path.join(args.reference, name + ".json"), encoding="utf-8") as f:
            ref = json.load(f)
        with open(os.path.join(args.rust, name + ".json"), encoding="utf-8") as f:
            rust = json.load(f)
        totals["stories"] += 1
        rows = []
        story_div = 0
        at_camera = False
        for i, (r, u) in enumerate(rows_of(ref["steps"], rust["steps"])):
            if not at_camera and needs_camera(r, u):
                at_camera = True
            if at_camera:
                totals["not_compared"] = totals.get("not_compared", 0) + 1
                rows.append({"n": i, "keys": r.get("keys_played"), "key": r.get("key"), "ref": r, "rust": u, "flags": {}, "equal": None, "ref_img": None, "rust_img": None})
                continue
            totals["steps"] += 1
            if u is None:
                flags = {"screen": False}
            else:
                flags = compare_step(r, u)
            equal = all(flags.values())
            totals["equal" if equal else "divergent"] += 1
            story_div += 0 if equal else 1
            for k, ok in flags.items():
                if not ok:
                    kinds[k] = kinds.get(k, 0) + 1
            pair = []
            for side, st in (("ref", r), ("rust", u)):
                if st and st.get("frame"):
                    src = os.path.join(args.reference if side == "ref" else args.rust, st["frame"])
                    dst = f"{name}-{i:03d}-{side}.png"
                    try:
                        shutil.copyfile(src, os.path.join(args.out, "img", dst))
                        pair.append(dst)
                    except OSError:
                        pair.append(None)
                else:
                    pair.append(None)
            rows.append(
                {
                    "n": i,
                    "keys": r.get("keys_played"),
                    "key": r.get("key"),
                    "ref": r,
                    "rust": u,
                    "flags": flags,
                    "equal": equal,
                    "ref_img": pair[0],
                    "rust_img": pair[1],
                }
            )
        sections.append({"name": name, "error": ref.get("error"), "steps": len(rows), "divergent": story_div, "rows": rows})
    # ---- the page
    page = []
    page.append("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>SeedSigner: upstream and the Rust frontend</title>")
    page.append("<style>body{font:14px/1.4 system-ui,sans-serif;margin:24px;background:#111;color:#ddd}h1{font-size:22px}h2{font-size:18px;margin-top:32px}"
                "table{border-collapse:collapse;width:100%;margin:8px 0 24px}td,th{border:1px solid #333;padding:4px 6px;vertical-align:top;font-size:13px}"
                "th{background:#222;text-align:left}img{width:240px;height:240px;image-rendering:pixelated;display:block}td.pair{white-space:nowrap}"
                ".ok{color:#30d158}.bad{color:#ff5700;font-weight:600}.muted{color:#777}code{font-size:12px;color:#9cf}"
                ".summary td,.summary th{font-size:14px}.flag{display:inline-block;margin-right:6px}</style></head><body>")
    page.append(f"<h1>SeedSigner: the upstream and the Rust frontend, key by key</h1>")
    page.append(f"<p>Reference: the actual upstream application (SeedSigner/seedsigner at <code>{args.pinned}</code>), driven by "
                f"<code>ref/ssref/executor.py</code>. Rust: <code>specte-seedsigner</code> behind <code>specte-device::Session</code>, "
                f"the same stories (<code>spec/seedsigner/stories</code>), recorded by <code>device/tests/seedsigner_stories.rs</code>. "
                f"One row is one press of a button; the frames are shown as they were drawn and are not judged.</p>")
    page.append("<table class='summary'><tr><th>stories</th><th>steps compared</th><th>steps equal</th><th>steps divergent</th><th>divergences by what differs</th></tr>")
    page.append(f"<tr><td>{totals['stories']}</td><td>{totals['steps']}</td><td class='ok'>{totals['equal']}</td><td class='bad'>{totals['divergent']}</td>"
                f"<td>{html.escape(json.dumps(kinds))}</td></tr></table>")
    page.append(f"<p class='muted'>{totals.get('not_compared', 0)} steps were not compared: a story is compared up to the first step that needs a camera, "
                f"which the reference executor does not have (the upstream shows its Hardware Error screen) and the Rust simulator does (frames come on its console).</p>")
    page.append("<p class='muted'>What is compared: the screen (by the upstream's class name), the title, the buttons in their order, where the focus is "
                "(the selected button or the top bar), and on the entry of a word the letters the keyboard takes and the words that match. "
                "A step of the upstream with no step of the Rust frontend at the same number of keys is a divergence.</p>")
    for sec in sections:
        page.append(f"<h2 id='{sec['name']}'>{html.escape(sec['name'])} — {sec['steps']} steps, "
                    f"<span class='{'ok' if not sec['divergent'] else 'bad'}'>{sec['divergent']} divergent</span></h2>")
        page.append("<table><tr><th>#</th><th>key</th><th>upstream</th><th>Rust</th><th>frames</th></tr>")
        for row in sec["rows"]:
            r, u = row["ref"], row["rust"]
            ref_txt = f"<b>{html.escape(str(r.get('view')))}</b> <span class='muted'>{html.escape(str(r.get('screen')))}</span> {html.escape(str(r.get('title') or ''))}<br><span class='muted'>{html.escape(' | '.join(r.get('buttons') or []))}</span><br>focus {html.escape(focus_of(r, 'reference'))}"
            if "possible_alphabet" in r:
                ref_txt += f"<br>letters {html.escape(letters_of(r, 'reference'))}<br>words {html.escape(' '.join(words_of(r, 'reference')[:6]))}"
            if u is None:
                rust_txt = "<span class='bad'>no step</span>"
            else:
                rust_txt = f"<b>{html.escape(str(u.get('screen')))}</b> {html.escape(str(u.get('title') or ''))}<br><span class='muted'>{html.escape(' | '.join(u.get('buttons') or []))}</span><br>focus {html.escape(focus_of(u, 'rust'))}"
                if "possible_alphabet" in r:
                    rust_txt += f"<br>letters {html.escape(letters_of(u, 'rust'))}<br>words {html.escape(' '.join(words_of(u, 'rust')[:6]))}"
            if row["equal"] is None:
                flags = "<span class='muted'>not compared: the camera</span>"
            else:
                flags = "".join(f"<span class='flag {'ok' if ok else 'bad'}'>{k}</span>" for k, ok in row["flags"].items())
            imgs = ""
            for label, img in (("upstream", row["ref_img"]), ("Rust", row["rust_img"])):
                imgs += f"<div>{label}<br>" + (f"<img src='img/{img}' alt='{label}'>" if img else "<span class='muted'>no frame</span>") + "</div>"
            page.append(f"<tr><td>{row['n']}</td><td><code>{html.escape(str(row['key']))}</code><br>{flags}</td><td>{ref_txt}</td><td>{rust_txt}</td><td class='pair'>{imgs}</td></tr>")
        page.append("</table>")
    page.append("</body></html>")
    with open(os.path.join(args.out, "index.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(page))
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"pinned": args.pinned, **totals, "kinds": kinds, "stories": [{"name": s["name"], "steps": s["steps"], "divergent": s["divergent"]} for s in sections]}, f, indent=1)
    print(json.dumps({**totals, "kinds": kinds}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
