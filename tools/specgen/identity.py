#!/usr/bin/env python3
"""Transition identity, dispatch shadowing and real branch coverage (experiment tool).

  .venv/bin/python tools/specgen/identity.py              # summary and findings
  .venv/bin/python tools/specgen/identity.py --list       # every row with its verdicts
  .venv/bin/python tools/specgen/identity.py --json       # machine-readable, stdout
  .venv/bin/python tools/specgen/identity.py --stories gate|all
  .venv/bin/python tools/specgen/identity.py --selfcheck  # Z3 model against the Python evaluator

tools/coverage.py keys a transition by (from, do, arg). Rows that share a key
and differ only in their guard (pin.enter + wrong PIN: one row for "attempts
left", one for "wipe") are credited together. This tool gives every row of
spec/flows/*.json its own name and a verdict:

  driver     the action that selects it: click, pin, text, mnemonic, key, auto,
             or none (a toggle / select / scan row: no story action and no
             harness command reaches it)
  guard_sat  its guard can be true at all (Z3 over the model variables with the
             types the spec gives them; an identifier that is not a variable
             reads as None; a flag nothing sets is false)
  selectable guard true AND no earlier row of the same action class matched
  live       selectable, driven, its button is rendered, its state is reachable
  fired      the committed stories selected it (per row, not per key)
  cond       how often the stories evaluated its guard to true / false

The analysis reads the spec and replays stories through the unmodified
interpreter; it changes nothing.
"""
from __future__ import annotations

import argparse
import collections
import itertools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import z3  # noqa: E402

import compile_spec  # noqa: E402
import coverage  # noqa: E402
import specter_harness.spec as specmod  # noqa: E402
import validate_spec  # noqa: E402
from specter_harness.spec import (DEFAULT_VARS, NETWORK_NAMES, SpecModel, alias, eval_expr,  # noqa: E402
                                  load_spec, normalize_label)

DRIVERS = {"click", "pin", "text", "mnemonic", "key", "auto"}
ANY = "*"
GENERIC = ("{{wallet name}}", "{{item}}", "{{key}}", "{{type}}", "{{format}}", "{{media}}", "{{wallet.name}}")
ALL_FLAGS = ("host request", "payload is a signing request", "payload is addwallet", "payload is a mnemonic",
             "file is a signing request", "no matching files", "payload is a psbt", "payload is not a psbt",
             "some inputs default", "the SD card has a file with an allowed extension")


def norm(label: str) -> str:
    return normalize_label(alias(label))


def click_classes(arg: str) -> object:
    """The click labels a row's `arg` can match: a set of class keys, or ANY."""
    if arg == "title":
        return {"@title"}
    if "{{" not in arg:
        return {norm(arg)}
    if arg in ("{{keystore.load_button}}", "{{keystore.storage_button}}"):
        return {norm(DEFAULT_VARS[arg.strip("{}")])}
    if arg.startswith("Switch network"):
        return {"Switch network*"}
    if arg == "{{network item}}":
        return {norm(n) for n in NETWORK_NAMES.values()}
    if arg in GENERIC:
        return ANY
    return {norm(p) for p in arg.strip("{}").split("|")} if "|" in arg else {norm(arg)}


def row_classes(tr: common.Tr) -> object:
    do, arg = tr.t.get("do"), tr.t.get("arg")
    if do == "click":
        return click_classes(str(arg))
    if do == "pin":
        return {"pin:correct", "pin:wrong"} if arg == "any" else {f"pin:{arg}"}
    if do in ("text", "mnemonic"):
        return {str(do)}
    return {f"{do}:{arg}"}


KEY_SCREENS = ("input", "derivation_input", "numeric_input", "mnemonic_new", "mnemonic_recover", "pin")
DYNAMIC = ("{{name}}", "{{truncated name}}")
SPECIAL = ("{{keystore.load_button}}", "{{keystore.storage_button}}", "{{network item}}")


def button_class(label: str) -> object:
    """Click classes of a button as rendered: a set of class keys, or ANY when the text is not known."""
    if label in DYNAMIC:
        return ANY
    if "{{" in label:
        return click_classes(label)
    return {norm(label)}


def dispatch_table(trs: list[common.Tr], rendered: dict[str, list] | None = None):
    """(state, action class) -> the rows that can match that action, in table order.

    A row with a generic placeholder argument ({{item}}, {{key}}...) matches every
    button of its state, so it joins every action class of that state: the classes
    the other rows name and the classes the state renders."""
    by_state: dict[str, list[common.Tr]] = collections.OrderedDict()
    for tr in trs:
        by_state.setdefault(tr.t["from"], []).append(tr)
    classes_of: dict[int, object] = {}
    table: dict[tuple, list[common.Tr]] = collections.OrderedDict()
    for sid, rows in by_state.items():
        concrete: set = set()
        for tr in rows:
            c = row_classes(tr)
            classes_of[tr.index] = c
            if c is not ANY:
                concrete |= c
        for n, b in enumerate((rendered or {}).get(sid, [])):
            if b["classes"] is ANY:
                concrete.add(f"#{sid}:{n}")  # one button per list entry: its text is not known, only ANY rows match it
            else:
                concrete |= b["classes"]
        for tr in rows:
            c = classes_of[tr.index]
            for cls in (sorted(concrete) if c is ANY else sorted(c)):
                table.setdefault((sid, cls), []).append(tr)
    return table, classes_of


def has_button(cls: str, rendered: list) -> bool:
    """Is a click class of this state something the user can point at?"""
    if cls.startswith("@"):
        return True
    sets = [b["classes"] for b in rendered]
    if ANY in sets:
        return True
    for cs in sets:
        for k in cs:
            if k == cls or (cls.endswith("*") and k.startswith(cls[:-1])):
                return True
    return False


# ------------------------------------------------------------------ dispatch
def _sat(s: z3.Solver, *forms):
    """Satisfiable? Returns the model (for witnesses) or None."""
    s.push()
    s.add(*forms)
    r = s.check()
    m = s.model() if r == z3.sat else None
    s.pop()
    return m


def analyse_dispatch(spec: dict, trs: list[common.Tr], flags: tuple, rendered: dict | None = None) -> dict:
    """Per row: guard satisfiable, selectable (no earlier row of any of its action classes matches
    first), and which rows win instead. `flags` says which prose flags the harness may set."""
    table, classes_of = dispatch_table(trs, rendered)
    out: dict[int, dict] = {tr.index: {"guard_sat": False, "selectable": False, "shadow": [], "classes": []} for tr in trs}
    for (sid, cls), rows in table.items():
        env = common.GuardEnv(spec, settable_flags=flags)
        guards = [env.guard(tr.t.get("when"), tr.t.get("do")) for tr in rows]
        for tr in rows:
            out[tr.index]["classes"].append(cls)
        for i, tr in enumerate(rows):
            rec = out[tr.index]
            names = names_of(tr.t.get("when"))
            if not rec["guard_sat"]:
                m = _sat(env.solver, guards[i])
                if m is None:
                    continue
                rec["guard_sat"] = True
                rec["guard_witness"] = env.witness(names, m)
            earlier = [g for g in guards[:i]]
            m = _sat(env.solver, guards[i], z3.Not(z3.Or(*earlier)) if earlier else z3.BoolVal(True))
            if m is not None:
                rec["selectable"] = True
                rec["witness"] = rec.get("witness") or env.witness(names, m)
                continue
            alone = [rows[j].id for j, g in enumerate(earlier) if _sat(env.solver, guards[i], z3.Not(g)) is None]
            unconditional = any(rows[j].t.get("when") is None and r in alone for j, r in enumerate([x.id for x in rows[:i]]))
            if not rec["selectable"]:
                rec["shadow"].append({"class": cls, "by": alone or [r.id for r in rows[:i]],
                                      "kind": "unconditional" if unconditional else "one-guard" if alone else "joint"})
    return out


def names_of(when) -> list:
    if not when:
        return []
    return sorted(set(n for n in re.findall(r"[A-Za-z_][\w.]*", when) if n not in ("and", "or", "not")))


def guard_kind(tr: common.Tr) -> str:
    w = tr.t.get("when")
    if not w:
        return "none"
    node = compile_spec.compile_guard(w)
    return f"flag:{node[1]}" if isinstance(node, list) and node[0] == "flag" else "expr"


# ---------------------------------------------------------------- guard lint
def guard_lint(spec: dict, verbose_vals: int = 2) -> list[dict]:
    """Guards that do not mean what they say, and guards the two models read differently.

    Neither parser reports an error for a malformed guard: it evaluates part of the text and
    drops the rest. The Rust model is compared through a transcription of its evaluator
    (common.rust_eval), not through a build."""
    vt = common.VarTypes(spec)
    known = set(vt.tags)
    findings = []
    domain = common.variable_domain(spec)
    for g, places in sorted(common.guard_guards(spec).items()):
        f = {"guard": g, "places": sorted(places), "problem": "", "detail": ""}
        if common.is_prose(g):
            if g != "host request":
                f["problem"] = "flag never set"
                f["detail"] = "no story, harness command or interpreter sets this flag: the row can never fire"
                findings.append(f)
            continue
        node = compile_spec.compile_guard(g)
        unknown = sorted({n[1] for n in common.walk_nodes(node) if n and n[0] == "var" and n[1] not in known})
        trailing = common.ignored_tokens(g, node)
        if trailing:
            f["problem"] = "tokens ignored by the parser"
            f["detail"] = "read as " + json.dumps(node, ensure_ascii=False) + "; ignored: " + " ".join(trailing)
        if unknown:
            f["problem"] += "; " if f["problem"] else ""
            f["problem"] += "identifier is not a variable"
            f["detail"] += ("; " if f["detail"] else "") + "reads as None: " + ", ".join(unknown)
        if f["problem"]:
            findings.append(f)
        # the two models on the same valuation
        names = sorted({n[1] for n in common.walk_nodes(node) if n and n[0] == "var"})
        kinds = []
        for n in names:
            tags = [t for t in common.TAGS if t in domain.get(n, {}).get("tags", [])] or ["none"]
            kinds.append(list(common.SAMPLES[tags[0]]) + (["x"] if "strv" in tags[1:] else []))
        diffs = []
        for flags in ({}, {"host request": True}):
            for combo in itertools.product(*kinds):
                values = dict(zip(names, combo))
                if bool(eval_expr(g, values, dict(flags))) != common.rust_eval(node, values, dict(flags)):
                    diffs.append((values, flags))
                    break
            if diffs:
                break
        if diffs:
            findings.append({"guard": g, "places": sorted(places), "problem": "the Python model and the Rust model disagree",
                             "detail": f"at {diffs[0][0]} flags={diffs[0][1]}: Python {bool(eval_expr(g, diffs[0][0], dict(diffs[0][1])))}, "
                                       f"Rust {common.rust_eval(node, diffs[0][0], dict(diffs[0][1]))}; compiled {json.dumps(node, ensure_ascii=False)}",
                             "disagree": diffs[0]})
    return findings


# ------------------------------------------------------------------- buttons
def rendered_buttons(spec: dict, env: common.GuardEnv, sid: str) -> list[dict]:
    """What a state renders, with the click classes of each button."""
    st = spec["states"][sid]
    out = []
    if st.get("menu"):
        menu = spec["menus"]["menus"][st["menu"]]
        for it in list(menu.get("items", [])) + list(menu.get("then", [])):
            if "section" in it:
                continue
            label = it.get("label") or ""
            classes = button_class(label)
            shown = True
            if it.get("when"):
                shown = _sat(env.solver, env.sexpr(compile_spec.compile_guard(it["when"]))) is not None
            if shown:
                out.append({"label": label, "classes": classes, "enabled_when": it.get("enabled_when"), "repeat": "repeat" in it})
        back = menu.get("back")
        if back is not None:
            label = back.get("label") if back.get("label") not in (None, "Back") else "\uf053 Back"
            out.append({"label": label, "classes": click_classes(label), "enabled_when": None, "repeat": False, "back": True})
        return out
    for b in st.get("buttons") or []:
        out.append({"label": alias(str(b)), "classes": button_class(alias(str(b))), "enabled_when": None, "repeat": False})
    return out


def rendered_all(spec: dict) -> dict[str, list]:
    env = common.GuardEnv(spec)
    return {sid: rendered_buttons(spec, env, sid) for sid in spec["states"] if sid != "boot"}


def button_matrix(spec: dict, trs: list[common.Tr], rendered: dict[str, list]) -> dict:
    classes_of = dispatch_table(trs, rendered)[1]
    rows: dict[str, dict] = {}
    for sid, st in spec["states"].items():
        if sid == "boot":
            continue
        buttons = rendered.get(sid, [])
        click_rows = [tr for tr in trs if tr.t["from"] == sid and tr.t.get("do") == "click"]
        row_sets = [classes_of[tr.index] for tr in click_rows]
        any_row = ANY in row_sets
        key_screen = st.get("screen") in KEY_SCREENS
        button_sets = [b["classes"] for b in buttons]
        no_row = [b["label"] for b in buttons if b["classes"] is not ANY and not any_row and not b.get("repeat")
                  and not any(cs is not ANY and b["classes"] & cs for cs in row_sets)
                  and not any(k.startswith("Switch network") for cs in row_sets if cs is not ANY for k in cs)
                  and not b.get("back") and b["classes"] != {"@title"}]
        no_button = sorted({c for tr, cs in zip(click_rows, row_sets) if cs is not ANY and not key_screen
                            for c in cs if not has_button(c, buttons)})
        rows[sid] = {"buttons": [b["label"] for b in buttons], "buttons_without_row": no_row,
                     "rows_without_button": [f"{c} [{', '.join(tr.id for tr, cs in zip(click_rows, row_sets) if cs is not ANY and c in cs)}]"
                                             for c in no_button],
                     "disabled_still_clickable": [b["label"] for b in buttons if b.get("enabled_when")],
                     "_no_button": set(no_button)}
    return rows


# ------------------------------------------------------------------ coverage
class Recording(SpecModel):
    """The interpreter, plus the identity of every row it selects."""

    def _find_transition(self, action):  # type: ignore[override]
        t = super()._find_transition(action)
        if t is not None:
            base = {k: v for k, v in t.items() if k != "_flags"}
            for i, o in enumerate(self.spec["transitions"]):
                if o == base:
                    self.fired.append(i)
                    break
        return t


def story_coverage(spec: dict) -> dict:
    """Replay the stories: rows fired, states visited, guard outcomes."""
    orig = specmod.eval_expr
    log: list = []

    def traced(expr, variables, flags):
        r = orig(expr, variables, flags)
        log.append((expr, bool(r)))
        return r
    specmod.eval_expr = traced
    fired: collections.Counter = collections.Counter()
    fired_by: dict[int, set] = collections.defaultdict(set)
    states: set = set()
    cmds: set = set()
    errors = 0
    auto_rows = [(i, t.get("to")) for i, t in enumerate(spec["transitions"]) if t.get("do") == "auto"]
    try:
        for story in spec["stories"]:
            recs: list = []
            start = (story.get("setup") or {}).get("state", "boot")

            def factory(*a, **k):
                m = Recording(*a, **k)
                m.fired = []
                m.landed = m.trace[0]["state"] if m.trace else None  # the screen boot lands on
                recs.append(m)
                return m
            validate_spec.SpecModel = factory
            errs = validate_spec.replay(spec, story)
            validate_spec.SpecModel = SpecModel
            errors += bool(errs)
            for m in recs:
                if start == "boot":  # the automatic rows of boot are not looked up through _find_transition
                    for i, to in auto_rows:
                        if to == m.landed:
                            fired[i] += 1
                            fired_by[i].add(story["id"])
                for idx in m.fired:
                    fired[idx] += 1
                    fired_by[idx].add(story["id"])
                for snap in m.trace:
                    states.add(snap["state"])
            for step in story["steps"]:
                if step.get("action") == "host":
                    cmds.add(step["request"].split(" ")[0].split("&")[0])
    finally:
        specmod.eval_expr = orig
    guards = {t.get("when") for t in spec["transitions"] if t.get("when")}
    cond: dict[str, list[int]] = {g: [0, 0] for g in guards}
    for expr, r in log:
        if expr in cond:
            cond[expr][1 if r else 0] += 1
    return {"fired": fired, "fired_by": fired_by, "states": states, "cond": cond, "cmds": cmds,
            "errors": errors, "evals": len(log)}


# ------------------------------------------------------------------- analyse
def graph_states(spec: dict) -> set:
    """States reachable from boot and from the host entry points, ignoring guards (validate_spec's proof)."""
    seen = {"boot"}
    frontier = ["boot"]
    for cmd in spec["commands"].values():
        for g in cmd.get("gui", []):
            base = g.split(" (")[0]
            if base in spec["states"]:
                seen.add(base)
                frontier.append(base)
    for pipe in spec["pipelines"].values():
        for st in pipe["stages"]:
            if st["state"] in spec["states"]:
                seen.add(st["state"])
                frontier.append(st["state"])
    while frontier:
        cur = frontier.pop()
        for t in spec["transitions"]:
            if t["from"] != cur:
                continue
            for nxt in (t.get("to"), t.get("push")):
                if nxt and not nxt.startswith("$") and nxt != "error" and nxt not in seen:
                    seen.add(nxt)
                    frontier.append(nxt)
    return seen


def analyse(spec: dict, include_generated: bool = False) -> dict:
    if not include_generated:
        spec = common.committed(spec)
    trs = common.load_transitions(spec)
    rendered = rendered_all(spec)
    disp = analyse_dispatch(spec, trs, flags=("host request",), rendered=rendered)
    disp_free = analyse_dispatch(spec, trs, flags=ALL_FLAGS, rendered=rendered)
    seen = graph_states(spec)
    cov = story_coverage(spec)
    bm = button_matrix(spec, trs, rendered)
    rows = []
    for tr in trs:
        d = disp[tr.index]
        do = tr.t.get("do")
        if do in DRIVERS:
            driver = do
        else:
            driver = "none"
        no_button = any(cls in bm.get(tr.t["from"], {}).get("_no_button", set()) for cls in d["classes"]) if do == "click" else False
        reasons = []
        if driver == "none":
            reasons.append("no-driver")
        if no_button:
            reasons.append("no-button")
        if not d["guard_sat"]:
            reasons.append("dead-guard")
        elif not d["selectable"]:
            reasons.append("shadowed")
        if tr.t["from"] not in seen:
            reasons.append("state-unreachable")
        rows.append({
            "id": tr.id, "fp": tr.fp, "from": tr.t["from"], "do": do, "arg": tr.t.get("arg"), "to": tr.t.get("to"),
            "push": tr.t.get("push"), "when": tr.t.get("when"), "key": list(tr.key), "classes": d["classes"],
            "driver": driver, "guard_kind": guard_kind(tr), "hardware": coverage.hardware_transition(tr.t, {}),
            "guard_sat": d["guard_sat"], "selectable": d["selectable"], "shadow": d["shadow"],
            "selectable_if_flags_set": disp_free[tr.index]["selectable"],
            "witness": d.get("witness") or d.get("guard_witness"),
            "live": not reasons, "reasons": reasons,
            "fired": cov["fired"].get(tr.index, 0), "stories": sorted(cov["fired_by"].get(tr.index, [])),
            "cond": cov["cond"].get(tr.t.get("when")) if tr.t.get("when") else None,
        })
    enter = enterable_states(spec, trs, rows)
    for tr, r in zip(trs, rows):
        if not r["reasons"] and tr.t["from"] not in enter:
            r["reasons"].append("state-unreachable")
            r["live"] = False
    return {"rows": rows, "graph_states": seen, "enterable": enter, "story_states": cov["states"], "buttons": bm,
            "cov": cov, "lint": guard_lint(spec), "n_stories": len(spec["stories"])}


def enterable_states(spec: dict, trs: list, rows: list[dict]) -> set:
    """The screens a user can reach through rows that are not dead one by one: a row behind a
    dead row (a screen whose only entry has a guard that is never true) is dead as well."""
    states = spec["states"]
    enter = {"boot"}
    for cmd in spec["commands"].values():
        for g in cmd.get("gui", []):
            base = g.split(" (")[0]
            if base in states:
                enter.add(base)
    for pipe in spec["pipelines"].values():
        for st in pipe["stages"]:
            if st["state"] in states:
                enter.add(st["state"])
    changed = True
    while changed:
        changed = False
        for tr, r in zip(trs, rows):
            if r["reasons"] or tr.t["from"] not in enter:
                continue
            for nxt in (tr.t.get("to"), tr.t.get("push")):
                if nxt and not str(nxt).startswith("$") and nxt != "error" and nxt in states and nxt not in enter:
                    enter.add(nxt)
                    changed = True
    return enter


def summarise(a: dict, spec: dict) -> dict:
    rows = a["rows"]
    keys = {tuple(r["key"]) for r in rows}
    sim = [r for r in rows if not r["hardware"]]
    n = lambda pred: sum(1 for r in rows if pred(r))  # noqa: E731
    return {
        "stories": a.get("n_stories", len(spec["stories"])),
        "definitions": len(rows), "keys": len(keys),
        "action_classes": len({(r["from"], c) for r in rows for c in r["classes"]}),
        "keys_fired": len({tuple(r["key"]) for r in rows if r["fired"]}),
        "definitions_fired": n(lambda r: r["fired"]),
        "sim_definitions": len(sim), "sim_definitions_fired": sum(1 for r in sim if r["fired"]),
        "sim_live": sum(1 for r in sim if r["live"]), "sim_live_unfired": sum(1 for r in sim if r["live"] and not r["fired"]),
        "live": n(lambda r: r["live"]),
        "no_driver": n(lambda r: "no-driver" in r["reasons"]),
        "no_button": n(lambda r: "no-button" in r["reasons"] and "no-driver" not in r["reasons"]),
        "dead_guard": n(lambda r: "dead-guard" in r["reasons"] and "no-driver" not in r["reasons"] and "no-button" not in r["reasons"]),
        "shadowed": n(lambda r: "shadowed" in r["reasons"]),
        "shadowed_if_flags_set": n(lambda r: r["selectable"] and not r["selectable_if_flags_set"] and r["driver"] != "none"),
        "unreachable_state": n(lambda r: r["reasons"][:1] == ["state-unreachable"]),
        "dead": n(lambda r: r["reasons"]),
        "states": len(spec["states"]) - 1, "states_in_graph": len(a["graph_states"]) - 1,
        "states_enterable": len(a.get("enterable", a["graph_states"])) - 1,
        "states_behind_dead_rows": sorted(set(a["graph_states"]) - set(a.get("enterable", a["graph_states"])) - {"boot"}),
        "states_displayed": len(a["story_states"]),
        "guards": n(lambda r: r["when"]),
        "guards_never_evaluated": n(lambda r: r["when"] and r["cond"] == [0, 0]),
        "guards_one_side": n(lambda r: r["when"] and r["cond"] and 0 in r["cond"] and sum(r["cond"]) > 0),
        "guards_both_sides": n(lambda r: r["when"] and r["cond"] and 0 not in r["cond"]),
        "guard_lint_findings": len(a["lint"]),
    }


def report(a: dict, spec: dict, story_set: str, out=sys.stdout) -> None:
    rows = a["rows"]
    s = summarise(a, spec)
    P = lambda *x: print(*x, file=out)  # noqa: E731
    P(f"transition identity analysis  ({s['stories']} stories, set {story_set!r})")
    P(f"  definitions {s['definitions']} = keys (from, do, arg) {s['keys']} = action classes {s['action_classes']}")
    P(f"  stories fire {s['keys_fired']} keys = {s['definitions_fired']} definitions "
      f"({s['sim_definitions_fired']} of {s['sim_definitions']} not hardware)")
    P(f"  rows no story can ever fire: {s['dead']}  by the first reason (no driver {s['no_driver']}, no button {s['no_button']}, "
      f"guard never true {s['dead_guard']}, shadowed {s['shadowed']}, only behind dead rows {s['unreachable_state']})")
    P(f"  live rows {s['live']} (not hardware {s['sim_live']}); live and not hardware and never fired: {s['sim_live_unfired']}")
    P(f"  states {s['states']}: reachable in the graph {s['states_in_graph']}, enterable through live rows {s['states_enterable']}, "
      f"displayed in a story {s['states_displayed']}")
    P(f"  screens no live row enters: {', '.join(s['states_behind_dead_rows'])}")
    P(f"  guard expressions {s['guards']}: never evaluated by a story {s['guards_never_evaluated']}, "
      f"one side only {s['guards_one_side']}, both sides {s['guards_both_sides']}; guard lint findings {s['guard_lint_findings']}")

    def when(r):
        return f"when {json.dumps(r['when'], ensure_ascii=False)}" if r["when"] else "          "

    P("\n[1] guard lint: guards that do not mean what they say")
    for f in a["lint"]:
        P(f"  {f['guard']!r}: {f['problem']} {f['detail']}  [{'; '.join(f['places'])}]")

    P("\n[2] rows no story can ever fire, with the reason")
    for r in rows:
        if not r["live"]:
            sh = ""
            if r["shadow"]:
                sh = " <- " + ", ".join(f"{x['kind']} {', '.join(x['by'])}" for x in r["shadow"])
            P(f"  {r['id']:<10} {r['from']:<26} {str(r['do']):<7} {json.dumps(r['arg'], ensure_ascii=False):<40} -> {str(r['to']):<28} "
              f"{'+'.join(x for x in r['reasons'] if x != 'shadowed'):<22}{when(r)}{sh}")

    P("\n[3] rows an earlier row always beats once the harness can set the prose flags (table order decides)")
    for r in rows:
        free = a["_free"].get(r["id"])
        if free and free["guard_sat"] and not free["selectable"] and r["driver"] != "none":
            sh = ", ".join(f"{x['kind']} {', '.join(x['by'])} ({x['class']})" for x in free["shadow"])
            P(f"  {r['id']:<10} {r['from']:<26} {json.dumps(r['arg'], ensure_ascii=False):<40} {when(r)}  <- {sh}")

    P("\n[4] states no live row enters")
    incoming = collections.defaultdict(list)
    for r in rows:
        for tgt in (r["to"], r["push"]):
            if tgt and not str(tgt).startswith("$") and tgt != "error":
                incoming[tgt].append(r)
    roots = {g.split(" (")[0] for c in spec["commands"].values() for g in c.get("gui", [])} | \
            {st["state"] for p in spec["pipelines"].values() for st in p["stages"]}
    for sid in sorted(spec["states"]):
        if sid == "boot" or sid in roots:
            continue
        ins = incoming.get(sid, [])
        if not any(x["live"] for x in ins):
            P(f"  {sid:<30} " + ("no incoming row" if not ins else ", ".join(f"{x['id']}({'+'.join(x['reasons'])})" for x in ins)))

    P("\n[5] live rows on the simulator path that no story fires (the head-room for generated stories)")
    left = [r for r in rows if r["live"] and not r["fired"] and not r["hardware"]]
    for r in left:
        w = f"   needs {r['witness']}" if r.get("witness") and r["when"] else ""
        P(f"  {r['id']:<10} {r['from']:<26} {str(r['do']):<7} {json.dumps(r['arg'], ensure_ascii=False):<40} -> {str(r['to']):<28}{when(r)}{w}")
    P(f"  {len(left)} rows")

    P("\n[6] a key is credited while a sibling row with the same key never fired")
    by_key = collections.defaultdict(list)
    for r in rows:
        by_key[tuple(r["key"])].append(r)
    for key, rs in by_key.items():
        if len(rs) > 1 and any(x["fired"] for x in rs) and any(not x["fired"] for x in rs):
            P(f"  {key[0]} {key[1]} {json.dumps(key[2], ensure_ascii=False)}: " +
              ", ".join(f"{x['id']}={'fired' if x['fired'] else 'NOT fired'}" for x in rs))

    P("\n[7] guard conditions the stories evaluate to one side only")
    for r in rows:
        if r["when"] and r["cond"] and sum(r["cond"]) > 0 and 0 in r["cond"]:
            P(f"  {r['id']:<10} {r['from']:<26} {json.dumps(r['when'], ensure_ascii=False):<70} true={r['cond'][1]} false={r['cond'][0]}")

    P("\n[8] buttons a state renders with no row for them / rows for a button the state never renders")
    for sid, b in a["buttons"].items():
        if b["buttons_without_row"] or b["rows_without_button"]:
            P(f"  {sid}: button without row {b['buttons_without_row']}  row without button {b['rows_without_button']}")

    P("\n[9] buttons the model lets the user press although the menu declares them disabled")
    for sid, b in a["buttons"].items():
        if b["disabled_still_clickable"]:
            P(f"  {sid}: {b['disabled_still_clickable']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--stories", choices=("all", "gate"), default="all")
    args = ap.parse_args()
    if args.selfcheck:
        return selfcheck()
    spec = load_spec()
    if args.stories == "gate":
        spec["stories"] = [s for s in spec["stories"] if "edge" not in (s.get("tags") or [])]
    a = analyse(spec)
    trs = common.load_transitions(spec)
    free = analyse_dispatch(spec, trs, flags=ALL_FLAGS, rendered=rendered_all(spec))
    a["_free"] = {tr.id: free[tr.index] for tr in trs}
    if args.json:
        a.pop("_free")
        clean = lambda o: sorted(o) if isinstance(o, set) else {k: clean(v) for k, v in o.items()} if isinstance(o, dict) \
            else [clean(v) for v in o] if isinstance(o, list) else o  # noqa: E731
        print(json.dumps(clean({"summary": summarise(a, spec), "rows": a["rows"], "buttons": a["buttons"], "lint": a["lint"]}),
                         indent=1, ensure_ascii=False))
        return 0
    report(a, spec, args.stories)
    if args.list:
        print("\nevery definition")
        for r in a["rows"]:
            print(f"  {r['id']:<10} {r['fp']} {r['from']:<26} {str(r['do']):<7} {json.dumps(r['arg'], ensure_ascii=False):<40} "
                  f"{'live' if r['live'] else '----'} {'fired' if r['fired'] else '     '} {json.dumps(r['when'], ensure_ascii=False)} -> {r['to']}")
    return 0


SAMPLES = {"none": [None], "boolv": [False, True], "intv": [0, 1, 2, 10], "strv": ["", "x", "1234", "Flash storage"]}


def selfcheck(verbose: bool = True) -> int:
    """The symbolic guard model against the Python evaluator, on every guard and many valuations."""
    spec = load_spec()
    guards = sorted({t.get("when") for t in spec["transitions"] if t.get("when")} |
                    {it[k] for m in spec["menus"]["menus"].values() for it in list(m.get("items", [])) + list(m.get("then", []))
                     for k in ("when", "enabled_when") if it.get(k)})
    checks = bad = 0
    disagree: set = set()
    for g in guards:
        env = common.GuardEnv(spec, symbolic_all=True)
        node = compile_spec.compile_guard(g)
        formula = env.sexpr(node)
        names = sorted(n for n in names_of(g) if n in env.vars)
        for flags in ({}, {"host request": True}):
            kinds = []
            for n in names:
                tags = [t for t in common.TAGS if t in env.domain[n]["tags"]] if n in env.domain else []
                kinds.append(SAMPLES.get(tags[0] if tags else "none"))
            for combo in itertools.product(*kinds):
                values = dict(zip(names, combo))
                got = common.evaluate(formula, env, values, flags)
                py = bool(eval_expr(g, dict(values), dict(flags)))
                ru = common.rust_eval(node, values, dict(flags))
                if py != ru:
                    disagree.add(g)  # reported by the guard lint: the two models read this guard differently
                    continue
                want = py
                checks += 1
                if got != want:
                    bad += 1
                    if verbose and bad <= 10:
                        print(f"  MISMATCH {g!r} values={values} flags={flags}: z3={got} python={want}")
    if verbose:
        print(f"selfcheck: {len(guards)} guard expressions x valuations = {checks} comparisons, {bad} mismatches; "
              f"{len(disagree)} guards on which the Python and Rust evaluators themselves disagree: {sorted(disagree)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
