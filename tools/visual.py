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
def needs_capture(out: Path, run: str, story_id: str, executor: str) -> bool:
    path = out / "captures" / executor / run / story_id / "manifest.json"
    if not path.is_file():
        return True
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return True
    if manifest.get("executor") != executor or manifest.get("error"):
        return True
    folder = path.parent
    for step in manifest.get("steps", []):
        for shot in [step.get("stable"), *step.get("host_screens", []), step.get("transition")]:
            if shot and not (folder / shot["png"]).is_file():
                return True
    return False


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
    todo = [(run, s["id"]) for run in runs for s in every
            if any(needs_capture(out, run, s["id"], e) for e in executors)]
    done = len(runs) * len(every) - len({(r, i) for r, i in todo})
    say(f"visual: {len(every)} stories, runs {', '.join(runs)}, executors {', '.join(executors)}; "
        f"{len(todo)} to capture, {done} already captured")
    if not todo:
        return 0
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
    card = default_card(out)
    workers = max(1, min(args.workers, len(todo)))
    shards = [todo[k::workers] for k in range(workers)]
    began = time.time()
    procs = []
    for k, items in enumerate(shards):
        cmd = [str(ROOT / "tools" / "netns-exec"), sys.executable, __file__, "_shard",
               "--out", str(out), "--legacy-root", args.legacy_root, "--loopback", args.loopback or "",
               "--card", str(card), "--network", args.network, "--executors", ",".join(executors),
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
        f"{errors} with an error, {failed} shards failed; logs under {out}/shard-*.log")
    return 1 if failed else 0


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
                if not needs_capture(out, run, sid, name):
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
                         name_suffix="-partial" if partial else "")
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
    c.set_defaults(fn=cmd_compare)

    for name, fn, help_text in (("atlas", cmd_atlas, "the browsable atlas over the results"),
                                ("clusters", cmd_clusters, "the differences not accepted, clustered by likely cause"),
                                ("status", cmd_status, "the checkpoint: what is captured, compared, clustered, next"),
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
        c.set_defaults(fn=fn)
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

    s = sub.add_parser("_shard", help=argparse.SUPPRESS)
    s.add_argument("--out", required=True)
    s.add_argument("--legacy-root", required=True)
    s.add_argument("--loopback", required=True)
    s.add_argument("--card", required=True)
    s.add_argument("--network", required=True)
    s.add_argument("--executors", required=True)
    s.add_argument("--items", required=True)
    s.add_argument("--quiet", action="store_true")
    s.add_argument("--loud", dest="quiet", action="store_false")
    s.set_defaults(fn=cmd_shard)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
