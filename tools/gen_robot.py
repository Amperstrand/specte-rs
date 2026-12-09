#!/usr/bin/env python3
"""Compile the user stories (spec/stories/*.json) into Robot Framework suites.

  python3 tools/gen_robot.py                 # writes tests/robot/generated/*.robot
  python3 tools/gen_robot.py --check         # fail if the committed suites are stale

One suite per story file, one test case per story. The suites are generated,
never edited by hand: change the JSON and regenerate. Run them with:

  .venv/bin/robot --pythonpath python --variable SPECTER_TARGET:spec tests/robot/generated
  tools/netns-exec .venv/bin/robot --pythonpath python --variable SPECTER_TARGET:legacy_sim ...
"""

from __future__ import annotations

import argparse
import re
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from specter_harness.spec import SYMBOL_ALIASES, load_spec  # noqa: E402

NIGHTLY = ROOT / "tests" / "robot" / "nightly"
OUT = ROOT / "tests" / "robot" / "generated"


def rf_str(text: str) -> str:
    """Escape a value for a Robot data cell."""
    if text == "":
        return "${EMPTY}"
    escaped = (text.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
               .replace("\t", "\\t").replace("\uf053", "\\uf053").replace("\uf00c", "\\uf00c")
               .replace("\uf054", "\\uf054").replace("\uf013", "\\uf013").replace("\uf019", "\\uf019")
               .replace("\uf067", "\\uf067").replace("\uf044", "\\uf044").replace("\uf1f8", "\\uf1f8")
               .replace("#", "\\#").replace("@", "\\@").replace("*", "\\*").replace("$", "\\$").replace(":", "\\:")
               .replace("=", "\\=").replace("${", "\\${"))
    # a run of two spaces is Robot's argument separator: escape the spaces
    escaped = re.sub(r" {2,}", lambda m: "\\ " * len(m.group(0)), escaped)
    # every private-use glyph (LVGL symbols) as a Robot \uXXXX escape: a raw one splits arguments
    escaped = re.sub(r"([\ue000-\uf8ff])", lambda m: "\\u%04x" % ord(m.group(1)), escaped)
    if escaped.startswith("- ") or escaped.startswith("+ ") or escaped.endswith(" "):
        escaped = escaped.rstrip() if escaped.endswith(" ") and not text.endswith(" ") else escaped
    return escaped


def rf_list(items: list) -> str:
    """Robot list literal: quoted strings so spaces, symbols and line breaks survive. A break is
    escaped twice: once for the Python literal Robot parses the list with, once for Robot's reader."""
    def one(i) -> str:
        literal = str(i).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace('"', '\\"')
        return '"' + literal.replace("\\", "\\\\") + '"'
    return "[" + ", ".join(one(i) for i in items) + "]"


def escape_expr(text: str) -> str:
    """Escape string for a Robot \\ escape syntax."""
    return rf_str(text)


def render_story(story: dict, meta: dict) -> list[str]:
    tags = story.get("tags", [])
    lines = []
    title = story["title"].replace("\n", " ")
    lines.append(f"{story['id']}")
    lines.append(f"    [Documentation]    {title}")
    lines.append(f"    [Tags]    {'    '.join(tags)}")
    lines.append("    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}")
    lines.append(f"    [Teardown]    Run Keywords    Save Story Trace    ${{OUTPUT DIR}}/traces/${{SPECTER_TARGET}}/{story['id']}.json")
    lines.append("    ...    AND    Stop Device")
    pending_action = False   # an action was emitted: the next expectation waits for the NEW screen
    for st in story["steps"]:
        a = st.get("action")
        e = st.get("expect") or {}
        if a:
            pending_action = True
        if a == "pin":
            lines.append(f"    Enter PIN    {rf_str(st['value'])}")
        elif a == "click":
            lines.append(f"    Click Button    {rf_str(st['label'])}")
        elif a == "text":
            lines.append(f"    Type Text    {rf_str(st['value'])}")
        elif a == "mnemonic":
            lines.append(f"    Enter Mnemonic    {rf_str(st['value'])}")
        elif a == "digits":
            lines.append(f"    Enter Digits    {rf_str(st['value'])}")
        elif a == "key":
            lines.append(f"    Press Key    {rf_str(st['value'])}")
        elif a == "host":
            args = [rf_str(st["request"]), rf_str(st.get("confirm", "Confirm"))]
            if "screen" in e:
                args.append(f"screen={rf_str(e['screen'])}")
            if "title" in e:
                args.append(f"title={rf_str(e['title'])}")
            if "title_prefix" in e:
                args.append(f"title_prefix={rf_str(e['title_prefix'])}")
            if "message" in e:
                args.append(f"message={rf_str(e['message'])}")
            if "note" in e:
                args.append(f"note={rf_str(e['note'])}")
            if "response" in e:
                args.append(f"response={rf_str(e['response'])}")
            if "response_regex" in e:
                args.append(f"response_regex={rf_str(e['response_regex'])}")
            if "response_psbt_sigs_like" in e:
                args.append(f"response_psbt_sigs_like={rf_str(e['response_psbt_sigs_like'])}")
            name = "Host Request And Confirm" if ("confirm" in st or "screen" in e) else "Host Request Should Return"
            if name == "Host Request Should Return":
                args = [rf_str(st["request"]), rf_str(e.get("response", ""))]
            lines.append(f"    {name}    " + "    ".join(args))
        if e and "screen" in e and a is None and (not pending_action or st.get("in_place")):
            # before any action: check the screen that is already up (boot screen)
            args = []
            for k in ("screen", "title", "note", "message", "title_contains", "title_prefix"):
                if k in e:
                    args.append(f"{k}={rf_str(e[k])}")
            if "buttons" in e:
                args.append(f"buttons={rf_list(e['buttons'])}")
            lines.append("    Current Screen Should Be    " + "    ".join(args))
            pending_action = False
        elif e and "screen" in e and a != "host":
            args = []
            for k in ("screen", "title", "note", "message", "title_contains", "title_prefix"):
                if k in e:
                    args.append(f"{k}={rf_str(e[k])}")
            if "buttons" in e:
                args.append(f"buttons={rf_list(e['buttons'])}")
            if "buttons_exact" in e:
                args.append(f"buttons_exact={rf_list(e['buttons_exact'])}")
            lines.append("    Device Should Show    " + "    ".join(args))
            pending_action = False
        elif e and "response" in e and a != "host":
            lines.append(f"    Host Request Should Return    {rf_str(st.get('request', ''))}    {rf_str(e['response'])}")
    return lines


def render_suite(story_file: Path, stories: list[dict], meta: dict) -> str:
    out = []
    out.append("*** Settings ***")
    out.append("Documentation     Generated from spec/stories/%s by tools/gen_robot.py - do not edit." % story_file.name)
    out.append("Library           specter_harness.keywords.SpecterLibrary")
    out.append("Suite Teardown    Stop Device")
    out.append("")
    out.append("*** Variables ***")
    out.append("${SPECTER_TARGET}       spec")
    out.append("${SPECTER_NETWORK}      regtest")
    out.append("")
    out.append("*** Test Cases ***")
    first = True
    for s in stories:
        lines = render_story(s, meta)
        if not first:
            out.append("")
        first = False
        out.extend(lines)
    out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 if generated suites differ from the committed ones")
    args = ap.parse_args()
    spec = load_spec()
    OUT.mkdir(parents=True, exist_ok=True)
    NIGHTLY.mkdir(parents=True, exist_ok=True)
    by_file: dict[str, list[dict]] = {}
    for s in spec["stories"]:
        by_file.setdefault(s["file"], []).append(s)
    stale = 0
    for fname, stories in sorted(by_file.items()):
        text = render_suite(Path(fname), stories, spec["story_meta"])
        # stories tagged "edge" are the nightly tier: validated everywhere, run outside the gate
        nightly = any("edge" in (s.get("tags") or []) for s in stories)
        target = (NIGHTLY if nightly else OUT) / (Path(fname).stem + ".robot")
        if args.check:
            if not target.exists() or target.read_text() != text:
                print(f"stale: {target}")
                stale += 1
        else:
            target.write_text(text)
            print(f"wrote {target.relative_to(ROOT)} ({len(stories)} tests)")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
