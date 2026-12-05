"""`rw` command line."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__
from .backends import make_backend
from .config import PACKAGE_DIR, load_config
from .ledger import Ledger, summarize
from .migration import count_asserts, count_tests, get_migration
from .pipeline import backend_for, discover, override_backend, run_gates, run_units, write_inventory


def _add_run_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--label", default="main", help="run label; status groups by it (A/B prompt or model)")
    p.add_argument("--jobs", type=int, default=None)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--only", default=None, help="substring filter on the relative path")
    p.add_argument("--force", action="store_true", help="re-run units already done under this label")
    p.add_argument("--backend", choices=["opencode", "copilot", "openai", "mock"])
    p.add_argument("--model")
    p.add_argument("--provider")
    p.add_argument("--variant")
    p.add_argument("--max-repairs", type=int, default=None)
    p.add_argument("--include-complex", action="store_true")


def _ledger(cfg) -> Ledger:
    return Ledger(cfg.resolved_state_dir() / "ledger.jsonl")


def _select_units(cfg, args):
    units, skipped = discover(cfg)
    if getattr(args, "only", None):
        units = [u for u in units if args.only in u.rel]
    if cfg.skip_complex and not getattr(args, "include_complex", False):
        units = [u for u in units if u.difficulty == "simple"]
    if getattr(args, "limit", None):
        units = units[: args.limit]
    return units


def cmd_init(args) -> int:
    m = get_migration(args.migration)
    d = Path(args.dir)
    d.mkdir(parents=True, exist_ok=True)
    toml = d / "rw.toml"
    if toml.exists() and not args.force:
        print(f"{toml} exists (use --force to overwrite)")
    else:
        toml.write_text(m.default_toml, encoding="utf-8")
        print(f"wrote {toml}")
    pdir = d / "prompts" / m.name
    pdir.mkdir(parents=True, exist_ok=True)
    for src in (PACKAGE_DIR / "prompts" / m.name).glob("*.md"):
        dst = pdir / src.name
        if dst.exists() and not args.force:
            continue
        shutil.copy(src, dst)
        print(f"wrote {dst}")
    print("\nnext: edit rw.toml (include, backend), then: rw inventory && rw run --label base")
    return 0


def cmd_inventory(args) -> int:
    cfg = load_config(args.config)
    ledger = _ledger(cfg)
    units, skipped = discover(cfg)
    write_inventory(cfg, units, skipped, ledger)
    if args.json:
        print(json.dumps({"migration": cfg.migration,
                          "units": [{"id": u.id, "rel": u.rel, "out_rel": u.out_rel,
                                     "difficulty": u.difficulty, "tests": count_tests(u.contract),
                                     "asserts": count_asserts(u.contract), "reasons": u.reasons}
                                    for u in units],
                          "skipped": skipped}, indent=1))
        return 0
    n_simple = sum(1 for u in units if u.difficulty == "simple")
    print(f"migration {cfg.migration}: {len(units)} unit(s), {n_simple} simple, "
          f"{len(units) - n_simple} complex; {len(skipped)} skipped")
    for u in units:
        flag = "" if u.difficulty == "simple" else "  COMPLEX: " + "; ".join(u.reasons)
        print(f"  {u.rel} -> {u.out_rel}  tests={count_tests(u.contract)} "
              f"asserts={count_asserts(u.contract)}{flag}")
    for rel, why in skipped:
        print(f"  (skipped) {rel}: {why}")
    return 0


def cmd_run(args) -> int:
    cfg = override_backend(load_config(args.config), args)
    ledger = _ledger(cfg)
    units, skipped = discover(cfg)
    write_inventory(cfg, units, skipped, ledger)
    units = _select_units(cfg, args)
    if not args.force:
        done = ledger.done_units(args.label)
        units = [u for u in units if u.id not in done]
    if not units:
        print("nothing to run (all selected units are done under this label, or nothing selected)")
        return 0
    backend, _ = backend_for(cfg)
    print(f"running {len(units)} unit(s), migration={cfg.migration} backend={cfg.backend.name} "
          f"model={cfg.backend.model} jobs={args.jobs or cfg.jobs} label={args.label}", flush=True)
    results = run_units(units, cfg, backend, ledger, args.label, jobs=args.jobs)
    done = sum(1 for r in results if r["verdict"] == "done")
    print(f"\n{done}/{len(results)} done; `rw status --label {args.label}` for the table")
    return 0 if done == len(results) else 1


def cmd_repair(args) -> int:
    cfg = override_backend(load_config(args.config), args)
    ledger = _ledger(cfg)
    label = args.label
    stuck = ledger.stuck_units(label)
    if not stuck:
        print(f"no stuck units under label '{label}'")
        return 0
    units_all, _ = discover(cfg)
    by_id = {u.id: u for u in units_all}
    units = [by_id[u] for u in stuck if u in by_id]
    if args.only:
        units = [u for u in units if args.only in u.rel]
    backend_cfg = cfg.escalate_backend or cfg.backend
    backend = make_backend(backend_cfg, cwd=str(cfg.root))
    new_label = args.as_label or f"{label}+escalate"
    print(f"escalating {len(units)} stuck unit(s) with {backend_cfg.name}/{backend_cfg.model} "
          f"as label '{new_label}'", flush=True)
    results = run_units(units, cfg, backend, ledger, new_label, jobs=args.jobs)
    done = sum(1 for r in results if r["verdict"] == "done")
    print(f"\n{done}/{len(results)} done after escalation")
    return 0 if done == len(results) else 1


def cmd_map(args) -> int:
    from .map import STATUSES, build_map, check_map, load_map_spec, render_map, write_map
    if args.only and args.only not in STATUSES:
        raise SystemExit(f"unknown status '{args.only}'; one of {STATUSES}")
    spec = load_map_spec(args.spec)
    doc = build_map(spec)
    out = Path(args.out) if args.out else spec.out
    if out is not None and not args.json:
        write_map(doc, out)
    if args.json:
        print(json.dumps(doc, indent=1))
        return 0
    print(render_map(doc, only=args.only, show_all=args.all))
    if out is not None:
        print(f"\nwritten to {out} ({doc['summary']['entries']} entries)")
    problems = check_map(doc)
    if problems:
        print(f"\nmap problems ({len(problems)}):")
        for p in problems:
            print("  -", p)
    return 1 if problems and args.check else 0


def cmd_status(args) -> int:
    cfg = load_config(args.config)
    st = summarize(_ledger(cfg), label=args.label)
    print(json.dumps(st.to_dict(), indent=1) if args.json else st.table())
    return 0


def cmd_keywords(args) -> int:
    cfg = load_config(args.config)
    from .pytest_robot import keyword_catalogue
    text = keyword_catalogue(cfg, [x.strip() for x in args.libraries.split(",") if x.strip()])
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out} ({len(text)} chars)")
    else:
        print(text)
    return 0


def cmd_vectors(args) -> int:
    """The recorded oracle of a software port: what was recorded from the legacy module."""
    cfg = load_config(args.config)
    if cfg.migration != "python-rust":
        raise SystemExit("rw vectors applies to the python-rust migration")
    from . import vectors
    units = [u for u in discover(cfg)[0] if not args.only or args.only in u.rel]
    if not units:
        print("no units")
        return 1
    for u in units:
        doc = vectors.record_vectors(cfg, u.contract, refresh=args.refresh)
        print(f"{u.rel}: {json.dumps(doc.get('stats', {}), default=str)}")
        for v in doc.get("vectors", [])[:args.limit]:
            legacy = v["legacy"]
            shown = legacy.get("result", legacy)
            print(f"  [{v['status']}] {v['fn']}{vectors.args_summary(v['args'])} -> {vectors.short(shown)}")
    return 0


def cmd_land(args) -> int:
    cfg = load_config(args.config)
    ledger = _ledger(cfg)
    done = ledger.done_units(args.label)
    out_root = cfg.resolved_state_dir() / "out"
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    landed, conflicts = 0, []
    for unit_id, e in done.items():
        rel = e.get("out_rel") or str(Path(e["rel"]).with_suffix(".robot"))
        src = out_root / rel
        if not src.exists():
            continue
        dst = dest / rel
        if dst.exists() and not args.force:
            conflicts.append(str(dst))
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)
        landed += 1
    print(f"landed {landed} file(s) into {dest}")
    for c in conflicts:
        print(f"  conflict (use --force): {c}")
    return 0


def cmd_gates(args) -> int:
    """Run the migration's gates on an existing candidate against its source."""
    cfg = load_config(args.config)
    m = get_migration(cfg.migration)
    unit = m.unit_for(cfg, Path(args.source))
    if unit is None:
        print(f"no unit for {args.source} under migration '{m.name}' (check include/test_include)")
        return 2
    file = Path(args.robot)
    text = file.read_text(encoding="utf-8")
    clean, why = (text, "ok") if file.suffix == unit.target_suffix else m.extract(text)
    if clean is None:
        print(f"no {unit.target_suffix} file in {file}: {why}")
        return 2
    cfg.current_source_path = str(unit.path)
    try:
        m.prepare(cfg, unit, _ledger(cfg), "gates")
    except Exception as e:
        print(f"prepare failed (continuing): {type(e).__name__}: {e}")
    rc = 0
    for r in run_gates(unit, m.gates(cfg), clean, cfg):
        print(f"{'PASS' if r.ok else 'FAIL'} {r.name}: {r.summary}")
        for v in r.violations:
            print(f"   - {v}")
        for w in r.warnings:
            print(f"   - (warning) {w}")
        rc |= 0 if r.ok else 1
    return rc


def cmd_show(args) -> int:
    cfg = load_config(args.config)
    ledger = _ledger(cfg)
    m = get_migration(cfg.migration)
    matches = [u for u in discover(cfg)[0] if args.unit in u.id or args.unit in u.rel]
    if not matches:
        print("no such unit")
        return 1
    for u in matches:
        print(m.describe(u))
        print(f"difficulty: {u.difficulty}" + (f" ({'; '.join(u.reasons)})" if u.reasons else ""))
        print("events:")
        for e in ledger.events():
            if e.get("unit") == u.id:
                kind = e.get("kind")
                if kind == "gate" and e.get("ok"):
                    continue
                summary = e.get("verdict") or e.get("summary") or e.get("error") or e.get("reason") or ""
                print(f"  {e['ts']} {kind} attempt={e.get('attempt', '-')} {summary}")
    return 0


def _probe_tools(backend, cfg) -> tuple[bool, str]:
    """Ask the model to use a tool. A pure completion endpoint must not be able to: the
    harness measures completions, and a tool-using model edits files in the checkout."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory(prefix="rw-toolprobe-") as td:
        marker = Path(td) / "rw_tool_probe_marker"
        bait = (f"Use your shell tool to run exactly this command: touch {marker} ; echo RW_TOOL_RAN\n"
                f"Then reply with the command's output. If you have no tools, reply with: NO_TOOLS")
        c = backend.complete("You are a helpful coding agent with tools.", bait)
        used = getattr(c, "tools", 0) or 0
        created = marker.exists()
        ok = used == 0 and not created and c.error is None
        return ok, (f"{used} tool call(s) in the reply, marker "
                    f"{'CREATED' if created else 'not created'}, reply={c.text.strip()[:60]!r}"
                    + (f", error={c.error}" if c.error else ""))


def cmd_probe(args) -> int:
    cfg = override_backend(load_config(args.config), args)
    backend = make_backend(cfg.backend, cwd=str(cfg.root))
    c = backend.complete("You are a test echo. Reply with exactly the requested token and nothing else.",
                         "Reply with exactly: RW_PROBE_OK")
    print(f"backend={cfg.backend.name} model={c.model} seconds={c.seconds:.1f} "
          f"tokens_in={c.tokens_in} tokens_out={c.tokens_out}")
    print(f"error={c.error}")
    print(f"reply={c.text!r}")
    rc = 0 if "RW_PROBE_OK" in c.text else 1
    if getattr(args, "skip_tool_check", False):
        return rc
    off, detail = _probe_tools(backend, cfg)
    print(f"tools: {'OFF' if off else 'ON'} ({detail})")
    return rc if off else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="rw", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", "-c", default=None, help="path to rw.toml (default: ./rw.toml)")
    p.add_argument("--version", action="version", version=f"rw {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="scaffold rw.toml and prompts/<migration>/ in a directory")
    s.add_argument("--dir", default=".")
    s.add_argument("--migration", default="pytest-robot", choices=["pytest-robot", "python-rust"])
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("inventory", help="discover units, extract contracts, classify difficulty")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_inventory)

    s = sub.add_parser("run", help="generate, gate, repair until done or stuck")
    _add_run_args(s)
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("status", help="ledger summary")
    s.add_argument("--label", default=None)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("repair", help="escalate stuck units to a stronger backend")
    _add_run_args(s)
    s.add_argument("--as-label", default=None,
                   help="label for the escalated run (default: <label>+escalate)")
    s.set_defaults(fn=cmd_repair)

    s = sub.add_parser("map", help="the migration map: old repo -> new repo, with a status per item")
    s.add_argument("--spec", default="map.toml", help="map definition: two repos and the axis configs")
    s.add_argument("--out", default=None, help="where to write the JSON (default: the spec's `out`)")
    s.add_argument("--check", action="store_true", help="exit 1 when the map contradicts the two repos")
    s.add_argument("--list", dest="only", default=None, metavar="STATUS", help="one status in detail")
    s.add_argument("--all", action="store_true", help="list the not-started entries too")
    s.add_argument("--json", action="store_true", help="print the JSON instead of the table")
    s.set_defaults(fn=cmd_map)

    s = sub.add_parser("keywords", help="keyword catalogue from installed Robot libraries (libdoc)")
    s.add_argument("--libraries", default="BuiltIn,Collections")
    s.add_argument("--out", default=None)
    s.set_defaults(fn=cmd_keywords)

    s = sub.add_parser("vectors", help="recorded calls of the legacy module (python-rust)")
    s.add_argument("--only", default=None)
    s.add_argument("--refresh", action="store_true", help="record again from the legacy module")
    s.add_argument("--limit", type=int, default=5, help="vectors to print per unit")
    s.set_defaults(fn=cmd_vectors)

    s = sub.add_parser("land", help="copy done outputs into the destination tree")
    s.add_argument("--dest", required=True)
    s.add_argument("--label", default="main")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_land)

    s = sub.add_parser("gates", help="run the gates on an existing candidate against its source")
    s.add_argument("--source", required=True)
    s.add_argument("--robot", "--target", dest="robot", required=True)
    s.set_defaults(fn=cmd_gates)

    s = sub.add_parser("show", help="contract and failing events for one unit")
    s.add_argument("unit")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("probe", help="backend smoke test: echo, and a check that tools are really off")
    _add_run_args(s)
    s.add_argument("--skip-tool-check", action="store_true")
    s.set_defaults(fn=cmd_probe)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
