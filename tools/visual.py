#!/usr/bin/env python3
"""Visual differential testing: what the two implementations show, compared mechanically.

  .venv/bin/python tools/visual.py <command> [options]      (docs/visual-parity.md says the method)

  capture [--stories ID ... | --file FILE ... | --representatives | --all]
          [--executors legacy_sim rust_renderer] [--repeat N] [--workers N]
      what each implementation shows at every step of the stories: one PNG at rest per step,
      with the device's own account of it and its provenance (build/visual/captures/<run>/)
  compare [--all | --stories ID ... | --file FILE ... | --representatives]
          [--a legacy_sim@r1 --b rust_renderer@r1] [--repeat-run r2] [--kind KIND] [--policy ID]
          [--workers N] [--no-triplets]
      every pair of captures of a step: the measures, the semantics, the class, a triplet
      (build/visual/results-<kind>-<a>-<b>.jsonl, build/visual/triplets/)
  photo [--run r1] [--profile near|far] [--executors ...]
      a run of synthetic photographs of a run of captures, rectified (compare --kind optical)
  atlas [--limit N]           the browsable atlas over the results (build/visual/atlas/)
  clusters [--measure M] [--priority P] [--limit N]
                               the differences clustered by their finding, reconciled with the
                               spec, the obligations and the recorded divergences
  packet <cluster-id> | <story>/<step>
                               one compact review packet: a triplet, the measures, the rules
  validate-policy             the policies and the accepted divergences are well formed
  self-check                  the mutations on captured screens: that a defect is caught
  status                      the checkpoint: what is captured, compared, clustered, next

Nothing here judges the work (tools/gate.sh does) and nothing here changes a pixel: a class
is a finding for a person, and an accepted divergence is a decision recorded with its reference.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "rust" / "board" / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import visual.stories as stories  # noqa: E402

BUILD = ROOT / "build" / "visual"


def say(text: str) -> None:
    print(text, flush=True)


# ------------------------------------------------------------------ capture
def capture_inputs(executor: str, story: dict, legacy_root: str | None, loopback: str | None) -> dict:
    """What a capture of the story depends on today: the code that captures, the story, and the
    binary that shows the screens. What is not known here is left out, and not compared."""
    from visual.capture import digest_file, driver_digest

    inputs = {"driver": driver_digest(), "story": story["fixture_sha256"]}
    binary = {"rust_renderer": Path(loopback) if loopback else None,
              "legacy_sim": Path(legacy_root) / "bin" / "micropython_unix" if legacy_root else None}.get(executor)
    if binary is not None and binary.is_file():
        inputs["loopback" if executor == "rust_renderer" else "simulator"] = digest_file(binary)
    return inputs


def keep_file(out: Path, executor: str, run: str) -> Path:
    return out / "captures" / executor / run / ".keep"


def needs_capture(out: Path, run: str, story_id: str, executor: str, story: dict | None = None,
                  legacy_root: str | None = None, loopback: str | None = None, force: bool = False) -> bool:
    """Whether the story is to be captured: never captured, captured with an error or without one
    of its images; with --force, always, a kept run excepted; a capture that records its inputs,
    again when one of them changed (the driver, the story, the binary) and its run is not kept.
    A capture of before the inputs were recorded is read by its being whole only: nothing takes
    its place by itself."""
    path = out / "captures" / executor / run / story_id / "manifest.json"
    if not path.is_file():
        return True
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return True
    kept = keep_file(out, executor, run).is_file()
    if force and kept:
        raise SystemExit(f"visual: the run {executor}@{run} is kept ({keep_file(out, executor, run)}); nothing is captured into it again")
    if manifest.get("executor") != executor or manifest.get("error"):
        return True
    folder = path.parent
    for step in manifest.get("steps", []):
        for shot in [step.get("stable"), *step.get("host_screens", []), step.get("transition")]:
            if shot and not (folder / shot["png"]).is_file():
                return True
    if force:
        return True
    inputs = manifest.get("inputs")
    if not inputs or story is None or kept:
        return False
    now = capture_inputs(executor, story, legacy_root, loopback)
    return any(k in inputs and inputs[k] != v for k, v in now.items())


def templates_of(out: Path, run: str, story_id: str, executors: list[str]) -> set:
    """The kinds of screen a story showed in a run, read of its captures."""
    seen = set()
    for executor in executors:
        path = out / "captures" / executor / run / story_id / "manifest.json"
        if path.is_file():
            try:
                seen |= {st.get("screen") for st in json.loads(path.read_text(encoding="utf-8")).get("steps", [])}
            except ValueError:
                pass
    return seen


def default_card(out: Path) -> Path:
    """The card of the loopback devices: an empty raw FAT volume, made once."""
    card = out / "card.img"
    if not card.is_file():
        import sdcard

        sdcard.make(card)
    return card


def cmd_capture(args) -> int:
    out = Path(args.out)
    every = stories.select(args.stories, args.file, args.all, args.representatives)
    executors = [e for e in args.executors.split(",") if e]
    runs = args.run.split(",") if args.run else [f"r{n}" for n in range(1, args.repeat + 1)]
    if not args.legacy_root:
        from specter_harness.legacy_sim import default_legacy_root

        args.legacy_root = str(default_legacy_root())
    if "rust_renderer" in executors:
        from visual.capture import build_hint, default_loopback

        if not args.loopback:
            args.loopback = str(default_loopback() or "")
        if not Path(args.loopback).is_file():
            raise SystemExit(f"visual: the loopback example is not built ({args.loopback or 'not found'}); "
                             f"{build_hint()}, or name it with --loopback or SPECTER_VISUAL_LOOPBACK")

    def wanted(run: str, story: dict, executor: str) -> bool:
        return needs_capture(out, run, story["id"], executor, story, args.legacy_root, args.loopback, args.force)

    todo = [(run, s["id"]) for run in runs for s in every if any(wanted(run, s, e) for e in executors)]
    done = len(runs) * len(every) - len({(r, i) for r, i in todo})
    say(f"visual: {len(every)} stories, runs {', '.join(runs)}, executors {', '.join(executors)}; "
        f"{len(todo)} to capture, {done} as they are (whole, their inputs unchanged or their run kept)")
    left = []
    if args.impact:
        kinds = set(args.impact.get("templates", "").split(",")) - {""}
        touch = [item for item in todo if not (out / "captures" / executors[0] / item[0] / item[1]).is_dir()
                 or kinds & templates_of(out, item[0], item[1], executors)]
        left = [item for item in todo if item not in touch]
        todo = touch
        say(f"visual: --impact {kinds and ','.join(sorted(kinds))}: {len(todo)} of {len(todo) + len(left)} show these screens; "
            f"{len(left)} stay as captured, with the binary their manifest names")
    if not todo:
        lock_runs(out, runs, executors, args.lock)
        return 0
    began = time.time()
    card = default_card(out)
    failed = capture_shards(out, todo, executors, args, card)
    if args.verify and left:
        failed += verify_capture(out, left, executors, args, card)
    say(f"visual: captured in {time.time() - began:.0f} s in all; logs under {out}/shard-*.log")
    lock_runs(out, runs, executors, args.lock) if not failed else say("visual: the runs are not locked: a shard failed")
    return 1 if failed else 0


def lock_runs(out: Path, runs: list[str], executors: list[str], note: str | None) -> None:
    """A run kept as it is (`--lock`): no later capture writes over it, whatever changed, until
    the file is removed by hand. Written once the capture is whole, never before it."""
    if not note:
        return
    for run in runs:
        for e in executors:
            path = keep_file(out, e, run)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {note}\n")
    say(f"visual: runs {', '.join(runs)} of {', '.join(executors)} kept as they are ({note})")


def capture_shards(out: Path, todo: list, executors: list[str], args, card: Path) -> int:
    """One process per worker, each in a network namespace of its own."""
    workers = max(1, min(args.workers, len(todo)))
    shards = [todo[k::workers] for k in range(workers)]
    began = time.time()
    procs = []
    for k, items in enumerate(shards):
        cmd = [str(ROOT / "tools" / "netns-exec"), sys.executable, __file__, "_shard",
               "--out", str(out), "--legacy-root", args.legacy_root, "--loopback", args.loopback or "",
               "--card", str(card), "--network", args.network, "--executors", ",".join(executors),
               *(["--force"] if args.force else []),
               "--quiet" if args.quiet else "--loud", "--items", " ".join(f"{r}:{i}" for r, i in items)]
        log = open(out / f"shard-{k:02d}.log", "w")
        procs.append((subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), log))
    failed = 0
    for proc, log in procs:
        proc.wait()
        log.close()
        failed += proc.returncode != 0
    errors = 0
    for run, sid in todo:
        for e in executors:
            path = out / "captures" / e / run / sid / "manifest.json"
            if not path.is_file():
                errors += 1
            else:
                errors += bool(json.loads(path.read_text(encoding="utf-8")).get("error"))
    say(f"visual: captured {len(todo)} story-runs in {time.time() - began:.0f} s with {workers} workers; "
        f"{errors} with an error, {failed} shards failed")
    return 1 if failed else 0


def verify_capture(out: Path, left: list, executors: list[str], args, card: Path) -> int:
    """After a capture by --impact: stories outside the impact, captured again into a run of
    checking, their screens compared with those that stayed. One that differs says the impact
    was too narrow: capture everything."""
    import random

    run_of = {sid: run for run, sid in left}
    picked = random.Random(len(left)).sample(sorted({sid for _, sid in left}), min(args.verify, len({sid for _, sid in left})))
    say(f"visual: --verify {args.verify}: {len(picked)} stories outside the impact, captured again to see they stand")
    capture_shards(out, [("verify", sid) for sid in picked], executors,
                   argparse.Namespace(**{**vars(args), "force": True}), card)
    moved = []
    for sid in picked:
        for e in executors:
            old, new = (out / "captures" / e / run_of[sid] / sid / "manifest.json"), (out / "captures" / e / "verify" / sid / "manifest.json")
            if old.is_file() and new.is_file():
                was = [st["stable"].get("pixels_sha256") for st in json.loads(old.read_text())["steps"] if st.get("stable")]
                now = [st["stable"].get("pixels_sha256") for st in json.loads(new.read_text())["steps"] if st.get("stable")]
                if was != now:
                    moved.append(f"{e}:{sid}")
    say(f"visual: --verify: {len(moved)} of {len(picked) * len(executors)} captures differ from those that stayed"
        + ("; the impact was too narrow: " + ", ".join(moved) if moved else "; the impact held"))
    return 1 if moved else 0


def cmd_shard(args) -> int:
    """Inside the private network namespace: one loopback console, one simulator per story."""
    from specter_harness.spec import load_spec
    from visual import capture as vc

    out = Path(args.out)
    executors = []
    by_id = stories.by_id()
    spec = load_spec()
    legacy_commit = spec["theme"].get("legacy_commit")
    try:
        for item in args.items.split():
            run, sid = item.split(":", 1)
            story = by_id[sid]
            for name in args.executors.split(","):
                if not needs_capture(out, run, sid, name, story, args.legacy_root, args.loopback, args.force):
                    continue
                ex = next((e for e in executors if e.name == name), None)
                if ex is None:
                    ex = vc.executor_for(name, args.legacy_root, args.loopback, args.card, args.network)
                    executors.append(ex)
                if isinstance(ex, vc.RustRenderer) and ex.server is None:
                    (out / "work").mkdir(parents=True, exist_ok=True)
                    ex.start_server(out / "work")
                began = time.time()
                try:
                    manifest = vc.capture_story(ex, story, story["file"], out / "captures" / name, run,
                                                story["fixture_sha256"], args.network, legacy_commit)
                    state = (f"error {manifest['error']}" if manifest.get("error")
                             else f"{len(manifest['steps'])} steps")
                    if manifest.get("oracle_matches_spec") is False:
                        state += f"; WARNING: the legacy tree is at {manifest['provenance'].get('revision')}, the spec names {legacy_commit}"
                except Exception as e:  # noqa: BLE001 - one story failing must not end the shard
                    state = f"error {type(e).__name__}: {e}"[:300]
                if not args.quiet:
                    say(f"{run}:{sid} [{name}] {state} in {time.time() - began:.1f}s")
    finally:
        for ex in executors:
            ex.close()
    return 0


# ------------------------------------------------------------------ compare
def selected(args) -> list[dict]:
    """The stories a command names; none named: every story there is."""
    if args.stories or args.file or args.all or args.representatives:
        return stories.select(args.stories, args.file, args.all, args.representatives)
    return stories.all_stories()


def add_story_arguments(c) -> None:
    c.add_argument("--stories", nargs="*", default=[])
    c.add_argument("--file", action="append", help="every story of a story file (recorded.json, ...)")
    c.add_argument("--all", action="store_true")
    c.add_argument("--representatives", action="store_true")


def cmd_compare(args) -> int:
    from visual import compare as vc
    from visual.policy import load_policy

    from collections import Counter
    # a selection of the stories is not the run: its results do not take the place of the run's
    partial = not args.all and bool(args.stories or args.file or args.representatives)
    records = vc.compare(Path(args.out), args.a, args.b, selected(args), args.repeat_run or None,
                         load_policy(args.policy), args.kind, args.workers, not args.no_triplets,
                         name_suffix="-partial" if partial else "", cache=not args.no_cache)
    count = Counter(r["class"] for r in records)
    for cls, n in sorted(count.items(), key=lambda kv: -kv[1]):
        say(f"  {n:5d}  {cls}")
    failed = [r for r in records if "worker_error" in (r.get("codes") or [])]
    if failed:
        say(f"visual: {len(failed)} story could not be compared (a worker's failure); its results are not the run's")
    return 1 if failed else 0


def results_path(out: Path, kind: str, a: str, b: str) -> Path:
    return Path(out) / f"results-{kind}-{a.replace('@', '_')}-{b.replace('@', '_')}.jsonl"


def load_records(out: Path, kind: str, a: str, b: str) -> list[dict]:
    from visual.compare import load_results

    path = results_path(out, kind, a, b)
    if not path.is_file():
        raise SystemExit(f"visual: no results at {path}: run compare first")
    return load_results(path)


def cluster_records(records: list[dict]) -> list[dict]:
    from visual.cluster import cluster, reconcile

    return reconcile(cluster(records))


# ------------------------------------------------------------------- atlas
def cmd_atlas(args) -> int:
    from visual import atlas as va
    from visual.cluster import summary
    from visual.policy import load_policy

    records = load_records(Path(args.out), args.kind, args.a, args.b)
    clusters = cluster_records(records)
    info = summary(clusters, records)
    va.build(Path(args.out), records, clusters, info, args.a, args.b, load_policy(args.policy).id, args.kind)
    say(va.text_summary(clusters, info, args.limit))
    return 0


def cmd_clusters(args) -> int:
    from visual.cluster import priorities, summary

    records = load_records(Path(args.out), args.kind, args.a, args.b)
    clusters = cluster_records(records)
    if args.measure:
        clusters = [c for c in clusters if c["measure"] in args.measure.split(",")]
    if args.priority:
        wanted = priorities(args.priority)
        clusters = [c for c in clusters if c["priority"] in wanted]
        members = {(m["story"], m["step"], m["phase"], m["k"]) for c in clusters for m in c["members"]}
        records = [r for r in records if (r["story"], r["step"], r["phase"], r.get("k", 0)) in members]
    say(va_text_summary(clusters, summary(clusters, records), args.limit))
    return 0


def va_text_summary(clusters, info, limit):
    from visual.atlas import text_summary

    return text_summary(clusters, info, limit)


def cmd_packet(args) -> int:

    records = load_records(Path(args.out), args.kind, args.a, args.b)
    target = args.target
    chosen = []
    if target.startswith("C-"):
        clusters = {c["id"]: c for c in cluster_records(records)}
        if target not in clusters:
            raise SystemExit(f"visual: no cluster {target}; run clusters")
        c = clusters[target]
        chosen = [r for r in records if any(m["story"] == r["story"] and m["step"] == r["step"] and m["phase"] == r["phase"]
                                            and m.get("k", 0) == r.get("k", 0) for m in c["members"])]
        say(f"cluster {c['id']}: {c['title']}  P{c['priority']}  {c['screens']} screens in {len(c['stories'])} stories  [{c['status']}]")
        say("recorded: " + ("; ".join(f"{m['where']} {m['id']} ({m.get('state', m.get('title', ''))})" for m in c.get("known", [])) or "nothing"))
        if c.get("related"):
            say("related: " + "; ".join(f"{m['where']} {m['id']} ({m.get('state', m.get('title', ''))})" for m in c["related"]))
        chosen = sorted(chosen, key=lambda r: r["step"])[:args.each]
    else:
        story, _, step = target.partition("/")
        chosen = [r for r in records if r["story"] == story and (not step or r["step"] == int(step))]
    for r in chosen:
        say(f"\n{r['story']} step {r['step']} {r['phase']}{' ' + str(r['k']) if r['phase'] == 'host' else ''}  {r['template']}  {r['class']}")
        for reason in r["reasons"]:
            say(f"  - {reason}")
        for f in r.get("findings") or []:
            say(f"  [{f['measure']} {f['code']}] {f['detail']}")
        px = r.get("pixel") or {}
        if px:
            say(f"  pixels: {px.get('changed_ratio', 0):.2%} changed, SSIM {px.get('ssim')}; left out {r.get('left_out')}")
        say(f"  image: {Path(args.out) / r['triplet'] if r.get('triplet') else 'no triplet (compare without --no-triplets)'}")
    from visual.atlas import packet_image

    name = target.replace("/", "_").replace("@", "_")
    image = packet_image(chosen, Path(args.out) / "packets" / f"{name}.png", Path(args.out),
                         title=f"{target}  {chosen[0]['class'] if chosen else ''}")
    if image:
        say(f"\npacket image: {image}")
    return 0


def cmd_status(args) -> int:
    path = Path(args.out) / "atlas" / "checkpoint.json"
    if not path.is_file():
        raise SystemExit(f"visual: no checkpoint at {path}: run atlas")
    say(json.dumps(json.loads(path.read_text()), ensure_ascii=False, indent=1))
    return 0


# ------------------------------------------------------------------ causes, repro, history
def causes_of(out: Path, results: str, records: list[dict], clusters: list[dict], fresh: bool = False) -> dict:
    """The causes of one comparison: read from causes.json when that file is this comparison's
    (it says which), made from the records else. A file of another comparison is never taken."""
    from visual.causes import Inventories, attribute

    path, doc = out / "causes.json", None
    if path.is_file() and not fresh:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            doc = None
    if not doc or doc.get("results") != results:
        doc = attribute(records, clusters, Inventories())
    return {**doc, "results": results}


def cmd_causes(args) -> int:
    """Every cluster under a cause: what in the two implementations makes it (visual/causes.py)."""
    from visual.causes import Inventories, attribute
    from visual.cluster import priorities

    out = Path(args.out)
    records = load_records(out, args.kind, args.a, args.b)
    clusters = cluster_records(records)
    doc = causes_of(out, results_path(out, args.kind, args.a, args.b).name, records, clusters, fresh=True)
    (out / "causes.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    total = doc["summary"]
    say(f"visual: {len(clusters)} clusters stand under {total['causes']} causes ({total['roots']} roots): {total['fix']} to fix, "
        f"{total['review']} to review, {total['record']} the legacy's own, {total['note']} reported only; "
        f"{total['screens_to_fix']} screens on the causes to fix")
    shown = 0
    for c in doc["causes"]:
        if args.priority and c["priority"] not in priorities(args.priority):
            continue
        if args.triage and c["triage"] not in args.triage.split(","):
            continue
        shown += 1
        if shown > args.limit:
            break
        say(f"  {c['priority']} {c['triage']:6} {c['where']:7} {c['screens']:4} scr {len(c['clusters']):3} cl {len(c['templates']):2}t  "
            f"{c['kind']:18} {c['title'][:100]}  {c['id']}")
    say(f"causes: {out / 'causes.json'}")
    return 0


def cmd_repro(args) -> int:
    """A repro package per cause (visual/repro.py); `--check` takes the port's capture again."""
    import argparse

    from visual import repro as vr
    from visual.causes import Inventories
    from visual.cluster import priorities
    from visual.policy import load_policy

    out = Path(args.out)
    if not args.legacy_root:                         # as capture does: the harness's tree of the legacy
        from specter_harness.legacy_sim import default_legacy_root
        args.legacy_root = str(default_legacy_root())
    records = load_records(out, args.kind, args.a, args.b)
    clusters = cluster_records(records)
    doc = causes_of(out, results_path(out, args.kind, args.a, args.b).name, records, clusters)
    path = out / "causes.json"
    wanted = [c for c in doc["causes"] if args.id in ("all", c["id"]) or c["id"].startswith(args.id) or args.id in c["clusters"]]
    if args.id == "all":
        wanted = [c for c in doc["causes"] if c["triage"] in ("fix", "review") and c["priority"] in priorities(args.priority)]
    if not wanted:
        raise SystemExit(f"visual: no cause {args.id!r} in {path}: run causes first")
    by_id = {c["id"]: c for c in clusters}
    inv, policy = Inventories(), load_policy(args.policy)
    runs = {"legacy_sim": args.a.split("@")[-1], "rust_renderer": args.b.split("@")[-1]}
    card = default_card(out)
    for cause in wanted:
        keys = {(m["story"], m["step"], m["phase"], m.get("k", 0)) for cid in cause["clusters"] for m in by_id.get(cid, {}).get("members", [])}
        members = [r for r in records if (r["story"], r["step"], r["phase"], r.get("k", 0)) in keys]
        pkg = vr.package(cause, members, out, policy, inv, runs)
        target = out / "repro" / f"{pkg['id']}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(pkg, ensure_ascii=False, indent=1) + "\n")
        say(f"repro {pkg['id']}: {pkg['title'][:92]}")
        say(f"  {len(pkg['steps'])} steps of {pkg['example']['story']} to step {pkg['example']['step']} ({pkg['example']['class']}); "
            f"image {pkg['image']}; {len(pkg['symbols'])} symbols; {target.stat().st_size} B")
        if args.check:
            sid = vr.candidate(pkg, out)
            shard = argparse.Namespace(**{**vars(args), "force": True, "workers": 1, "quiet": True})
            capture_shards(out, [("repro", sid)], ["rust_renderer"], shard, card)
            verdict = vr.judge(pkg, out, sid)
            kept = out / "candidates"                         # out of the stories: a later --all does not take it
            kept.mkdir(exist_ok=True)
            (out / "stories" / f"{sid}.json").replace(kept / f"{sid}.json")
            pkg["regression"]["last"] = verdict
            target.write_text(json.dumps(pkg, ensure_ascii=False, indent=1) + "\n")
            say(f"  check: {verdict['status']} ({verdict.get('template')}): {verdict['said']}")
    return 0


def cmd_history(args) -> int:
    """What this comparison came to, kept beside the others (visual/history.py), and what moved."""
    from visual import history as vh
    from visual.causes import Inventories, attribute
    from visual.cache import tool_digest
    from visual.scorecard import revisions

    out = Path(args.out)
    records = load_records(out, args.kind, args.a, args.b)
    clusters = cluster_records(records)
    path = out / "causes.json"
    results = results_path(out, args.kind, args.a, args.b).name
    doc = causes_of(out, results, records, clusters, fresh=args.fresh)
    if args.fresh or not path.is_file():
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    name = args.name or results[len("results-"):-len(".jsonl")]
    one = vh.entry(records, doc, clusters, results, {"a": args.a, "b": args.b}, revisions(out, args.a, args.b),
                   {"digest": tool_digest()})
    saved = vh.save(out, one, name)
    before = [e for e in vh.entries(out) if e is not one and e.get("results") != results and e.get("at", "") <= one["at"]]
    said = vh.said(vh.delta(before[-1] if before else None, one), one)
    say(said)
    say(f"history: {saved}")
    return 0


def cmd_calibrate(args) -> int:
    """The classifier held against the known (visual/calibrate.py): read after causes."""
    from visual import calibrate as vc
    from visual.causes import Inventories, attribute

    out = Path(args.out)
    records = load_records(out, args.kind, args.a, args.b)
    clusters = cluster_records(records)
    results = results_path(out, args.kind, args.a, args.b).name
    report = vc.calibrate(out, results, records, causes_of(out, results, records, clusters), clusters)
    target = out / "calibration.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    say(vc.said(report))
    say(f"calibration: {target}")
    return 1 if report["failed"] else 0


def cmd_explore(args) -> int:
    """A bounded walk of the controls no story clicks (visual/explore.py): candidates of the stories,
    captured on both sides into a run of their own, and what they reach that no story reached."""
    import shutil

    from visual import explore as ve
    from visual.compare import compare as run_compare
    from visual.policy import load_policy

    out = Path(args.out)
    began = time.time()
    known = ve.walked(out, args.known_run, "rust_renderer")
    unclicked = sum(1 for n in known.values() for b in n["buttons"] if ("click", b) not in n["tried"])
    edges = ve.spec_edges()
    picks = ve.candidates(known, edges, args.limit)
    say(f"visual: the stories of {args.known_run} reached {len(known)} screens; {unclicked} controls were never clicked; "
        f"the spec has {len(edges)} transitions into states no story exercises; {len(picks)} candidates taken (limit {args.limit})")
    if not picks:
        return 0
    cands = ve.candidate_stories(picks, {s["id"]: s for s in stories.all_stories()})
    extra = out / "stories" / "explore.json"
    extra.parent.mkdir(parents=True, exist_ok=True)
    extra.write_text(json.dumps({"stories": cands}, indent=1, ensure_ascii=False) + "\n")
    capture = argparse.Namespace(out=args.out, stories=[], file=["extra:explore.json"], all=False, representatives=False,
                                 executors="legacy_sim,rust_renderer", repeat=1, force=True, lock=None, impact=None, verify=0,
                                 run=args.run, workers=args.workers, network=args.network, legacy_root=args.legacy_root,
                                 loopback=args.loopback, quiet=True)
    cmd_capture(capture)
    with_errors = sum(1 for n in range(1, len(picks) + 1) for ex in ("legacy_sim", "rust_renderer")
                      if (_m := ve._manifest(out, ex, args.run, f"explore-{n:03d}")) and _m.get("error"))
    chosen = [s for s in stories.all_stories() if s["file"] == "extra:explore.json"]
    run_compare(out, f"legacy_sim@{args.run}", f"rust_renderer@{args.run}", chosen, None, load_policy(args.policy),
                "legacy_vs_port", args.workers, True, say, None, "-explore")
    rep = ve.report(out, args.run, args.known_run, picks, time.time() - began, with_errors)
    (out / "explore.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n")
    say(ve.said(rep))
    say(f"exploration: {out / 'explore.json'}")
    keep = out / "candidates"
    keep.mkdir(exist_ok=True)
    shutil.move(str(extra), str(keep / f"explore-{args.run}.json"))      # out of the stories: a later --all does not take them
    return 0


def cmd_framebuffer(args) -> int:
    """The firmware's frame, encoded from a capture and decoded by the harness (visual/framebuffer.py)."""
    from visual import framebuffer as vf

    rep = vf.of_run(Path(args.out), args.run, args.stories or ["crawl.009"])
    (Path(args.out) / "framebuffer.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n")
    say(vf.said(rep))
    return 0


def cmd_scorecard(args) -> int:
    from visual.scorecard import scorecard, table

    build = Path(args.out)
    card = scorecard(build, Path(args.results) if args.results else None, Path(__file__).resolve())
    path = Path(args.save) if args.save else build / "scorecard.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, ensure_ascii=False, indent=1) + "\n")
    say(table(card))
    say(f"scorecard: {path}")
    return 0


def cmd_validate_policy(args) -> int:
    from visual.policy import ACCEPTED_FILE, all_policies, validate_accepted, validate_policy

    problems = 0
    for policy in all_policies():
        found = validate_policy(policy.doc)
        say(f"{policy.path.name}: {'ok' if not found else '; '.join(found)}")
        problems += len(found)
    doc = json.loads(ACCEPTED_FILE.read_text())
    found = validate_accepted(doc)
    say(f"{ACCEPTED_FILE.name}: {len(doc.get('entries', []))} entries, {'ok' if not found else '; '.join(found)}")
    problems += len(found)
    for entry in doc.get("entries", []):
        for ref in re.findall(r"[\w./-]+\.(?:md|json|toml|py|rs)", str(entry.get("reference", ""))):
            if not (ROOT / ref).is_file():
                say(f"  {entry['id']}: the reference names a file that is not in the tree: {ref}")
                problems += 1
    say("visual: policies and accepted divergences are well formed" if not problems else f"visual: {problems} problems")
    return 1 if problems else 0


def cmd_photo(args) -> int:
    from visual.photo import photo_run

    name = args.name or f"photo-{args.run}-{args.profile}"
    for executor in args.executors.split(","):
        photo_run(Path(args.out), executor, args.run, name, args.profile, log=say)
    return 0


def cmd_self_check(args) -> int:
    from visual.mutate import self_check
    from visual.policy import load_policy

    report = self_check(Path(args.out), load_policy(args.policy) if args.policy else None)
    return 1 if report["failed"] else 0


# ------------------------------------------------------------------- main
def impact_arg(text: str) -> dict:
    kind, _, value = text.partition("=")
    if kind != "templates" or not value:
        raise argparse.ArgumentTypeError("the impact is named as templates=alert,prompt")
    return {"templates": value}


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tools/visual.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    c = sub.add_parser("capture", help="what each implementation shows at every step")
    c.add_argument("--stories", nargs="*", default=[])
    c.add_argument("--file", action="append", help="every story of a story file (recorded.json, ...)")
    c.add_argument("--all", action="store_true")
    c.add_argument("--representatives", action="store_true")
    c.add_argument("--executors", default="legacy_sim,rust_renderer")
    c.add_argument("--repeat", type=int, default=1, help="capture every story this many times (runs r1..rN)")
    c.add_argument("--force", action="store_true", help="capture again what is there (a kept run excepted)")
    c.add_argument("--lock", metavar="NOTE", help="keep the runs after this capture: nothing is captured into them again")
    c.add_argument("--impact", type=impact_arg,
                   help="capture only the stories that show these kinds of screen (templates=alert,prompt): the "
                        "others stay as captured, with the binary their manifest names")
    c.add_argument("--verify", type=int, default=0, metavar="N",
                   help="after --impact: N stories outside it are captured again into the run 'verify' and compared")
    c.add_argument("--run", help="the names of the runs to fill, comma separated (default: r1..rN)")
    c.add_argument("--workers", type=int, default=4, help="stories captured at once, each in a namespace of its own")
    c.add_argument("--out", default=str(BUILD))
    c.add_argument("--network", default="regtest")
    c.add_argument("--legacy-root", help="the tree of the legacy (default: the harness's, SPECTER_LEGACY_ROOT)")
    c.add_argument("--loopback", help="the loopback example built for the host (default: SPECTER_VISUAL_LOOPBACK, "
                    "then CARGO_TARGET_DIR, then rust/board/target)")
    c.add_argument("--quiet", action="store_true")
    c.set_defaults(fn=cmd_capture)

    c = sub.add_parser("compare", help="every pair of captures of a screen: the measures, the class")
    add_story_arguments(c)
    c.add_argument("--a", default="legacy_sim@r1", help="the one side: executor@run")
    c.add_argument("--b", default="rust_renderer@r1", help="the other side: executor@run")
    c.add_argument("--repeat-run", default="r2", help="the second capture of each side, that says what moves "
                    "(none: no screen is known to repeat itself)")
    c.add_argument("--kind", default="legacy_vs_port", choices=["legacy_vs_port", "port_vs_candidate",
                                                               "same_implementation", "optical"])
    c.add_argument("--policy", default="framebuffer-v1")
    c.add_argument("--workers", type=int, default=6)
    c.add_argument("--out", default=str(BUILD))
    c.add_argument("--no-triplets", action="store_true", help="no image per screen, only the records")
    c.add_argument("--no-cache", action="store_true", help="measure every screen again; read nothing of the cache")
    c.set_defaults(fn=cmd_compare)

    for name, fn, help_text in (("atlas", cmd_atlas, "the browsable atlas over the results"),
                                ("clusters", cmd_clusters, "the differences not accepted, clustered by likely cause"),
                                ("status", cmd_status, "the checkpoint: what is captured, compared, clustered, next"),
                                ("causes", cmd_causes, "the clusters under their causes: what in the two implementations makes them"),
                                ("history", cmd_history, "what the comparison came to, beside the runs before it"),
                                ("calibrate", cmd_calibrate, "the classifier held against the known defects and the harmless differences"),
                                ("validate-policy", cmd_validate_policy, "the policies and the accepted divergences are well formed")):
        c = sub.add_parser(name, help=help_text)
        c.add_argument("--out", default=str(BUILD))
        c.add_argument("--a", default="legacy_sim@r1")
        c.add_argument("--b", default="rust_renderer@r1")
        c.add_argument("--kind", default="legacy_vs_port")
        c.add_argument("--policy", default="framebuffer-v1")
        c.add_argument("--limit", type=int, default=40)
        if name == "clusters":
            c.add_argument("--measure", help="only clusters of these measures (security,layout,color,...)")
            c.add_argument("--priority", help="only these priorities: 0, 0,2 or 0-2")
        if name == "causes":
            c.add_argument("--priority", help="only these priorities: 0, 0,2 or 0-2")
            c.add_argument("--triage", help="only causes to fix, to review, to record (comma separated)")
        if name == "history":
            c.add_argument("--name", help="the entry's name (default: the results file's)")
            c.add_argument("--fresh", action="store_true", help="read the causes again before writing the entry")
        c.set_defaults(fn=fn)
    c = sub.add_parser("explore", help="a bounded walk of the controls no story clicks: candidates, captured and compared")
    c.add_argument("--limit", type=int, default=40, help="at most this many candidates (one unclicked control each)")
    c.add_argument("--known-run", default="t1", help="the run whose captures say what the stories reached")
    c.add_argument("--run", default="explore", help="the run the candidates are captured into")
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--out", default=str(BUILD))
    c.add_argument("--policy", default="framebuffer-v1")
    c.add_argument("--network", default="regtest")
    c.add_argument("--legacy-root")
    c.add_argument("--loopback")
    c.set_defaults(fn=cmd_explore)
    c = sub.add_parser("repro", help="a repro package for a cause (K-...), a cluster's cause (C-...), or every cause (all)")
    c.add_argument("id", help="K-... (a prefix does), C-..., or all")
    c.add_argument("--check", action="store_true", help="take the steps again on the port only and say whether the cause still shows")
    c.add_argument("--priority", default="0-3", help="with `all`: the causes of these priorities")
    c.add_argument("--out", default=str(BUILD))
    c.add_argument("--a", default="legacy_sim@r1")
    c.add_argument("--b", default="rust_renderer@r1")
    c.add_argument("--kind", default="legacy_vs_port")
    c.add_argument("--policy", default="framebuffer-v1")
    c.add_argument("--network", default="regtest")
    c.add_argument("--legacy-root")
    c.add_argument("--loopback")
    c.set_defaults(fn=cmd_repro)
    c = sub.add_parser("photo", help="a run of synthetic photographs of a run of captures (optical)")
    c.add_argument("--run", default="r1", help="the run of captures photographed")
    c.add_argument("--name", help="the run written (default: photo-<run>-<profile>)")
    c.add_argument("--profile", default="near", choices=["near", "far"])
    c.add_argument("--executors", default="rust_renderer,legacy_sim")
    c.add_argument("--out", default=str(BUILD))
    c.set_defaults(fn=cmd_photo)
    c = sub.add_parser("self-check", help="the mutations on captured screens: that a defect is caught")
    c.add_argument("--policy", help="the policy the mutations are judged under (default: the default policy)")
    c.add_argument("--out", default=str(BUILD))
    c.set_defaults(fn=cmd_self_check)

    c = sub.add_parser("packet", help="one compact review packet: a cluster, or a story's screens")
    c.add_argument("target", help="a cluster id (C-...) or STORY[/STEP]")
    c.add_argument("--each", type=int, default=3, help="screens of the cluster to print")
    c.add_argument("--out", default=str(BUILD))
    c.add_argument("--a", default="legacy_sim@r1")
    c.add_argument("--b", default="rust_renderer@r1")
    c.add_argument("--kind", default="legacy_vs_port")
    c.set_defaults(fn=cmd_packet)

    c = sub.add_parser("framebuffer", help="what a dump of the panel costs on the console, and that it compares (no board)")
    c.add_argument("--run", default="t1")
    c.add_argument("--stories", nargs="*", default=[])
    c.add_argument("--out", default=str(BUILD))
    c.set_defaults(fn=cmd_framebuffer)
    c = sub.add_parser("scorecard", help="what a parity session pays and gets: one small JSON, before and after")
    c.add_argument("--results", help="the results file read (default: the latest)")
    c.add_argument("--out", default=str(BUILD))
    c.add_argument("--save", help="also write the card here (default: <out>/scorecard.json)")
    c.set_defaults(fn=cmd_scorecard)

    s = sub.add_parser("_shard", help=argparse.SUPPRESS)
    s.add_argument("--out", required=True)
    s.add_argument("--legacy-root", required=True)
    s.add_argument("--loopback", required=True)
    s.add_argument("--card", required=True)
    s.add_argument("--network", required=True)
    s.add_argument("--executors", required=True)
    s.add_argument("--items", required=True)
    s.add_argument("--force", action="store_true")
    s.add_argument("--quiet", action="store_true")
    s.add_argument("--loud", dest="quiet", action="store_false")
    s.set_defaults(fn=cmd_shard)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
