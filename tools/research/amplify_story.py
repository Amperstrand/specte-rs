#!/usr/bin/env python3
"""Mechanical amplification of one story (EXP-E, step 1).

  python3 tools/research/amplify_story.py --story wallets.rename                 # the variants: spec replay, repairs, rows
  python3 tools/research/amplify_story.py --story wallets.rename --json          # the same, machine-readable
  python3 tools/research/amplify_story.py --story wallets.rename --robot OUT.robot
                                                                                  # a Robot suite of the variants, written OUTSIDE the
                                                                                  # repository; run it on the spec model and legacy_sim
                                                                                  # (or replay stories on the loopback)

One operator changes the step list of the story at one point. Four operators, each chosen by the kind of
step and by the spec, not by a hand-written variant:

  drop_text       the first text step is dropped (the input stays empty)
  text_boundary   the first text step gets the value the confirming click would leave unchanged: the
                  variable that the click's transition sets from the text's variable, read from the model
  back_for_done   the click after the text step becomes the Back transition the spec has for that screen
  other_entry     the steps that lead into the text screen are replaced by another transition of the spec
                  that enters the same state from a state the story visited before (here: the title)

Everything after the changed step is repaired by replaying on the spec model: an expectation the model does
not meet is replaced by the one generated from the model's snapshot (screen, buttons, the title when the
state's own title is a literal); a click on a button the screen does not show, or that the model refuses, is
retied on the button at the same position among the buttons; a host answer is the model's. Where no repair
exists the variant ends with a generated assertion on its stopping screen. The repaired variants are then run
on the loopback (via loopback_shadow.py) and as Robot tests on legacy_sim by the caller: the legacy simulator
is the oracle ("keep only variants the legacy simulator accepts").

Nothing is written except where --robot says, and no device is started. tools/coverage.py, tools/gen_robot.py
and python/specter_harness/ are imported, never changed.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import coverage  # noqa: E402
import gen_robot  # noqa: E402
import story_coverage  # noqa: E402
import validate_spec  # noqa: E402
from specter_harness.expectations import check_expectation, snapshot_buttons, snapshot_template  # noqa: E402
from specter_harness.spec import SYMBOL_ALIASES, SpecError, alias, load_spec, normalize_label  # noqa: E402

BACK = normalize_label(alias(SYMBOL_ALIASES["<BACK>"]))


def norm(label: str | None) -> str:
    return normalize_label(alias(label or ""))


def new_model(spec: dict, story: dict, recs: list | None = None):
    """The model validate_spec.replay builds; with `recs`, the recorder of tools/coverage.py."""
    setup = story.get("setup", {})
    variables = dict(setup.get("vars", {}))
    variables["test_mnemonic"] = True
    if recs is None:
        return validate_spec.SpecModel(spec, start=setup.get("state", "boot"), variables=variables)

    def factory(*a, **k):
        m = coverage.Recording(*a, **k)
        m.fired = recs
        return m

    orig = validate_spec.SpecModel
    validate_spec.SpecModel = factory
    try:
        return validate_spec.SpecModel(spec, start=setup.get("state", "boot"), variables=variables)
    finally:
        validate_spec.SpecModel = orig


def do_action(m, st: dict) -> dict:
    a = st["action"]
    if a == "pin":
        return m.act_pin(st["value"])
    if a == "click":
        return m.act({"do": "click", "label": st["label"]})
    if a in ("text", "digits", "mnemonic"):
        return m.act({"do": a, "value": st["value"]})
    if a == "key":
        key = SYMBOL_ALIASES.get(st["value"], st["value"])
        try:
            return m.act({"do": "key", "value": key})
        except SpecError:
            return m.act({"do": "click", "label": key})
    if a == "host":
        return m.act({"do": "host", "request": st["request"], "confirm": st.get("confirm"), "expect": st.get("expect")})
    raise ValueError(f"unknown action {a!r}")


def literal_titles(spec: dict) -> set[str]:
    """States whose own title is a literal string (a menu title comes from the menu, a templated title
    from the variables): only those are asserted by a generated expectation."""
    out = set()
    for name, st in spec["states"].items():
        t = st.get("title")
        if isinstance(t, str) and t and "{{" not in t and "#" not in t and not any("\uE000" <= ch <= "\uF8FF" for ch in t):
            out.add(name)
    return out


def generated_expect(snap: dict, titled: set[str]) -> dict:
    """The assertion the spec model makes about its own snapshot: screen, buttons, a literal title."""
    e: dict = {"screen": snapshot_template(snap)}
    buttons = snapshot_buttons(snap)
    if buttons:
        e["buttons"] = list(buttons)
    if snap.get("state") in titled and snap.get("title"):
        e["title"] = snap["title"]
    return e


def original_pass(spec: dict, story: dict) -> list[dict]:
    """Replay the story; per step the snapshot, the state and the variables BEFORE it. Raises on any error."""
    m = new_model(spec, story)
    last = m.trace[-1]
    out = []
    response = None
    for st in story["steps"]:
        out.append({"snap": last, "state": m.state, "vars": dict(m.vars)})
        if st.get("action"):
            last = do_action(m, st)
            if st["action"] == "host":
                response = m.host_result
        if st.get("expect"):
            errs = check_expectation(last, st["expect"], response)
            if errs:
                raise RuntimeError(f"the original story fails on the spec model at {st!r}: {errs}")
    out.append({"snap": last, "state": m.state, "vars": dict(m.vars)})
    return out


def replay_repair(spec: dict, story: dict, steps: list[dict], cut: int) -> dict:
    """Replay `steps`; from index `cut` on, repair what the screen or the model refuses. Returns the
    variant's steps and the log of repairs. The variant is truncated where no repair exists."""
    titled = literal_titles(spec)
    m = new_model(spec, story, recs := [])
    last = m.trace[-1]
    out_steps: list[dict] = []
    repairs: list[str] = []
    response = None
    truncated_at = None

    def by_position(i: int, st: dict, why: str) -> bool:
        """Click the button at the position the original label had among the original buttons."""
        pre = st["_pre_buttons"]
        want = norm(st["label"])
        if want not in [norm(b) for b in pre]:
            return False
        pos = [norm(b) for b in pre].index(want)
        now = snapshot_buttons(last)
        if pos >= len(now) or norm(now[pos]) == want:
            return False
        repairs.append(f"step {i}: click {st['label']!r} {why}; clicked {now[pos]!r} at position {pos} among {now}")
        st["label"] = now[pos]
        return True

    for i, st in enumerate(steps):
        st = copy.deepcopy(st)
        a = st.get("action")
        if a == "click" and i >= cut and st.get("_orig") is not None and snapshot_buttons(last):
            # the spec model refuses a label the screen does not show on a templated menu row
            # (spec.py, _match_templated; #67): a button the screen does not show is repaired
            # before the model is asked
            if norm(st["label"]) not in [norm(b) for b in snapshot_buttons(last)]:
                by_position(i, st, "is not on the screen")
        if a:
            try:
                last = do_action(m, st)
                if a == "host":
                    response = m.host_result
            except SpecError as e:
                if not (i >= cut and a == "click" and st.get("_orig") is not None and by_position(i, st, f"refused ({e})")):
                    truncated_at = i
                    repairs.append(f"step {i}: {a} {st.get('label') or st.get('value') or st.get('request')!r} refused ({e}); variant ends here")
                    break
        if st.get("expect"):
            errs = check_expectation(last, st["expect"], response)
            if errs:
                if i < cut:
                    raise RuntimeError(f"before the change, step {i} fails: {errs}")
                st["expect"] = {"response": response} if a == "host" else generated_expect(last, titled)
                repairs.append(f"step {i}: expectation not met ({errs[0]}); generated {json.dumps(st['expect'])}")
        out_steps.append({k: v for k, v in st.items() if not k.startswith("_")})
    if truncated_at is not None:
        # a final assertion on the screen the variant stopped at
        if not out_steps or out_steps[-1].get("action"):
            out_steps.append({"expect": generated_expect(last, titled)})
            repairs.append(f"final assertion on the stopping screen: {json.dumps(out_steps[-1]['expect'])}")
    return {"steps": out_steps, "repairs": repairs, "truncated_at": truncated_at, "fired": recs}


def tag(steps: list[dict], pre: list[dict]) -> list[dict]:
    """Carry the original index and the buttons before each step, for the positional repair."""
    out = []
    for i, st in enumerate(steps):
        st = dict(st)
        st["_orig"] = i
        st["_pre_buttons"] = snapshot_buttons(pre[i]["snap"])
        out.append(st)
    return out


def plain_row(row: dict) -> dict:
    return {k: v for k, v in row.items() if k != "_flags"}


def variants_of(spec: dict, story: dict, pre: list[dict]) -> dict[str, tuple[list[dict], int, str]]:
    """The operators, applied once each where the story has the step they need."""
    steps = story["steps"]
    tagged = tag(steps, pre)
    out: dict[str, tuple[list[dict], int, str]] = {}
    text_at = next((i for i, s in enumerate(steps) if s.get("action") == "text"), None)
    if text_at is None:
        return out
    tr = spec["transitions"]

    # drop_text: the input stays empty
    v = [s for j, s in enumerate(tagged) if j != text_at]
    out["drop_text"] = (v, text_at, f"step {text_at} (text {steps[text_at]['value']!r}) dropped")

    # text_boundary: the value the confirming click leaves unchanged (the variable it sets from the text's)
    done = next((s for s in tagged[text_at + 1:] if s.get("action") == "click"), None)
    if done is not None:
        recs: list = []
        m = new_model(spec, story, recs)
        for s in steps[:text_at]:
            if s.get("action"):
                do_action(m, s)
        do_action(m, steps[text_at])
        text_row = recs[-1]
        sets = lambda r: (r.get("set") or {})   # load_spec(): {variable: '$source'}; the compiled spec: a list of ops
        if isinstance(text_row.get("set"), list):
            sets = lambda r: {op["key"]: "$" + str(op.get("from")) for op in r.get("set", []) if op.get("op") == "set_from"}
        text_vars = [k for k, v in sets(text_row).items() if v == "$text"]
        do_action(m, steps[done["_orig"]])
        row = recs[-1]
        keys = [k for k, v in sets(row).items() if v in {"$" + tv for tv in text_vars}]
        if keys:
            value = pre[text_at]["vars"].get(keys[0])
            v = copy.deepcopy(tagged)
            v[text_at]["value"] = value
            out["text_boundary"] = (v, text_at, f"step {text_at}: text {steps[text_at]['value']!r} -> {value!r}, the current {keys[0]} (row {tr.index(plain_row(row))} would leave it unchanged)")

    # back_for_done: a Back transition of the spec out of the text screen instead of the confirming click
    screen_state = pre[text_at]["state"]
    back_rows = [t for t in tr if t.get("from") == screen_state and t.get("do") == "click" and norm(t.get("arg")) == BACK]
    if done is not None and back_rows:
        v = copy.deepcopy(tagged)
        v[text_at + 1]["label"] = back_rows[0]["arg"]
        out["back_for_done"] = (v, text_at + 1, f"step {text_at + 1}: click {done['label']!r} -> {back_rows[0]['arg']!r} (row {tr.index(back_rows[0])})")

    # other_entry: another transition of the spec into the text screen, from a state visited before
    entered_by = next((k for k in range(text_at - 1, -1, -1) if pre[k]["state"] != screen_state and pre[k + 1]["state"] == screen_state), None)
    if entered_by is not None:
        used = {s.get("label") for s in steps[entered_by:text_at] if s.get("action") == "click"}
        tail_at = text_at - 1 if not steps[text_at - 1].get("action") else text_at   # keep the screen's own expectation
        for t in tr:
            if t.get("to") != screen_state or t.get("do") != "click" or t.get("arg") in used:
                continue
            visited = [k for k in range(entered_by) if pre[k]["state"] == t["from"]]
            if not visited:
                continue
            k = visited[-1]   # step k starts in t["from"]: it and the steps up to the entry are replaced
            v = tagged[:k] + [dict(action="click", label=t["arg"], _orig=None, _pre_buttons=[])] + tagged[tail_at:]
            out["other_entry"] = (v, k, f"steps {k} to {tail_at - 1} ({', '.join(repr(s.get('label')) for s in steps[k:tail_at])}) -> click {t['arg']!r} from {t['from']} (row {tr.index(t)})")
            break
    return out


def build(spec: dict, story: dict) -> dict:
    pre = original_pass(spec, story)
    tr = spec["transitions"]
    by_json = {story_coverage.frozen(t): i for i, t in enumerate(tr)}

    def rows(recs):
        return sorted({by_json[story_coverage.frozen(t)] for t in recs if story_coverage.frozen(t) in by_json})

    base_rows = rows(replay_repair(spec, story, tag(story["steps"], pre), 10 ** 9)["fired"])
    all_rows: set[int] = set()
    for st in spec["stories"]:
        recs, _ = story_coverage.replay_story(spec, st)
        all_rows.update(rows(recs))
    variants = {}
    for name, (steps, cut, what) in variants_of(spec, story, pre).items():
        r = replay_repair(spec, story, steps, cut)
        fired = rows(r["fired"])
        vid = f"{story['id']}.{name}"
        vs = {k: v for k, v in story.items() if k != "steps"}
        vs.update(id=vid, title=f"AMPLIFIED {story['title']} [{name}]", tags=list(story.get("tags", [])) + ["amplified"], steps=r["steps"])
        variants[name] = {
            "id": vid, "operator": what, "steps": len(r["steps"]), "repairs": r["repairs"],
            "truncated_at": r["truncated_at"], "rows": fired,
            "rows_new_vs_story": [i for i in fired if i not in base_rows],
            "rows_new_vs_all_stories": [i for i in fired if i not in all_rows],
            "story": vs,
        }
    return {"story": story["id"], "base_rows": base_rows, "variants": variants}


def row_line(tr: list, i: int) -> str:
    t = tr[i]
    return f"    {i:4d} {t['file']:<13} {t['from']:<22} {t['do']:<5} {str(t.get('arg'))[:24]:<24} -> {str(t.get('to') or t.get('push'))}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--story", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--robot", type=Path, help="write a Robot suite of the variants here (outside the repository)")
    a = ap.parse_args()
    if a.robot and a.robot.resolve().is_relative_to(ROOT):
        print("refusing to write a Robot suite into the repository", file=sys.stderr)
        return 2
    spec = load_spec()
    story = next(s for s in spec["stories"] if s["id"] == a.story)
    res = build(spec, story)
    tr = spec["transitions"]
    if a.json:
        print(json.dumps(res, indent=1))
    else:
        hw = lambda i: " hw" if coverage.hardware_transition(tr[i], spec["states"]) else "sim"
        print(f"story {res['story']}: {len(story['steps'])} steps, rows {res['base_rows']}")
        for name, v in res["variants"].items():
            print(f"\n== {v['id']}  ({v['operator']}); {v['steps']} steps; truncated at {v['truncated_at']}")
            for r in v["repairs"]:
                print("   repair:", r)
            print(f"   rows fired: {len(v['rows'])}; new against the story: {len(v['rows_new_vs_story'])}; new against all {len(spec['stories'])} stories: {len(v['rows_new_vs_all_stories'])}")
            for i in v["rows_new_vs_all_stories"]:
                print(f"   NEW {hw(i)} {row_line(tr, i)}")
    if a.robot:
        stories = [v["story"] for v in res["variants"].values()]
        a.robot.parent.mkdir(parents=True, exist_ok=True)
        a.robot.write_text(gen_robot.render_suite(Path("amplified.json"), stories, spec["story_meta"]), encoding="utf-8")
        print(f"wrote {a.robot} ({len(stories)} tests)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
