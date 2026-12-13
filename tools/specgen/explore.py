#!/usr/bin/env python3
"""Explore the spec model: the shortest story to every transition a story can reach.

  .venv/bin/python tools/specgen/explore.py                      # summary and findings
  .venv/bin/python tools/specgen/explore.py --list               # every row with its path
  .venv/bin/python tools/specgen/explore.py --stories spec/stories/generated.json
  .venv/bin/python tools/specgen/explore.py --json build/specgen/explore.json

The explorer does with the model what the legacy crawler does with the firmware
(tools/crawl_legacy.py), but without a device: from the setups the committed
stories use, it applies every action the screen offers (buttons, PINs, text,
digits, keys, host requests) breadth first, and records for every row of
spec/flows/*.json the first path that selects it. The result is compared with
the static verdicts of identity.py: a row the model can reach but no story
fires is a test gap; a row no path reaches is a modelling gap.

Two screens count as the same for the search when the same actions have the
same effect there (predicate abstraction over every guard of the spec), so the
search does not multiply screens by the values of variables no guard reads.

The stories it writes use only the story vocabulary of tools/gen_robot.py, so
they replay on every executor (spec, legacy_sim, and the loopback via
loopback_shadow.py).
Tags: no second tag = starts like a committed story and uses only actions the
legacy harness can replay; "model-only" = uses something only the model accepts;
"spec-only" = starts from a setup no committed story uses (an initialised device).

  .venv/bin/python tools/specgen/explore.py --cache build/specgen/explore-cache.json \
      --stories spec/stories/generated.json --json build/specgen/explore.json
"""
from __future__ import annotations

import argparse
import collections
import copy
import heapq
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import identity  # noqa: E402
import compile_spec  # noqa: E402

from specter_harness.spec import SpecError, SpecModel, SYMBOL_ALIASES, load_spec, normalize_label  # noqa: E402

MNEMONIC = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
TEXT_VALUES = {"wallet.name_input": ["My wallet"], "wallet.rename": ["Renamed"], "storage.name": ["key1"],
               "derivation.input": ["m/84h/0h/0h"], "input.passphrase": ["secret"]}
DIGIT_STATES = ("numeric.account", "numeric.account_start", "numeric.account_end", "numeric.bip85_index",
                "numeric.bip85_bytes")
BACK_WORDS = ("Back", "Cancel", "Close", "OK")
# where a host request is tried once per request and answer; not at menu.init: the firmware has no
# USB host there yet (first boot), so such a story could not replay on the legacy simulator
HOST_ANCHORS = ("menu.main", "wallet.address", "xpub.show", "bip85.mnemonic", "mnemonic.export")
# keyboard screens: rows whose button is a key on the device
KEY_WORDS = ("", "Back", "Done", "Cancel", "OK")
# requests the models answer but the firmware refuses from a host: the bare word `backup` (the
# backup app knows one prefix, `bip39:`: src/apps/backup.py) and `set_mnemonic`, a call between
# apps with the root as the app (src/specter.py, cross_app_communicate), not a request of the host
MODEL_ONLY_REQUESTS = ("backup", "set_mnemonic ")
ROBOT_NETWORK = "regtest"
# the firmware generates a random key; only the recovery phrase gives the device the test key the
# model assumes, so this click costs more in the search for stories that replay on the firmware
GENERATE_COST = 3
# the firmware simulator process ends on reboot and on wipe: a story cannot continue after them
TERMINAL = (("prompt.reboot", "Confirm"), ("prompt.wipe", "Confirm"))
# the commands the tables answer fire no row; the search keeps their first path under a key of
# its own, so the stories exercise them as well
CMD_BASE = 10000


def rows_only(first: dict) -> dict:
    return {k: v for k, v in first.items() if k < CMD_BASE}


# ------------------------------------------------------------------- actions
def _typed(m: SpecModel, t: dict) -> bool:
    """Is the variable this text row fills already non-empty (typing again only appends)?"""
    sets = t.get("set") or {}
    sets = sets.items() if isinstance(sets, dict) else [(v.get("key"), v.get("from")) for v in sets]
    return any(m.vars.get(k) for k, _form in sets)


def title_label(m: SpecModel) -> str:
    """What the user taps to hit a `click "title"` row: the wallet name the title shows."""
    return m.vars.get("wallet.name") or (m.trace[-1].get("title") or "").strip()


def host_templates(spec: dict) -> list:
    """Host requests the committed stories use, each with both answers, plus the prompts no story opens."""
    seen, out = set(), []
    for s in common.committed(spec)["stories"]:
        for st in s["steps"]:
            if st.get("action") == "host" and st.get("confirm") is not None:
                for confirm in ("Confirm", "Cancel"):
                    if (st["request"], confirm) not in seen:
                        seen.add((st["request"], confirm))
                        out.append({"action": "host", "request": st["request"], "confirm": confirm})
    for req in ("slip77", "bip39: " + MNEMONIC, "set_mnemonic " + MNEMONIC, MNEMONIC):
        for confirm in ("Confirm", "Cancel"):
            if (req, confirm) not in seen:
                seen.add((req, confirm))
                out.append({"action": "host", "request": req, "confirm": confirm})
    # the commands the tables answer without a screen: their answer is checked too
    for cid in ("fingerprint", "xpub", "listwallets"):
        ex = (spec["commands"].get(cid) or {}).get("example") or {}
        if ex.get("request") and (ex["request"], None) not in seen:
            seen.add((ex["request"], None))
            out.append({"action": "host", "request": ex["request"]})
    return out


def network_labels(spec: dict) -> set:
    return set((spec["menus"].get("network_names") or {}).values())


def story_actions(spec: dict, m: SpecModel, host: list | None = None, legacy: bool = False) -> list[dict]:
    """What a user can do on the screen `m` shows, in story vocabulary.

    legacy: only what the legacy simulator harness can replay (no network switch, no typing on
    the recovery screen, no click on a button the screen does not show)."""
    rows = [t for t in spec["transitions"] if t["from"] == m.state]
    snap = m.trace[-1]
    shown = {normalize_label(SYMBOL_ALIASES.get(b["text"], b["text"])) for b in snap.get("buttons") or []}
    keyboard = snap.get("template") in identity.KEY_SCREENS
    networks = network_labels(spec)
    out = []
    for t in rows:
        do, arg = t.get("do"), t.get("arg")
        if do == "pin":
            out += [{"action": "pin", "value": "1234"}, {"action": "pin", "value": "9999"}]
        elif do == "text" and arg == "$digits":
            out.append({"action": "digits", "value": "1"})
        elif do == "text":
            if not (legacy and m.state == "mnemonic.recover"):
                out += [{"action": "text", "value": v} for v in TEXT_VALUES.get(m.state, ["abc"]) if not _typed(m, t)]
        elif do == "mnemonic":
            out += [{"action": "mnemonic", "value": MNEMONIC}, {"action": "text", "value": "abandon abandon "}] \
                if not (legacy and m.state == "mnemonic.recover") else [{"action": "mnemonic", "value": MNEMONIC}]
        elif do == "key" and arg:
            out.append({"action": "key", "value": arg})
        elif do == "click" and arg == "title":
            out.append({"action": "click", "label": title_label(m)})
        elif do == "click" and arg and not arg.startswith("{{") and arg != "title":
            # keyboard screens render their Back / Done as keys, not as buttons; the rows are click rows
            word = normalize_label(SYMBOL_ALIASES.get(arg, arg))
            if keyboard and word not in shown and word in KEY_WORDS:
                for label in (arg, "\uf053 " + arg, "\uf00c " + arg):
                    out.append({"action": "click", "label": label})
    if m.state in DIGIT_STATES and not m.vars.get("account_input"):
        out.append({"action": "digits", "value": "1"})  # a second digit adds no branch
    for b in snap.get("buttons") or []:
        if legacy and b["text"] in networks:
            continue
        out.append({"action": "click", "label": b["text"]})
    out.extend(host or [])
    seen, uniq = set(), []
    for a in out:
        k = json.dumps(a, sort_keys=True, ensure_ascii=False)
        if k not in seen:
            seen.add(k)
            uniq.append(a)
    return uniq


class Recording(identity.Recording):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fired: list = []

    def _find_transition(self, action):  # type: ignore[override]
        t = super()._find_transition(action)
        if t is None:
            self.fired.append(None)
        return t


MODEL = Recording   # the interpreter the search runs on; another tool may substitute a subclass


def _apply(spec: dict, m: SpecModel, a: dict):
    """One story step on the model, the way validate_spec.replay applies it. -> the screen it shows."""
    kind = a["action"]
    if kind == "pin":
        return m.act_pin(a["value"])
    if kind == "click":
        return m.act({"do": "click", "label": a["label"]})
    if kind in ("text", "digits", "mnemonic"):
        return m.act({"do": kind, "value": a["value"]})
    if kind == "key":
        key = SYMBOL_ALIASES.get(a["value"], a["value"])
        try:
            return m.act({"do": "key", "value": key})
        except SpecError:
            return m.act({"do": "click", "label": key})
    if kind == "host":
        return m.act({"do": "host", "request": a["request"], "confirm": a.get("confirm", "Confirm"), "expect": {}})
    raise SpecError(f"unknown action {kind!r}")


def replay(spec: dict, variables: dict, steps: list) -> tuple:
    """Apply story steps from boot like validate_spec.replay. -> (model, rows per step, error step)."""
    m = MODEL(spec, start="boot", variables=dict(variables, test_mnemonic=True))
    landed = m.trace[0]["state"] if m.trace else None
    boot_rows = [i for i, t in enumerate(spec["transitions"]) if t.get("do") == "auto" and t.get("to") == landed]
    per_step = []
    for i, st in enumerate(steps):
        try:
            _apply(spec, m, st)
        except SpecError as e:
            return m, per_step, (i, str(e))
        per_step.append([r for r in m.fired if r is not None])
        m.fired = []
    return m, [boot_rows] + per_step, None


# --------------------------------------------------------------- abstraction
CMPS = ("==", "!=", ">", "<", ">=", "<=")
ATOMS: list = []


def guard_atoms(spec: dict) -> list:
    """Every comparison and bare variable of every guard of the spec: the predicates a screen can ask."""
    seen: dict = {}

    def add(node):
        if node is True or not isinstance(node, list):
            return
        if node[0] in CMPS or node[0] in ("var", "flag"):
            seen.setdefault(json.dumps(node), node)
        for n in node[1:]:
            add(n)

    for g in common.guard_guards(spec):
        if not common.is_prose(g):
            add(compile_spec.compile_guard(g))
    add(["==", ["var", "pin"], ["lit", "1234"]])   # the two PINs the explorer types
    add(["==", ["var", "pin"], ["lit", "9999"]])
    return list(seen.values())


def _wallets(v) -> tuple:
    return tuple((w.get("name"), bool(w.get("watchonly"))) if isinstance(w, dict) else w for w in (v or []))


def abskey(m: SpecModel) -> tuple:
    """Two screens are the same for the search when the same actions have the same effect there:
    same state, the top of the navigation stack (where Back returns to; a deeper pop is replayed
    concretely anyway), pipeline position, wallet list, and the same answer to every guard
    predicate of the spec (predicate abstraction; variables no guard reads are ignored)."""
    global ATOMS
    if not ATOMS:
        ATOMS = guard_atoms(m.spec)
    values = m.vars
    answers = tuple(common.rust_eval(a, values, {}) for a in ATOMS)
    return (m.state, (m.stack[-1] if m.stack else None, min(len(m.stack), 3)), answers, _wallets(values.get("wallets")),
            m.in_host_request, m.pending_confirm, tuple(m.pipeline_stages), m.pipeline_after, m.as_popup)


def clone(m: SpecModel) -> SpecModel:
    n: SpecModel = object.__new__(type(m))
    n.__dict__.update(m.__dict__)
    n.vars = copy.deepcopy(m.vars)
    n.stack = list(m.stack)
    n.trace = [m.trace[-1]]
    n.pipeline_stages = list(m.pipeline_stages)
    n.fired = []
    return n


# -------------------------------------------------------------------- search
def step_cost(a: dict, legacy: bool) -> int:
    return 1 + (GENERATE_COST if legacy and a.get("label") == "Generate new key" else 0)


def explore(spec: dict, variables: dict, max_depth: int = 60, max_states: int = 200000, stall: int = 6,
            host: bool = True, legacy: bool = True, log=None) -> dict:
    """Cheapest paths first over the model's screens. -> rows with their first path, dead ends, size.

    Every action costs one, except where `step_cost` says otherwise. The search stops when no new
    row has shown up for `stall` levels of cost, or at the limits."""
    first: dict[int, list] = {}
    seen = set()
    errors: dict[str, dict] = {}
    hosts = host_templates(spec) if host else []
    tried_host: set = set()
    m0, per0, _ = replay(spec, variables, [])
    for i in per0[0]:
        first.setdefault(i, [])
    seen.add(abskey(m0))
    queue: list = [(0, 0, m0, [])]   # cost, sequence, model, path
    seq = 1
    t0 = time.time()
    expanded = 0
    depth_of = 0
    last_new = 0     # cost at which the last not-yet-seen row was reached
    limit = ""
    while queue:
        cost, _, m, path = heapq.heappop(queue)
        depth_of = max(depth_of, len(path))
        if cost > last_new + stall:
            limit = f"no new row for {stall} levels after cost {last_new}"
            break
        if len(path) >= max_depth:
            limit = "depth limit"
            continue
        expanded += 1
        extra = []
        if m.state in HOST_ANCHORS:
            for h in hosts:   # every host request once per screen, in the cheapest context
                k = (m.state, h["request"], h.get("confirm"))
                if k not in tried_host:
                    tried_host.add(k)
                    extra.append(h)
        for a in story_actions(spec, m, extra, legacy):
            if legacy and (m.state, a.get("label")) in TERMINAL:
                continue   # the firmware-replayable stories leave these rows to the other roots
            m2 = clone(m)
            try:
                _apply(spec, m2, a)
            except SpecError as e:
                k = f"{m.state}: {a.get('label') or a.get('value') or a.get('request', '')[:40]}"
                e_ = errors.setdefault(k, {"state": m.state, "action": a, "error": str(e), "path": path})
                e_["count"] = e_.get("count", 0) + 1
                continue
            for i in m2.fired:
                if i is not None and i not in first:
                    first[i] = path + [a]
                    last_new = cost + step_cost(a, legacy)
            if a.get("action") == "host" and "confirm" not in a:
                first.setdefault(CMD_BASE + hosts.index(a), path + [a])
                last_new = cost + step_cost(a, legacy)
            k2 = abskey(m2)
            if k2 in seen:
                continue
            seen.add(k2)
            heapq.heappush(queue, (cost + step_cost(a, legacy), seq, m2, path + [a]))
            seq += 1
        if len(seen) > max_states:
            limit = "state limit"
            break
        if log and time.time() - t0 > log * (1 + expanded // 4000) and expanded % 4000 == 0:
            print(f"  depth {len(path)}: {len(seen)} screens, queue {len(queue)}, rows {len(first)}, "
                  f"{time.time() - t0:.0f} s", file=sys.stderr)
    return {"first": first, "states": len(seen), "expanded": expanded, "max_depth_seen": depth_of,
            "errors": errors, "seconds": time.time() - t0, "last_new": last_new,
            "stopped": limit or "exhausted", "left": len(queue)}


def roots(spec: dict) -> list[tuple[str, dict]]:
    """The setups the committed stories use, without those that start on the same screen."""
    out, seen = [], set()
    for s in common.committed(spec)["stories"]:
        setup = s.get("setup") or {}
        if setup.get("state", "boot") != "boot":
            continue
        variables = dict(setup.get("vars", {}))
        variables.setdefault("network", ROBOT_NETWORK)
        m, _, _ = replay(spec, variables, [])
        k = abskey(m)
        if k not in seen:
            seen.add(k)
            out.append((s["id"], variables))
    return out


def extra_roots() -> list[tuple[str, dict]]:
    """Setups no committed story uses, for the rows that need an initialised device. These stories
    replay on the spec and Rust models only: the legacy simulator always boots as a fresh device."""
    return [
        ("device", {"network": "regtest", "pin_set": True, "first_boot": False, "pin": "1234"}),
        ("last-attempt", {"network": "regtest", "pin_set": True, "first_boot": False, "pin": "1234", "attempts_left": 1}),
        ("new-pin-warning", {"network": "regtest", "pin_set": True, "first_boot": True, "pin": "1234", "attempts_left": 3}),
    ]


# ------------------------------------------------------------------- stories
EXACT_BUTTONS = False   # --exact-buttons: a story compares the whole button list, in order


def expectations(spec: dict, variables: dict, steps: list[dict]) -> list[dict]:
    """Attach to every step what the model shows after it."""
    m = MODEL(spec, start="boot", variables=dict(variables, test_mnemonic=True))
    out = []
    for st in steps:
        snap = _apply(spec, m, st)
        step = dict(st)
        if step["action"] == "host" and "confirm" not in step:
            # answered by the tables: the answer is the expectation
            expect = {"response": m.host_result}
        elif step["action"] == "host":
            expect = {}
            if snap.get("template"):
                expect["screen"] = snap["template"]
                if snap.get("title"):
                    expect["title"] = snap["title"]
            if m.host_result in ("success", "error: User cancelled"):
                expect["response"] = m.host_result
        else:
            expect = {"screen": snap["template"]}
            if snap.get("title"):
                expect["title"] = snap["title"]
            buttons = [b["text"] for b in snap.get("buttons") or []]
            if buttons:
                expect["buttons_exact" if EXACT_BUTTONS else "buttons"] = buttons
            if snap["template"] in ("prompt", "alert") and snap.get("message"):
                expect["message"] = snap["message"]
        step["expect"] = expect
        out.append(step)
    return out


def _shown(snap: dict, response) -> dict:
    """The fields of a snapshot that two models must show alike, in the order a reader meets them."""
    return {"state": snap["state"], "template": snap.get("template"), "screen": snap["screen"],
            "popup": bool(snap["popup"]), "title": snap.get("title"), "note": snap.get("note"),
            "message": snap.get("message"), "labels": list(snap.get("labels") or []),
            "buttons": [[b.get("text"), b.get("value")] for b in snap.get("buttons") or []],
            "response": response}


def snapshot_traces(spec: dict, stories: list[dict]) -> list[dict]:
    """What the model shows before the first step and after every step of every story. A second
    model replays the same steps and compares whole snapshots (tools/specgen/rust/snapshot_parity.rs):
    a story's expectations check some fields of some steps, a snapshot compares everything.
    A host request that opens a screen is answered within its step, so the frame after the step
    never shows that screen: for each of them a second frame is kept, the one the model shows
    while the request is open ("during", with the step it belongs to), and no answer yet."""
    out = []
    for s in stories:
        variables = dict(s["setup"]["vars"], test_mnemonic=True)
        m = MODEL(spec, start="boot", variables=variables)
        snaps = [_shown(m.snapshot(), m.host_result)]
        during = []
        for i, st in enumerate(s["steps"], 1):
            shown = _apply(spec, m, st)
            if st["action"] == "host" and isinstance(shown, dict) and shown.get("state") and shown.get("popup"):
                during.append({"step": i, **_shown(shown, None)})
            snaps.append(_shown(m.snapshot(), m.host_result))
        out.append({"id": s["id"], "tags": s["tags"], "state": "boot", "variables": variables, "snaps": snaps, "during": during})
    return out


def navigate_to(spec: dict, variables: dict, story: list, prefix: list, max_depth: int = 7) -> list | None:
    """Clicks that bring the end of `story` to the screen after `prefix`: breadth first over the
    buttons the model shows (Back-like ones first), so one story can walk several branches."""
    m, _, _ = replay(spec, variables, story)
    target = abskey(replay(spec, variables, prefix)[0])
    if abskey(m) == target:
        return []

    def order(cur):
        buttons = [b for b in cur.trace[-1].get("buttons") or [] if b.get("enabled", True)]
        return sorted(buttons, key=lambda b: 0 if normalize_label(SYMBOL_ALIASES.get(b["text"], b["text"])) in BACK_WORDS else 1)

    seen = {abskey(m)}
    queue = collections.deque([(m, [])])
    while queue:
        cur, steps = queue.popleft()
        if len(steps) >= max_depth:
            continue
        for b in order(cur):
            m2 = clone(cur)
            try:
                m2.act({"do": "click", "label": b["text"]})
            except SpecError:
                continue
            k2 = abskey(m2)
            if k2 in seen:
                continue
            seen.add(k2)
            s2 = steps + [{"action": "click", "label": b["text"]}]
            if k2 == target:
                return s2
            queue.append((m2, s2))
    return None


def build_stories(spec: dict, result: dict, max_len: int = 90) -> list[dict]:
    """Stories that cover every first path: a walk through the trie of the paths. After a branch
    the story walks back to the branching screen with the buttons the model shows; when no click
    path leads there (a host request changed the device, an alert ends the flow), a new story starts."""
    stories = []
    counters = collections.defaultdict(int)
    for label, r in result["results"].items():
        variables = r["variables"]
        trie: dict = {}
        for idx, path in sorted(r["first"].items()):
            node = trie
            for st in path:
                node = node.setdefault(json.dumps(st, sort_keys=True, ensure_ascii=False), {})
                node["#step"] = st

        tag = r.get("tag") or ""

        def close(story: list):
            counters[label] += 1
            tags = ["generated"] + ([tag] if tag else [])
            steps = expectations(spec, variables, story)
            if not tag and any(str(st.get("request", "")).startswith(p) for st in steps for p in MODEL_ONLY_REQUESTS):
                tags.append("model-only")   # the firmware does not answer this request
            stories.append({"id": f"gen.{len(stories) + 1:03d}",
                            "title": f"Generated from {label}: story {counters[label]}",
                            "tags": tags,
                            "setup": {"state": "boot", "vars": variables},
                            "steps": steps})

        def run(node: dict, prefix: list, story: list | None):
            for key in list(node):
                if key == "#step":
                    continue
                child = node[key]
                step = child["#step"]
                if story is not None and len(story) >= max_len:
                    close(story)
                    story = None
                if story is None:
                    story = list(prefix) + [step]
                else:
                    back = navigate_to(spec, variables, story, prefix)
                    if back is None:
                        close(story)
                        story = list(prefix) + [step]
                    else:
                        story.extend(back)
                        story.append(step)
                story = run(child, prefix + [step], story)
            return story

        run(trie, [], None)
    return stories


def coverage_of(spec: dict, variables: dict, steps: list) -> set:
    _, per, err = replay(spec, variables, steps)
    return {i for st in per for i in st}


# -------------------------------------------------------------------- report
def merged(a: dict) -> dict[int, tuple]:
    reached: dict[int, tuple] = {}
    for label, r in a["results"].items():
        for idx, path in rows_only(r["first"]).items():
            if idx not in reached or len(path) < len(reached[idx][1]):
                reached[idx] = (label, path)
    return reached


def summary(spec: dict, a: dict, static_rows: dict) -> dict:
    n_rows = len(spec["transitions"])
    reached = merged(a)
    sim = [i for i in range(n_rows) if not static_rows[i]["hardware"]]
    live = [i for i in range(n_rows) if static_rows[i]["live"]]
    live_sim = [i for i in live if not static_rows[i]["hardware"]]
    fired = [i for i in range(n_rows) if static_rows[i]["fired"]]
    fresh = {label: r for label, r in a["results"].items() if r.get("tag") == ""}   # replayable on the firmware
    first_rows = set().union(*(set(rows_only(r["first"])) for r in fresh.values())) if fresh else set()
    return {
        "roots": {label: {"screens": r["states"], "expanded": r["expanded"], "seconds": round(r["seconds"], 1),
                          "rows": len(rows_only(r["first"])), "commands": len(r["first"]) - len(rows_only(r["first"])),
                          "stopped": r["stopped"], "dead_ends": len(r["errors"])}
                  for label, r in a["results"].items()},
        "definitions": n_rows, "reached": len(reached),
        "reached_sim": len([i for i in reached if i in sim]),
        "live": len(live), "live_reached": len([i for i in live if i in reached]),
        "live_sim": len(live_sim), "live_sim_reached": len([i for i in live_sim if i in reached]),
        "fired": len(fired), "fired_reached": len([i for i in fired if i in reached]),
        "fired_not_reached": len([i for i in fired if i not in reached]),
        "live_sim_unfired_reached": len([i for i in live_sim if i not in fired and i in reached]),
        "live_sim_unreached": len([i for i in live_sim if i not in reached]),
        "legacy": {key: len([i for i in first_rows if key]) for key in ("rows", "sim", "live_sim")},
    }


def path_str(path) -> str:
    return " > ".join((st.get("label") or st.get("value") or st.get("request", ""))[:24].replace("\n", " ") for st in path)


def report(spec: dict, a: dict, static: dict, out=sys.stdout) -> None:
    rows = static["rows"]
    s = summary(spec, a, rows)
    reached = merged(a)

    def P(*x):
        print(*x, file=out)

    P(f"exploration of the spec model ({round(sum(r['seconds'] for r in a['results'].values()), 1)} s)")
    for label, r in s["roots"].items():
        P(f"  root {label}: {r['screens']} screens, {r['rows']} rows, {r['dead_ends']} dead ends, "
          f"{r['seconds']} s, stopped: {r['stopped']}")
    P(f"  rows reached {s['reached']} of {s['definitions']}; live by static analysis {s['live']}, of which reached {s['live_reached']}")
    P(f"  not hardware: live {s['live_sim']}, reached {s['live_sim_reached']}, reached but never fired by a committed story "
      f"{s['live_sim_unfired_reached']}, live and not reached {s['live_sim_unreached']}")
    P(f"  fired by a committed story {s['fired']}, of which reached {s['fired_reached']} (not reached {s['fired_not_reached']})")

    P("\n[1] rows a path reaches that no committed story fires (the test gap, simulator rows only)")
    gap = [i for i in sorted(reached) if not rows[i]["fired"] and not rows[i]["hardware"]]
    for i in gap:
        label, path = reached[i]
        P(f"  {rows[i]['id']:<10} {rows[i]['from']:<26} {json.dumps(rows[i]['arg'], ensure_ascii=False):<34} -> {str(rows[i]['to']):<26} "
          f"root {label} [{len(path)}] {path_str(path)}")
    P(f"  {len(gap)} rows")

    P("\n[2] rows the static analysis calls live but no path reaches (the modelling gap)")
    miss = [i for i in range(len(rows)) if rows[i]["live"] and i not in reached]
    for i in miss:
        P(f"  {rows[i]['id']:<10} {rows[i]['from']:<26} {json.dumps(rows[i]['arg'], ensure_ascii=False):<34} -> {str(rows[i]['to']):<26} "
          f"{'hardware' if rows[i]['hardware'] else 'model'} {json.dumps(rows[i]['when'], ensure_ascii=False) or ''}")
    P(f"  {len(miss)} rows ({len([i for i in miss if not rows[i]['hardware']])} not hardware)")

    P("\n[3] rows a committed story fires that the exploration did not reach (every one must have a reason)")
    for i in range(len(rows)):
        if rows[i]["fired"] and i not in reached:
            P(f"  {rows[i]['id']:<10} {rows[i]['from']:<26} {json.dumps(rows[i]['arg'], ensure_ascii=False):<34} -> {str(rows[i]['to'])}")
    P(f"  {s['fired_not_reached']} rows")

    P("\n[4] dead ends: an enabled button or key the model offers with no transition behind it")
    n = 0
    shown = set()
    for label, r in a["results"].items():
        for k, e in r["errors"].items():
            act = e["action"]
            if act.get("action") != "click":
                continue
            n += 1
            kk = (e["state"], act.get("label"))
            if kk in shown:
                continue
            shown.add(kk)
            P(f"  {e['state']}: {act.get('label')!r}: {e['error'][:120]}")
    P(f"  {len(shown)} distinct dead ends ({n} over all roots)")


def write_snapshots(path: str, traces: list[dict]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for t in traces:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print(f"wrote what the model shows after every step of {len(traces)} stories to {path} "
          f"({sum(len(t['snaps']) for t in traces)} snapshots)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", help="write the machine-readable result here")
    ap.add_argument("--stories", help="write generated stories to this file")
    ap.add_argument("--max-depth", type=int, default=30)
    ap.add_argument("--no-extra", action="store_true", help="only the setups the committed stories use")
    ap.add_argument("--no-host", action="store_true", help="no host requests")
    ap.add_argument("--cache", help="keep the search result in this file and reuse it on the next run")
    ap.add_argument("--exact-buttons", action="store_true",
                    help="a story compares the whole button list of a screen, in order (buttons_exact), not a subset")
    ap.add_argument("--snapshots", help="with --stories: also write what the model shows after every step, "
                                        "one story per line, for tools/specgen/rust/snapshot_parity.rs")
    args = ap.parse_args()
    global EXACT_BUTTONS
    EXACT_BUTTONS = args.exact_buttons
    spec = load_spec()
    static = identity.analyse(spec)
    t0 = time.time()
    story_roots = roots(spec)
    # every committed setup twice: once restricted to what the firmware harness can replay, once
    # with everything the model accepts; then the setups no committed story uses
    plan = [(label, v, True, "") for label, v in story_roots]
    plan += [(label + " (model only)", v, False, "model-only") for label, v in story_roots]
    plan += [(label, v, False, "spec-only") for label, v in ([] if args.no_extra else extra_roots())]
    a: dict = {"results": {}}
    if args.cache and Path(args.cache).exists():
        raw = json.loads(Path(args.cache).read_text())
        for label, r in raw["results"].items():
            a["results"][label] = dict(r, first={int(k): v for k, v in r["first"].items()})
    else:
        for label, variables, legacy, tag in plan:
            a["results"][label] = explore(spec, variables, max_depth=args.max_depth, host=not args.no_host,
                                          legacy=legacy, log=60)
            a["results"][label]["variables"] = variables
            a["results"][label]["tag"] = tag
        if args.cache:
            Path(args.cache).write_text(json.dumps(a, ensure_ascii=False))
    report(spec, a, static)
    reached = merged(a)
    if args.list:
        rows = static["rows"]
        print("\nevery definition")
        for i, r in enumerate(rows):
            tag = f"root {reached[i][0]} [{len(reached[i][1])}]" if i in reached else "no path"
            print(f"  {r['id']:<10} {r['from']:<26} {str(r['do']):<7} {json.dumps(r['arg'], ensure_ascii=False):<34} -> {str(r['to']):<26} {tag}")
    if args.stories:
        stories = build_stories(spec, a)
        ids = {r["id"] for r in static["rows"]}
        for s in stories:   # self-check: every generated story replays in the model and fires what it says
            _, per, err = replay(spec, s["setup"]["vars"], s["steps"])
            if err is not None:
                raise SystemExit(f"generated story {s['id']} does not replay: {err}")
        Path(args.stories).write_text(json.dumps({"$comment": "Generated by tools/specgen/explore.py - do not edit.", "stories": stories},
                                                 indent=1, ensure_ascii=False) + "\n")
        live_sim = {i for i, r in enumerate(static["rows"]) if r["live"] and not r["hardware"]}
        fired_by: dict = {}
        for tag in ("firmware-replayable", "model-only", "spec-only"):
            cov: set = set()
            for s in stories:
                mine = [t for t in s["tags"] if t != "generated"]
                if (tag == "firmware-replayable" and not mine) or tag in mine:
                    cov |= coverage_of(spec, s["setup"]["vars"], s["steps"])
            fired_by[tag] = cov
        n_firmware = sum(1 for s in stories if s["tags"] == ["generated"])
        print(f"\nwrote {len(stories)} stories to {args.stories} ({sum(len(s['steps']) for s in stories)} steps) in "
              f"{time.time() - t0:.1f} s: {n_firmware} replayable on the firmware, "
              f"{sum(1 for s in stories if 'model-only' in s['tags'])} model-only, "
              f"{sum(1 for s in stories if 'spec-only' in s['tags'])} spec-only")
        for tag, cov in fired_by.items():
            print(f"  stories {tag:<21} fire {len(cov):>3} rows, {len(live_sim & cov):>3} of the {len(live_sim)} live simulator rows")
        if args.snapshots:
            write_snapshots(args.snapshots, snapshot_traces(spec, stories))
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": summary(spec, a, static["rows"]),
                                               "reached": {static["rows"][i]["id"]: {"root": label, "steps": len(path), "path": path}
                                                           for i, (label, path) in reached.items()}},
                                              indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
