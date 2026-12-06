#!/usr/bin/env python3
"""Context pack for diverging recorded paths, generated for an agent brief.

The first minutes of every unit went into rediscovery: which step diverges, what
the firmware showed there, what the spec model shows instead, which state it is
in, which transitions leave it and which legacy code stands for it. This prints
all of that from the recording, the model and the maps, so a unit starts at the
cause. It changes nothing: read-only over spec/, the stories and the maps.

    .venv/bin/python tools/divergence_context.py crawl.010 edge.009
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from specter_harness.spec import SpecError, SpecModel, SYMBOL_ALIASES, load_spec  # noqa: E402
import validate_spec  # noqa: E402
from crawl_legacy import CRAWL_FILE, recorded_stories  # noqa: E402

# the numbers the suites were generated with (`crawl_legacy.py stories --max 40`): an id
# names a path only for the same recording and the same limits
MAX_STORIES, MAX_EDGES = 40, 60

MAX_PATHS = 4          # packs per call: a brief stays readable
MAX_TRANSITIONS = 16


def compact(obj: object, limit: int = 520) -> str:
    text = json.dumps(obj, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + " ..."


def act(model: SpecModel, st: dict) -> dict:
    """One story step, exactly as tools/validate_spec.py replays it."""
    action = st["action"]
    if action == "pin":
        return model.act_pin(st["value"])
    if action == "click":
        return model.act({"do": "click", "label": st["label"]})
    if action in ("text", "digits", "mnemonic"):
        return model.act({"do": action, "value": st["value"]})
    if action == "key":
        key = SYMBOL_ALIASES.get(st["value"], st["value"])
        try:
            return model.act({"do": "key", "value": key})
        except SpecError:
            return model.act({"do": "click", "label": key})   # the firmware's '<DONE>' is a click on 'Done'
    if action == "host":
        return model.act({"do": "host", "request": st["request"], "confirm": st.get("confirm")})
    raise SpecError(f"unknown action {action!r}")


def step_label(st: dict) -> str:
    a = st.get("action")
    if not a:
        return "expect"
    detail = st.get("label") or st.get("value") or st.get("request") or ""
    return f"{a} {detail}".strip()


def legacy_sources(spec: dict, state: str | None, template: str | None) -> list[str]:
    path = ROOT / "spec" / "legacy-map.json"
    if not path.exists():
        return []
    out = []
    for area in json.loads(path.read_text()).get("areas", {}).values():
        for item in area if isinstance(area, list) else []:
            links = item.get("spec") or {}
            if (state and state in links.get("states", [])) or (template and template in links.get("templates", [])):
                leg = item.get("legacy") or {}
                out.append(f"{item.get('id')}  [{item.get('status')}]  {leg.get('file', '')}:{leg.get('line', '')}")
    return out[:8]


def pack(spec: dict, story: dict) -> str:
    errors = validate_spec.replay(spec, story)
    sid = story["id"]
    if not errors:
        return f"### {sid}\nreplays in the spec model now (the work list is stale for it)\n"
    lines = [f"### {sid}: {story.get('description', '')[:110]}", f"first divergence: {errors[0]}"]
    if len(errors) > 1:
        lines.append(f"also: {errors[1][:160]}")
    setup = story.get("setup", {})
    variables = dict(setup.get("vars", {}))
    variables["test_mnemonic"] = True
    model = SpecModel(spec, start=setup.get("state", "boot"), variables=variables)
    last = model.trace[-1]
    failed: SpecError | None = None
    before = model.state
    i = -1
    for i, st in enumerate(story["steps"]):
        if st.get("action"):
            before = model.state
            try:
                last = act(model, st)
            except SpecError as e:
                failed = e
                lines.append(f"step {i} ({step_label(st)}): the model raises: {e}")
                break
        if st.get("expect") and not failed:
            # the comparison of validate_spec.replay decides where it diverges; stop at that step
            probe = validate_spec.replay(spec, {**story, "steps": story["steps"][: i + 1]})
            if probe and probe[0].startswith(f"step {i}:"):
                lines.append(f"step {i} ({step_label(st)}): expected {compact(st['expect'], 300)}")
                break
    state = model.state
    lines.append(f"path so far: " + " > ".join(step_label(s) for s in story["steps"][: i + 1])[:300])
    lines.append(f"state: {state!r}   stack: {model.stack[-4:]}")
    lines.append(f"model shows: {compact(last)}")
    row = spec.get("states", {}).get(state)
    if row is not None:
        lines.append(f"spec state {state!r}: {compact(row)}")
    outs = [t for t in spec["transitions"] if t.get("from") == state]
    lines.append(f"transitions from {state!r} ({len(outs)}):")
    for t in outs[:MAX_TRANSITIONS]:
        act_txt = f"{t.get('do')} {t.get('arg', '')}".rstrip()
        target = t.get("to") or ("push " + t["push"] if t.get("push") else "?")
        guard = f"  [when {t['when']}]" if t.get("when") else ""
        lines.append(f"    {act_txt} -> {target}{guard}")
    # the variables the outgoing guards read, with the model's values: a guard that
    # silently does not fire is the most common cause
    names: list[str] = []
    for t in outs:
        for tok in re.findall(r"[A-Za-z_][\w.]*", t.get("when") or ""):
            if tok not in ("and", "or", "not", "in", "True", "False", "None") and tok not in names:
                names.append(tok)
    if names:
        vals = {n: str(model.vars.get(n))[:40] for n in names[:14]}
        lines.append(f"guard variables in the model: {vals}")
    template = (row or {}).get("screen")
    src = legacy_sources(spec, state, template)
    if src:
        lines.append("legacy sources mapped to it (spec/legacy-map.json):")
        lines += [f"    {s}" for s in src]
    if failed is not None and before != state:
        lines.append(f"(the model was in {before!r} before the failing step)")
    return "\n".join(lines) + "\n"


def main() -> int:
    spec = load_spec()
    ids = sys.argv[1:]
    if not ids:
        print(__doc__)
        return 2
    # a diverging path is not a committed story: rebuild it from the recording, by id
    ctx = json.loads(CRAWL_FILE.read_text())
    by_id = {s["id"]: s for s in recorded_stories(ctx, MAX_STORIES, MAX_EDGES)[0]}
    for sid in ids[:MAX_PATHS]:
        if sid not in by_id:
            print(f"### {sid}: no such story in the compiled spec")
            continue
        try:
            print(pack(spec, by_id[sid]))
        except Exception as e:  # noqa: BLE001 - a context pack must never stop a brief
            print(f"### {sid}: context pack failed: {type(e).__name__}: {e}\n")
    if len(ids) > MAX_PATHS:
        print(f"({len(ids) - MAX_PATHS} more paths without a context pack)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
