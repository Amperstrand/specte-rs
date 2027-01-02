#!/usr/bin/env python
"""The cross-wallet toolkit, in one command (docs/wallets.md).

    run.py inventory  [--wallet W | --all] [--upstream-root DIR] [--write] [--check]
    run.py check      [--pins]        the cards, the catalogues and the evidence, validated
    run.py coverage   [--wallet W | --all] [--write] [--check]
    run.py explore    --wallet W [--tap spec|process|recording] [--setup NAME] [--steps N] [--sessions N]
                     [--walks N] [--seed N] [--out DIR] [--binary PATH] [--network NET]
                     [--recordings DIR]   (the recording tap: what tools/krux/all.py wrote there)
    run.py report     [--out FILE] [--date-stamped]

``inventory --write`` writes ``spec/catalogue/<wallet>.json`` from the upstream at its pin;
``--check`` builds it again and says what moved. ``coverage --write`` writes the evidence
``spec/catalogue/evidence/<wallet>.json``. ``explore`` runs the engine on a tap and writes its
graph, its journeys, its hypotheses and its walks under ``build/wallets/<wallet>/`` (never
committed). ``report`` writes the comparative report.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalogue  # noqa: E402
import evidence  # noqa: E402
import engine  # noqa: E402
import inventory  # noqa: E402
import report  # noqa: E402
import taps  # noqa: E402

WALLETS = ("specter-diy", "seedsigner", "krux")
BUILD = catalogue.ROOT / "build" / "wallets"


def _wallets(args) -> list[str]:
    return list(WALLETS) if args.all or not getattr(args, "wallet", None) else [args.wallet]


def cmd_inventory(args) -> int:
    cards = catalogue.load_cards()
    rc = 0
    for wallet in _wallets(args):
        try:
            root = inventory.upstream_root(wallet, args.upstream_root)
        except inventory.UpstreamMissing as e:
            print(e)
            rc = 1
            continue
        if args.check:
            ok, lines = inventory.check(wallet, root, cards)
            for line in lines:
                print(line)
            print(f"{wallet}: {'the catalogue is what the tree gives' if ok else str(len(lines)) + ' differences'}")
            rc |= 0 if ok else 1
        else:
            t = time.time()
            cat = inventory.build(wallet, root, cards)
            problems = catalogue.validate(cat, cards)
            if problems:
                for p in problems[:20]:
                    print(p)
                print(f"{wallet}: the catalogue does not validate ({len(problems)} problems); nothing written")
                rc = 1
                continue
            if args.write:
                path = inventory.write(cat)
                print(f"{wallet}: wrote {path.relative_to(catalogue.ROOT)} ({path.stat().st_size} bytes) in {time.time() - t:.1f}s: "
                      + ", ".join(f"{k} {v}" for k, v in cat["counts"].items()))
            else:
                print(f"{wallet}: {cat['upstream']['tree_digest']} " + ", ".join(f"{k} {v}" for k, v in cat["counts"].items())
                      + " (--write to write it)")
    return rc


def cmd_check(args) -> int:
    cards = catalogue.load_cards()
    bad = catalogue.check_pins(cards) if args.pins else []
    for wallet in cards["wallets"]:
        p = catalogue.catalogue_path(wallet)
        if not p.exists():
            bad.append(f"{wallet}: no catalogue at {p.relative_to(catalogue.ROOT)}")
            continue
        bad += catalogue.validate(json.loads(p.read_text(encoding="utf-8")), cards)
        e = evidence.path_of(wallet)
        if e.exists():
            bad += validate_evidence(json.loads(e.read_text(encoding="utf-8")), cards)
        else:
            bad.append(f"{wallet}: no evidence at {e.relative_to(catalogue.ROOT)} (run: run.py coverage --write --wallet {wallet})")
    for line in bad:
        print(line)
    print("catalogues and evidence: " + ("OK" if not bad else f"{len(bad)} problems"))
    return 0 if not bad else 1


def validate_evidence(ev: dict, cards: dict) -> list[str]:
    out = []
    if ev.get("schema") != catalogue.SCHEMA or ev.get("kind") != "evidence":
        out.append(f"evidence {ev.get('wallet')}: schema/kind is {ev.get('schema')!r}/{ev.get('kind')!r}")
    if ev.get("wallet") not in cards["wallets"]:
        out.append(f"evidence: unknown wallet {ev.get('wallet')}")
    else:
        card = cards["wallets"][ev["wallet"]]
        if ev.get("upstream", {}).get("commit") != card["commit"]:
            out.append(f"evidence {ev['wallet']}: names the pin {ev.get('upstream', {}).get('commit')}, the card {card['commit']}")
    cat_path = catalogue.catalogue_path(ev.get("wallet", ""))
    if cat_path.exists():
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        for rid, rec in ev.get("reach", {}).items():
            if not any(r.get("id") == rid for name in catalogue.PREFIX for r in cat.get(name, []) if isinstance(r, dict)):
                out.append(f"evidence {ev['wallet']}: reaches {rid}, which the catalogue does not have")
            if rec.get("verdict") not in ("exercised", "named", "unreached"):
                out.append(f"evidence {ev['wallet']}: {rid} has the verdict {rec.get('verdict')!r}")
    return out


def cmd_coverage(args) -> int:
    rc = 0
    for wallet in _wallets(args):
        try:
            if args.check:
                path = evidence.path_of(wallet)
                if not path.exists():
                    print(f"{wallet}: no evidence at {path.relative_to(catalogue.ROOT)}")
                    rc = 1
                    continue
                filed = json.loads(path.read_text(encoding="utf-8"))
                fresh = evidence.Evidence(wallet).build()
                if json.dumps(filed, sort_keys=True) != json.dumps(fresh, sort_keys=True):
                    print(f"{wallet}: the evidence is not what the tree gives (run: run.py coverage --write --wallet {wallet})")
                    rc = 1
                else:
                    print(f"{wallet}: the evidence is what the tree gives")
            else:
                data = evidence.Evidence(wallet).build()
                if args.write:
                    path = evidence.write(wallet)
                    print(f"{wallet}: wrote {path.relative_to(catalogue.ROOT)}: " + ", ".join(
                        f"{k} {v['exercised']}/{v['named']}/{v['unreached']} of {v['total']}" for k, v in data["summary"].items() if k in ("views", "controls", "capabilities")))
                else:
                    print(f"{wallet}: " + ", ".join(f"{k} {v['exercised']}/{v['named']}/{v['unreached']} of {v['total']}"
                                                   for k, v in data["summary"].items() if k in ("views", "controls", "capabilities")) + " (--write to write it)")
        except SystemExit as e:
            print(e)
            rc = 1
    return rc


def _tap(args, card):
    if args.tap == "spec":
        return taps.SpecTap(card)
    if args.tap == "process":
        return taps.ProcessTap(taps.loopback_command(args.wallet, args.binary, args.network), card)
    if args.tap == "recording":
        traces = taps.traces_for(args.wallet, card, recordings=Path(args.recordings) if args.recordings else None)
        return traces
    raise SystemExit(f"unknown tap {args.tap}")


def _live(args, card, tap) -> tuple[engine.Graph, engine.Explorer, dict]:
    """The crawl and the walks on a live tap (the spec model or the loopback)."""
    ex = engine.Explorer(tap, card, engine.Budget(steps=args.steps, sessions=args.sessions))
    extra: dict = {}
    if args.tap == "spec" and not args.setup:
        # every setup of the committed stories is a seed: the spec model boots into each
        graphs, per_setup = [], {}
        floor = min(40, max(1, args.steps))
        one = engine.Budget(steps=max(args.steps // max(1, len(card.state_setups)), floor), sessions=args.sessions)
        for name in card.state_setups:
            ex.budget = one
            g = ex.explore(name)
            graphs.append(g)
            per_setup[name] = g.summary()
        g = engine.merge_graphs(graphs, args.wallet)
        extra["setups"] = {name: {"state": t["state"], "vars": t["vars"], "stories": len(t["stories"]),
                                  "nodes": per_setup[name]["nodes"], "edges": per_setup[name]["edges"]}
                           for name, t in card.setup_table.items()}
    else:
        g = ex.explore(args.setup)
    if args.walks:
        extra["walks"] = [j.show() for j in ex.walks(args.setup, count=args.walks, seed=args.seed)]
    return g, ex, extra


def cmd_explore(args) -> int:
    card = taps.card_for(args.wallet)
    out = Path(args.out) if args.out else BUILD / args.wallet / args.tap
    out.mkdir(parents=True, exist_ok=True)
    result = {"wallet": args.wallet, "tap": args.tap, "setup": args.setup, "catalogue": catalogue.catalogue_path(args.wallet).name}
    try:
        if args.tap == "recording":
            traces = _tap(args, card)
            graphs = [engine.graph_from_trace(card, t.name, t.steps, t.setup, t.boot_obs, t.origin) for t in traces
                      if any(o is not None for _, o in t.steps)]
            g = engine.merge_graphs(graphs, args.wallet)
            ex = engine.Explorer(traces[0] if traces else engine.Tap(), card)
            result["traces"] = len(traces)
            result["steps_all"] = sum(len(t.steps) for t in traces)
            result["with_observations"] = len(graphs)
        else:
            tap = _tap(args, card)
            try:
                g, ex, extra = _live(args, card, tap)
            finally:
                tap.close()   # the loopback ends with the run, on every exit
            result.update(extra)
    except engine.TapError as e:
        raise SystemExit(f"explore: {e}") from None
    result["graph"] = g.summary()
    result["error_paths"] = [j.show() for j in ex.error_journeys(g)][:50]
    hyps = ex.hypotheses(g)
    result["hypotheses"] = {"counts": {v: sum(1 for h in hyps if h["verdict"] == v) for v in sorted({h["verdict"] for h in hyps})},
                            "unreached_views": [h["view"] for h in hyps if h["verdict"] == "view-unreached"][:200],
                            "absent": [h for h in hyps if h["verdict"] == "absent"][:200]}
    (out / "graph.json").write_text(json.dumps({
        "summary": g.summary(),
        "nodes": [{"key": k, "order": n.order, "views": n.views, "screen": n.obs.screen, "title": n.obs.title, "note": n.obs.note,
                   "controls": n.obs.controls()} for k, n in g.nodes.items()],
        "edges": [{"from": e.frm, "action": str(e.action), "do": e.action.do, "to": e.to, "error": e.error, "session": e.session}
                  for e in g.edges.values()],
    }, indent=1, ensure_ascii=False), encoding="utf-8")
    journeys = ex.journeys(g)
    (out / "journeys.json").write_text(json.dumps([{"kind": j.kind, "reaches": j.reaches, "steps": j.steps()} for j in journeys], indent=1, ensure_ascii=False),
                                       encoding="utf-8")
    story_of = {"seedsigner": engine.to_seedsigner_story, "krux": lambda n, j: engine.to_krux_story(n, j)}[args.wallet] if args.wallet != "specter-diy" else None
    if story_of:
        (out / "stories.json").write_text(json.dumps([story_of(f"gen.{i:03d}", j) for i, j in enumerate(journeys) if j.kind == "walk"],
                                                     indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("hypotheses", "error_paths", "walks", "setups")}, ensure_ascii=False))
    if "setups" in result:
        print("setups:", len(result["setups"]), "distinct initializations of the committed stories")
    print("hypotheses:", result["hypotheses"]["counts"])
    print(f"wrote {out}")
    return 0


def cmd_report(args) -> int:
    text = report.build(at=args.at)
    path = Path(args.out) if args.out else BUILD / "report.md"
    report.write(path, text)
    print(f"wrote {path}")
    if args.date_stamped:
        import datetime
        stamped = catalogue.ROOT / "docs" / "research" / "experiments" / f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d}-wallet-behavior-catalogue.md"
        report.write(stamped, text)
        print(f"wrote {stamped}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="run.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inventory")
    p.add_argument("--wallet", choices=WALLETS)
    p.add_argument("--all", action="store_true")
    p.add_argument("--upstream-root")
    p.add_argument("--write", action="store_true")
    p.add_argument("--check", action="store_true")
    p.set_defaults(fn=cmd_inventory)
    p = sub.add_parser("check")
    p.add_argument("--pins", action="store_true", help="also read every place in the tree that names a pin")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("coverage")
    p.add_argument("--wallet", choices=WALLETS)
    p.add_argument("--all", action="store_true")
    p.add_argument("--write", action="store_true")
    p.add_argument("--check", action="store_true")
    p.set_defaults(fn=cmd_coverage)
    p = sub.add_parser("explore")
    p.add_argument("--wallet", choices=WALLETS, required=True)
    p.add_argument("--tap", choices=("spec", "process", "recording"), default="recording")
    p.add_argument("--setup")
    p.add_argument("--steps", type=int, default=300)
    p.add_argument("--sessions", type=int, default=3)
    p.add_argument("--walks", type=int, default=0)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out")
    p.add_argument("--binary", help="the loopback example built with the wallet's feature (else SPECTE_LOOPBACK)")
    p.add_argument("--network", default="regtest")
    p.add_argument("--recordings", help="a directory of recordings (what tools/krux/all.py writes)")
    p.set_defaults(fn=cmd_explore)
    p = sub.add_parser("report")
    p.add_argument("--out")
    p.add_argument("--date-stamped", action="store_true", help="also write the dated copy under docs/research/experiments/")
    p.add_argument("--at", default="HEAD", help="the commit the page names (default: HEAD)")
    p.set_defaults(fn=cmd_report)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
