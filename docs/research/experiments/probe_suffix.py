#!/usr/bin/env python3
"""Probes after each step: do they make the stories notice what they let through? (IMP-008)

From 2026-12-09-rust-anything.md, M3. rust-anything follows every transition with calls that
read the state, and a port that passes every recorded case is caught by them. Here every story
gets a twin. Before each of its steps that acts, and at its end, the twin asks the device for
what no step of the story asked: the exact list of the buttons on the screen, and the answers
of `fingerprint`, `listwallets` and `getlabel`. The answers are recorded once, from the spec
model on the pristine tree, and written into the twin as expectations. With --whole-screen the
screen step also expects the title, the note and the message, exact.

The twins live in spec/stories/zz_probes.json of the copy, next to the originals. Both replays
run originals and twins together (tools/validate_spec.py: every story in the Python model;
cargo test: every story in the Rust model), so one run per planted defect says two things, in
two columns: what the repository notices (a story, the integrity check, a Rust test outside
the stories, nothing) and what the probes add (twins that fail while their story passes).
cargo test stops at the first target that fails, so the run passes --no-fail-fast: the stories,
and with them the twins, get their chance whatever the other targets say.

A twin that fails on the pristine tree marks a place where a model does not answer as the
recording says. The probe step is blanked and the place is listed.

The copy gets one line that main does not have. In the Python model a host command without a
screen leaves the frame it pushed on the navigation stack, so Back returns to the same screen
(--stale-frame shows it). The probes are such commands: without the line no twin could run.
The line goes into the copy and into --pristine, never into a checkout. The twins are also
entered into the copy of rust/model/tests/fallbacks.json with the stand-ins they pass through,
as that ratchet asks.

Two modes read the Python model of --pristine and change nothing; they may run on a checkout:

  --reach         how many stories stand in the states where a planted defect would show
  --stale-frame   Back after a host command without a screen, with and without the fix

The experiment itself touches no development tree: the copies must not be git checkouts.

  mkdir -p /tmp/x/tree /tmp/x/pristine
  git -C <repo> archive <commit> | tar -x -C /tmp/x/tree
  git -C <repo> archive <commit> | tar -x -C /tmp/x/pristine
  python3 probe_suffix.py --tree /tmp/x/tree --pristine /tmp/x/pristine \
      --python <repo>/.venv/bin/python --out /tmp/x/results.json
  python3 probe_suffix.py --tree /tmp/x/tree --pristine /tmp/x/pristine \
      --python <repo>/.venv/bin/python --out /tmp/x/whole.json --whole-screen \
      --only SD-04 SD-05 SD-12 SD-13 SD-21
  python3 probe_suffix.py --pristine /tmp/x/pristine --reach
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import sys
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seeded_defects as sd  # noqa: E402

PROBES = ("fingerprint", "listwallets", "getlabel")
SUFFIX = ".probed"
TWINS = "spec/stories/zz_probes.json"
KEPT = "rust/model/tests/fallbacks.json"
ROUNDS = 4
STORIES_TEST = "stories_replay_in_the_model"
FIX_OLD = ("        # no GUI: answer from the command examples / simple derivations\n"
           "        self.as_popup = False   # no screen was opened, so nothing is a popup\n")
FIX_NEW = FIX_OLD + '        self.stack.pop()        # and none was opened: the frame pushed above must not keep Back here\n'   # the line as #92 landed it on main


def stack_fix(root: Path) -> None:
    path = root / "python/specter_harness/spec.py"
    text = path.read_text(encoding="utf-8")
    if FIX_NEW in text:
        return
    if text.count(FIX_OLD) != 1:
        raise SystemExit(f"anchor of the stack fix found {text.count(FIX_OLD)} times in {path}")
    path.write_text(text.replace(FIX_OLD, FIX_NEW), encoding="utf-8")


def step(model, st: dict):
    """One step of a story, as tools/validate_spec.py runs it."""
    harness = sys.modules["specter_harness.spec"]
    action = st.get("action")
    if action == "pin":
        return model.act_pin(st["value"])
    if action == "click":
        return model.act({"do": "click", "label": st["label"]})
    if action in ("text", "digits", "mnemonic"):
        return model.act({"do": action, "value": st["value"]})
    if action == "key":
        key = harness.SYMBOL_ALIASES.get(st["value"], st["value"])
        try:
            return model.act({"do": "key", "value": key})
        except harness.SpecError:
            return model.act({"do": "click", "label": key})
    return model.act({"do": "host", "request": st["request"], "confirm": st.get("confirm")})


def model_of(spec: dict, story: dict):
    """The Python model at the start of a story, as tools/validate_spec.py starts it."""
    harness = sys.modules["specter_harness.spec"]
    setup = story.get("setup", {})
    variables = dict(setup.get("vars", {}))
    variables["test_mnemonic"] = True
    return harness.SpecModel(spec, start=setup.get("state", "boot"), variables=variables)


def record(tree: Path, whole: bool = False) -> tuple[list[dict], dict, dict]:
    """A twin of every story, the probe steps of each twin, and what was counted on the way."""
    sys.path.insert(0, str(tree / "python"))
    from specter_harness.spec import SpecError, SpecModel, SYMBOL_ALIASES, load_spec

    spec = load_spec()

    def probes_at(model, last, stats):
        """The probe steps for one point, answered by copies of the model as it is now.

        The buttons come first: after a host step the Python replay holds the answer of the host,
        not a screen, so a later step without action reads no buttons there."""
        out = []
        if isinstance(last, dict) and "buttons" in last:
            expect = {"buttons_exact": [b.get("text") for b in last["buttons"]]}
            if whole:   # the second probe set: the whole screen, as the stories rarely read it
                # only a text that is there: the checks compare what is shown, and None is never shown
                expect.update({k: last[k] for k in ("title", "note", "message") if last.get(k)})
            out.append({"expect": expect})
            stats["buttons"] += 1
        for cmd in PROBES:
            twin = copy.deepcopy(model, {id(model.spec): model.spec, id(model.states): model.states})
            try:
                twin.act({"do": "host", "request": cmd})
            except SpecError:
                stats["refused"] += 1
                continue
            out.append({"action": "host", "request": cmd, "expect": {"response": twin.host_result}})
        return out

    twins, marks_of, stats = [], [], {"stories": 0, "points": 0, "buttons": 0, "refused": 0, "no_twin": 0}
    for story in spec["stories"]:
        if story["id"].endswith(SUFFIX):
            continue
        stats["stories"] += 1
        setup = story.get("setup", {})
        variables = dict(setup.get("vars", {}))
        variables["test_mnemonic"] = True
        steps, marks, last = [], set(), None
        try:
            model = SpecModel(spec, start=setup.get("state", "boot"), variables=variables)
            last = model.trace[-1]
            for i, st in enumerate(story["steps"]):
                if i > 0 and st.get("action"):
                    group = probes_at(model, last, stats)
                    marks.update(range(len(steps), len(steps) + len(group)))
                    steps += group
                    stats["points"] += 1
                steps.append(st)
                if st.get("action"):   # a step without action reads the screen of the step before
                    last = step(model, st)
            group = probes_at(model, last, stats)
            marks.update(range(len(steps), len(steps) + len(group)))
            steps += group
            stats["points"] += 1
        except SpecError as e:
            stats["no_twin"] += 1
            print(f"no twin for {story['id']}: {e}")
            continue
        twins.append({"id": story["id"] + SUFFIX, "title": story["title"] + " (with probes)",
                      "tags": story.get("tags", []), "setup": setup, "steps": steps})
        marks_of.append(marks)
    return twins, dict(zip((t["id"] for t in twins), marks_of)), stats


def write_twins(tree: Path, twins: list[dict]) -> None:
    (tree / TWINS).write_text(json.dumps({"$comment": "Twins of the stories, with probes. Written by "
                                                      "docs/research/experiments/probe_suffix.py; never committed.",
                                          "stories": twins}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def failures(out: str, python: bool) -> dict[str, list[str]]:
    """Story -> what failed, from the lines of validate_spec.py (python) or of the Rust story test."""
    fails: dict[str, list[str]] = {}
    if python:
        current = None
        for line in out.splitlines():
            hit = re.match(r"^story (\S+): FAIL$", line)
            if hit:
                current = hit.group(1)
                fails[current] = []
            elif line.startswith("story "):
                current = None
            elif current and line.startswith("  - "):
                fails[current].append(line[4:].strip())
    else:
        for line in out.splitlines():
            hit = re.match(r"^\s*- (\S+?)(?: step (\d+))?: (.*)$", line)
            if hit:
                fails.setdefault(hit.group(1), []).append(
                    f"step {hit.group(2)}: {hit.group(3)}" if hit.group(2) else hit.group(3))
    return fails


def replays(tree: Path, env: dict, python: str) -> dict:
    rc_v, out_v, secs_v = sd.run([python, "tools/validate_spec.py"], tree, env)
    m = re.search(r"^integrity errors: (\d+), stories failed: (\d+)/(\d+)", out_v, re.M)
    rc_c, out_c, secs_c = sd.run(["cargo", "test", "-q", "-p", "specte-model", "--offline", "--no-fail-fast"],
                                 tree / "rust", env)   # every target runs, whatever the one before did
    return {"validate_rc": rc_v, "cargo_rc": rc_c, "seconds": round(secs_v + secs_c, 1),
            "integrity": int(m.group(1)) if m else None, "python": failures(out_v, True),
            "rust": failures(out_c, False), "rust_tests": sorted(set(re.findall(r"^(\S+) --- FAILED$", out_c, re.M))),
            "validate_out": out_v, "cargo_out": out_c}


def register_twins(tree: Path, out: str) -> int:
    """Enter the stand-ins of the twins into the ratchet of the copy, from the lines the Rust test prints."""
    kept = sd.load(tree / KEPT)
    added = 0
    for sid, count in re.findall(r"^stand-ins\t(\S+)\t(\d+)\t", out, re.M):
        if sid.endswith(SUFFIX) and sid not in kept["stories"]:
            kept["stories"][sid] = int(count)
            added += 1
    if added:
        sd.save(tree / KEPT, kept)
    return added


def channel(fail: str, twin: dict, marks: set) -> str:
    """Which probe or step of the twin failed, and what was expected there."""
    hit = re.match(r"step (\d+): (.*)", fail)
    if not hit:
        return fail[:150]
    i, msg = int(hit.group(1)), hit.group(2)
    st = twin["steps"][i] if i < len(twin["steps"]) else {}
    what = st.get("request") or ("the screen" if "message" in st.get("expect", {}) else "buttons_exact") \
        if "buttons_exact" in st.get("expect", {}) else st.get("action", "a step of the story")
    return f"{'probe' if i in marks else 'story step'} {what}: {msg[:130]}"


def reach(root: Path) -> None:
    """Where the stories stand, counted on the Python model after each step that acts.

    A probe can only read a state that a story reaches. The counts are for the states in which
    the planted defects that survived both probe sets would show."""
    sys.path.insert(0, str(root / "python"))
    from specter_harness.spec import SpecError, load_spec, menu_items
    spec = load_spec()
    settings = spec["menus"]["menus"]["settings"]

    def offered(model):
        return any(item.get("label") == "Show recovery phrase" for item in menu_items(settings, model.vars))

    def attempts_left(model):
        n = model.vars.get("attempts_left")
        return n if isinstance(n, (int, float)) else None

    def home(model):
        return model.state == "menu.main" or model.states.get(model.state, {}).get("menu") == "home.main"

    places = (
        ("on the home menu", home),
        ("in the settings menu, the recovery phrase offered", lambda m: m.state == "settings" and offered(m)),
        ("in the settings menu, the recovery phrase not offered", lambda m: m.state == "settings" and not offered(m)),
        ("on the PIN screen, attempts left",
         lambda m: m.state == "pin.enter" and attempts_left(m) is not None and attempts_left(m) > 1),
        ("on the PIN screen, the wipe due",
         lambda m: m.state == "pin.enter" and attempts_left(m) is not None and attempts_left(m) <= 1),
        ("on the wipe prompt", lambda m: m.state == "prompt.wipe"),
    )
    tier = sd.tiers(root)
    seen = {name: set() for name, _ in places}
    for story in spec["stories"]:
        if story["id"].endswith(SUFFIX):
            continue
        try:
            model = model_of(spec, story)
            for st in story["steps"]:
                if not st.get("action"):
                    continue
                step(model, st)
                for name, there in places:
                    if there(model):
                        seen[name].add(story["id"])
        except SpecError as e:
            print(f"replay stopped: {story['id']}: {e}")
    print(f"where the stories stand, {len(spec['stories'])} stories, model of {root}")
    for name, _ in places:
        by = {}
        for sid in seen[name]:
            by[tier.get(sid, "?")] = by.get(tier.get(sid, "?"), 0) + 1
        print(f"{len(seen[name]):4} stories stand {name}  {by}")


def stale_frame(root: Path) -> None:
    """Why the copy carries the stack fix, shown on the Python model of the tree.

    A story is replayed to its first step in the settings menu; then a host command without a
    screen, then Back. Both variants of the model are built in memory from the one file."""
    sys.path.insert(0, str(root / "python"))
    from specter_harness.spec import SYMBOL_ALIASES, load_spec
    path = root / "python/specter_harness/spec.py"
    src = path.read_text(encoding="utf-8")
    if FIX_NEW not in src and src.count(FIX_OLD) != 1:
        raise SystemExit(f"anchor of the stack fix found {src.count(FIX_OLD)} times in {path}")
    print(f"{path} of the tree {'carries' if FIX_NEW in src else 'does not carry'} the stack fix")

    def variant(name, text):
        mod = types.ModuleType(f"specter_harness.{name}")
        mod.__package__, mod.__file__ = "specter_harness", str(path)
        exec(compile(text, str(path), "exec"), mod.__dict__)
        return mod

    variants = (("without the fix", variant("spec_bare", src.replace(FIX_NEW, FIX_OLD))),
                ("with the fix", variant("spec_fixed", src if FIX_NEW in src else src.replace(FIX_OLD, FIX_NEW))))
    spec = load_spec()
    used = None
    for story in spec["stories"]:
        if story["id"].endswith(SUFFIX):
            continue
        try:
            model = model_of(spec, story)
            for st in story["steps"]:
                if not st.get("action"):
                    continue
                step(model, st)
                if model.state == "settings":
                    used = story
                    break
            if used:
                break
        except SpecError:   # a story that cannot be replayed to the settings menu is not the one
            continue
    if not used:
        raise SystemExit("no story stands in the settings menu")
    print(f"the way there: the story {used['id']} up to its first step in the settings menu")
    for name, mod in variants:
        for cmd in (None,) + PROBES:
            model = mod.SpecModel(spec, start=used.get("setup", {}).get("state", "boot"),
                                  variables={**used.get("setup", {}).get("vars", {}), "test_mnemonic": True})
            for st in used["steps"]:
                if not st.get("action"):
                    continue
                step(model, st)
                if model.state == "settings":
                    break
            if cmd:
                model.act({"do": "host", "request": cmd})
            try:
                model.act({"do": "key", "value": SYMBOL_ALIASES.get("Back", "Back")})
            except mod.SpecError:
                model.act({"do": "click", "label": "Back"})
            print(f"  {name}, in settings, {('no host request') if not cmd else 'after host ' + cmd}: "
                  f"Back -> {model.state} (stack {model.stack})")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tree", help="the copy the defects go into; required unless --reach or --stale-frame")
    ap.add_argument("--pristine", required=True)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", help="the results as JSON; required unless --reach or --stale-frame")
    ap.add_argument("--target", help="build directory for cargo (default: beside the tree)")
    ap.add_argument("--jobs", default="4")
    ap.add_argument("--no-mutants", action="store_true", help="record the twins and run the baseline only")
    ap.add_argument("--only", nargs="*", help="planted defects to run (ids, as SD-04); default all")
    ap.add_argument("--dump", help="directory for the raw output of every planted defect")
    ap.add_argument("--whole-screen", action="store_true",
                    help="second probe set: also the title, the note and the message of the screen, exact")
    ap.add_argument("--reach", action="store_true",
                    help="only count where the stories stand (reads the model of --pristine, changes nothing)")
    ap.add_argument("--stale-frame", action="store_true",
                    help="only show Back after a host command without a screen (reads --pristine, changes nothing)")
    args = ap.parse_args()
    pristine = Path(args.pristine).resolve()
    if args.reach:
        reach(pristine)
        return 0
    if args.stale_frame:
        stale_frame(pristine)
        return 0
    if not args.tree or not args.out:
        ap.error("--tree and --out are required")
    tree = Path(args.tree).resolve()
    if (tree / ".git").exists() or (pristine / ".git").exists():
        raise SystemExit("refusing to run inside a git checkout: use a plain copy (git archive)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CARGO_BUILD_JOBS=str(args.jobs),
               CARGO_TARGET_DIR=args.target or str(tree.parent / "target"))
    results = {"tree": str(tree), "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "twins": {}, "baseline": [],
               "probe_set": "the whole screen and three host answers" if args.whole_screen else
               "exact buttons and three host answers",
               "disagreements": [], "mutants": []}

    for root in (tree, pristine):
        stack_fix(root)
    sd.restore(tree, pristine)
    (tree / TWINS).unlink(missing_ok=True)       # no twin of a twin of an earlier run
    shutil.copyfile(pristine / KEPT, tree / KEPT)
    twins, marks, stats = record(tree, args.whole_screen)
    write_twins(tree, twins)
    results["twins"] = {**stats, "written": len(twins), "steps": sum(len(t["steps"]) for t in twins)}
    print(f"twins: {stats['stories']} stories, {len(twins)} twins, {stats['points']} probe points, "
          f"{stats['buttons']} with the exact buttons, {stats['refused']} probes refused, {stats['no_twin']} without a twin")

    # The baseline: pristine tree, stack fix, twins. What fails here is no defect. A failure of
    # the stand-in ratchet is answered by entering the twin with its count; any other failure of a
    # twin is a disagreement between a model and the recording, and its probe step is blanked.
    green = False
    for _ in range(ROUNDS):
        rc, out, _ = sd.run([args.python, "tools/compile_spec.py"], tree, env)
        if rc != 0:
            raise SystemExit(f"compile_spec failed on the copy:\n{out[-800:]}")
        base = replays(tree, env, args.python)
        results["baseline"].append({k: base[k] for k in ("validate_rc", "cargo_rc", "seconds", "integrity")})
        added = register_twins(tree, base["cargo_out"])
        entered = added > 0
        bad = {sid: [e for e in errs if not (entered and "stand-ins" in e)]
               for side in ("python", "rust") for sid, errs in base[side].items() if sid.endswith(SUFFIX)}
        bad = {sid: errs for sid, errs in bad.items() if errs}
        originals = {sid: errs for side in ("python", "rust") for sid, errs in base[side].items()
                     if not sid.endswith(SUFFIX)}
        if originals or base["integrity"]:
            print("the stories of the repository fail on the pristine copy with the twins; stopping")
            print(json.dumps(originals)[:1200])
            return 1
        if not bad:
            if added:
                print(f"baseline: {added} twins entered into the ratchet; run again")
                continue
            if base["validate_rc"] or base["cargo_rc"]:
                print("a replay fails on the pristine copy without naming a story; stopping")
                print(base["validate_out"][-500:], base["cargo_out"][-500:])
                return 1
            print(f"baseline green: {len(twins)} twins pass in both models "
                  f"(validate {base['validate_rc']}, cargo {base['cargo_rc']})")
            green = True
            break
        drop = set()
        for sid, errs in bad.items():
            twin = next(t for t in twins if t["id"] == sid)
            for err in errs:
                hit = re.match(r"step (\d+): ", err)
                blankable = bool(hit) and int(hit.group(1)) in marks[sid]
                results["disagreements"].append({"twin": sid, "what": err[:220], "blanked": blankable})
                if blankable:
                    twin["steps"][int(hit.group(1))] = {"expect": {}}
                else:
                    drop.add(sid)
        twins = [t for t in twins if t["id"] not in drop]
        write_twins(tree, twins)
        print(f"baseline: {sum(len(v) for v in bad.values())} failures of twins, {len(drop)} twins dropped; run again")
    if not green:
        print("the baseline is not green; stopping")
        Path(args.out).write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 1
    results["twins"]["kept"] = len(twins)
    print("disagreements:", len(results["disagreements"]))
    for d in results["disagreements"][:20]:
        print(f"  {d['twin']}: {d['what']}")
    if len(results["disagreements"]) > 20:
        print(f"  ... {len(results['disagreements']) - 20} more, in the results file")

    if args.dump:
        Path(args.dump).mkdir(parents=True, exist_ok=True)
    if args.no_mutants:
        Path(args.out).write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0

    tier = sd.tiers(tree)
    for mid, defect, apply in sd.MUTANTS:
        if args.only and not any(mid.startswith(want) for want in args.only):
            continue
        sd.restore(tree, pristine)
        rec: dict = {"id": mid, "defect": defect}
        try:
            rec["change"] = apply(tree)
        except sd.Equivalent as e:
            rec.update(story="equivalent", change=str(e)[:200])
            results["mutants"].append(rec)
            print(f"{mid:6} equivalent          {str(e)[:150]}")
            continue
        except sd.NotApplicable as e:
            rec.update(story="not applicable", change=str(e)[:200])
            results["mutants"].append(rec)
            print(f"{mid:6} not applicable      {str(e)[:150]}")
            continue
        try:
            sd.run([args.python, "tools/compile_spec.py"], tree, env)
            run = replays(tree, env, args.python)
            if args.dump:
                Path(args.dump, f"{mid}.validate.txt").write_text(run["validate_out"], encoding="utf-8")
                Path(args.dump, f"{mid}.cargo.txt").write_text(run["cargo_out"], encoding="utf-8")
            failed = {sid: errs for side in ("python", "rust") for sid, errs in run[side].items()}
            stories = sorted(s for s in failed if not s.endswith(SUFFIX))
            gate_tier = [s for s in stories if tier.get(s) != "nightly"]
            only = sorted(s for s in failed if s.endswith(SUFFIX) and s[:-len(SUFFIX)] not in failed)
            twins_gate = [s for s in only if tier.get(s[:-len(SUFFIX)]) != "nightly"]
            # the story test fails because of its stories or because of the twins: only the first is the repository's
            outside = [x for x in run["rust_tests"] if x != STORIES_TEST] + (
                [STORIES_TEST] if any(not s.endswith(SUFFIX) for s in failed) else [])
            rec.update(seconds=run["seconds"], integrity=run["integrity"], stories=stories, rust_tests=run["rust_tests"],
                       twins=only, tiers=sorted({tier.get(s, "?") for s in stories}),
                       twin_tiers=sorted({tier.get(s[:-len(SUFFIX)], "?") for s in only}))
            # what the repository notices today
            if gate_tier:
                rec["plain"] = f"a story ({', '.join(rec['tiers'])})"
            elif run["integrity"]:
                rec["plain"] = "the integrity check"
            elif outside:
                rec["plain"] = "a Rust test: " + ", ".join(outside[:3]) + (" ..." if len(outside) > 3 else "")
            elif stories:
                rec["plain"] = "a nightly story only"
            elif run["validate_rc"] or run["cargo_rc"]:
                rec["plain"] = "nothing" if only else "nothing named"   # the story test fails through the twins
            else:
                rec["plain"] = "nothing"
            # what the probes add: twins that fail while their story passes
            if run["validate_rc"] or run["cargo_rc"]:
                rec["probes"] = f"{len(only)} twins, {len(twins_gate)} of the gate tier"
                first = (twins_gate or only or [None])[0]
                if first:
                    twin = next(t for t in twins if t["id"] == first)
                    side = "python" if first in run["python"] else "rust"
                    rec["first"] = f"{first} ({side}): " + channel(run[side][first][0], twin, marks[first])
                elif rec["plain"] == "nothing named":
                    out = run["validate_out"] if run["validate_rc"] else run["cargo_out"]
                    rec["first"] = next((l.strip() for l in reversed(out.splitlines()) if l.strip()), "")[:200]
            else:
                rec["probes"] = "nothing"
        except Exception as e:  # one defect must not end the run
            rec.update(plain=f"error {type(e).__name__}: {e}", probes="not run")
            traceback.print_exc()
        results["mutants"].append(rec)
        print(f"{mid:6} {rec.get('seconds', 0):6.1f}s  stories {len(rec.get('stories', [])):2}  the repository notices: "
              f"{rec.get('plain', rec.get('change', 'not applicable'))[:150]}")
        if "probes" in rec:
            line = f"       the probes add: {rec['probes'][:110]}"
            print(line + (f"\n       first: {rec['first'][:250]}" if rec.get("first") else ""))

    sd.restore(tree, pristine)
    (tree / TWINS).unlink(missing_ok=True)
    shutil.copyfile(pristine / KEPT, tree / KEPT)
    results["restored"] = not [rel for rel in sd.TOUCHED if (pristine / rel).exists() and sd.sha(pristine / rel) != sd.sha(tree / rel)]
    results["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    Path(args.out).write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    ran = [r for r in results["mutants"] if "plain" in r]   # not the ones that did not apply or are equivalent
    print(f"\nplanted defects run: {len(ran)} of {len(results['mutants'])} selected "
          f"({len(results['mutants']) - len(ran)} not applicable or equivalent)")
    loose = [r for r in results["mutants"] if r.get("plain") in ("nothing", "a nightly story only")]
    caught = [r for r in loose if r.get("twins")]
    print(f"the regular gate lets through: {len(loose)} {[r['id'] for r in loose]}")
    print(f"of those, the probes notice:   {len(caught)} {[r['id'] for r in caught]}")
    print("tree restored:", results["restored"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
