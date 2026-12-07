#!/usr/bin/env python3
"""Dependency graphs of Cargo projects side by side, read with `cargo metadata --locked` and `cargo tree`.

  python3 tools/research/dep_compare.py \\
      --project specte=rust;root=specte-wallet;no-default \\
      --project vls-stm32=/tmp/ref/vls/vls-signer-stm32;root=vls-signer-stm32 \\
      --target thumbv7em-none-eabihf --json out.json --out dependencies.md

Nothing is built. Per project the script reads the locked graph of the workspace (every package
with version, source kind and license, and the crates that are in the graph with more than one
version). A project that names `root=PACKAGE` adds the graph of that one crate for `--target`:
the packages it links there and the features each carries (`cargo tree --target` still lists the
build dependencies; they compile for the host). Feature sets are what cargo unifies for the build,
so a feature that one dependent turns on is on for every user of that crate.

A project is `NAME=DIRECTORY` followed by `;key=value` pairs: `root` (one package of the
workspace), `features=a,b`, and the flags `no-default` and `all-features`. `cargo` runs in the
directory as the environment gives it (`RUSTUP_TOOLCHAIN` overrides a rust-toolchain file, which
keeps a pinned project from installing a toolchain).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

WATCH = (
    "bitcoin bitcoin_hashes bitcoin-units bitcoin-io bitcoin-internals bitcoin-consensus-encoding "
    "secp256k1 secp256k1-sys miniscript bip39 base58ck bech32 hex-conservative zeroize "
    "bdk_wallet bdk_chain lightning lightning-invoice hashbrown serde serde_json "
    "unicode-normalization tinyvec arrayvec rand rand_core getrandom"
).split()

# The crates of the stack that carry a `std` feature: on a no_std target it must be off.
STD_CRATES = ("bitcoin", "secp256k1", "bitcoin_hashes", "miniscript", "bip39", "bech32",
              "hex-conservative", "base58ck", "bitcoin-io")

PACKAGE_LINE = re.compile(r"^(\S+) v(\S+?)(?: \((.*)\))?$")
FEATURE_LINE = re.compile(r'^(\S+) feature "([^"]+)"$')


def cargo(args: list[str], directory: Path) -> str:
    run = subprocess.run(["cargo", *args], cwd=directory, capture_output=True, text=True)
    if run.returncode != 0:
        tail = "\n".join(run.stderr.strip().splitlines()[-8:])
        raise SystemExit(f"cargo {' '.join(args)} failed in {directory} (exit {run.returncode}):\n{tail}")
    return run.stdout


def source_kind(source: str | None) -> str:
    if source is None:
        return "path"
    return source.split("+", 1)[0]


def graph(directory: Path) -> dict:
    meta = json.loads(cargo(["metadata", "--locked", "--format-version", "1", "--all-features"], directory))
    packages = {p["id"]: p for p in meta["packages"]}
    versions = defaultdict(set)
    sources = Counter()
    watched = defaultdict(list)
    features_of = {n["id"]: n["features"] for n in meta["resolve"]["nodes"]}
    for pid, p in packages.items():
        if pid not in features_of:
            continue
        versions[p["name"]].add(p["version"])
        sources[source_kind(p["source"])] += 1
        if p["name"] in WATCH:
            watched[p["name"]].append({
                "version": p["version"],
                "source": source_kind(p["source"]),
                "license": p.get("license"),
                "features": sorted(features_of[pid]),
            })
    duplicates = {n: sorted(v) for n, v in versions.items() if len(v) > 1}
    members = [packages[m] for m in meta["workspace_members"]]
    return {
        "directory": str(directory),
        "members": sorted(p["name"] for p in members),
        "packages": len(features_of),
        "sources": dict(sorted(sources.items())),
        "duplicate_crates": len(duplicates),
        "duplicates": dict(sorted(duplicates.items())),
        "watched": {n: sorted(w, key=lambda w: w["version"]) for n, w in sorted(watched.items())},
    }


def tree_lines(args: list[str], directory: Path) -> list[str]:
    return cargo(["tree", "--locked", "--prefix", "none", *args], directory).splitlines()


def target_graph(directory: Path, root: str, target: str, features: list[str], no_default: bool,
                 all_features: bool) -> dict:
    common = ["--target", target, "-p", root]
    common += ["--features", ",".join(features)] if features else []
    common += ["--no-default-features"] if no_default else []
    common += ["--all-features"] if all_features else []
    linked = set()
    for line in tree_lines([*common, "-e", "normal,build", "--format", "{p}"], directory):
        m = PACKAGE_LINE.match(line.strip())
        if m:
            linked.add((m.group(1), m.group(2)))
    enabled = defaultdict(set)
    for line in tree_lines([*common, "-e", "features", "--format", "{p}"], directory):
        m = FEATURE_LINE.match(line.strip())
        if m:
            enabled[m.group(1)].add(m.group(2))
    # A crate of the graph without a single feature is in the result with an empty list;
    # a crate outside the graph is absent.
    features = {n: sorted(enabled.get(n, ())) for n in WATCH if any(linked_name == n for linked_name, _ in linked)}
    return {
        "root": root,
        "packages": len(linked),
        "features": features,
        "std_on": sorted(n for n in STD_CRATES if "std" in enabled.get(n, ())),
    }


def version_key(version: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", version)[:4]]


def analyse(project: str, target: str | None) -> dict:
    name, _, rest = project.partition("=")
    fields = [f for f in rest.split(";") if f]
    directory = Path(fields[0]).resolve()
    options = defaultdict(list)
    flags = set()
    for field in fields[1:]:
        key, equals, value = field.partition("=")
        if equals:
            options[key] = value.split(",")
        else:
            flags.add(key)
    result = graph(directory)
    if target and "root" in options:
        result["target"] = target_graph(
            directory, options["root"][0], target, options.get("features", []), "no-default" in flags,
            "all-features" in flags)
    return name, result


def cell(entry: dict, detail: bool) -> str:
    text = f"{entry['version']}"
    if detail:
        features = entry["features"]
        text += f" ({len(features)}: {', '.join(features)})" if features else " (none)"
    return text


def cell_versions(entries: list[dict], detail: bool) -> str:
    return "<br>".join(cell(e, detail) for e in entries) if entries else "-"


def render(report: dict) -> str:
    names = list(report["projects"])
    out = [f"# Dependency graphs, {report['target'] or 'workspace locks'}", ""]
    out += ["Generated by `tools/research/dep_compare.py` from the locked graphs "
            f"(`cargo metadata --locked`, `cargo tree --locked`); {report['generated']}. "
            "Nothing was built. `-` = the crate is not in the graph.", ""]
    out += ["## Size of the graphs", "",
            "| project | workspace members | packages in the locked graph | crates in more than one version | sources |"
            + (f" packages {report['target']} links for the root crate | `std` on, in the target graph |" if report["target"] else ""),
            "|---|---:|---:|---:|---|" + ("---:|---|" if report["target"] else "")]
    for name, g in report["projects"].items():
        row = [name, str(len(g["members"])), str(g["packages"]), str(g["duplicate_crates"]),
               ", ".join(f"{k} {v}" for k, v in g["sources"].items())]
        if "target" in g:
            row += [f"{g['target']['packages']} (`{g['target']['root']}`)",
                    ", ".join(g["target"]["std_on"]) or "none of the watched"]
        elif report["target"]:
            row += ["-", "-"]
        out.append("| " + " | ".join(row) + " |")
    out += ["", "## The Bitcoin stack in the locked graphs (workspace features, all targets)", "",
            "| crate | " + " | ".join(report["projects"]) + " |", "|---|" + "---|" * len(report["projects"])]
    for crate in WATCH:
        row = [crate]
        any_present = False
        for g in report["projects"].values():
            entries = g["watched"].get(crate, [])
            any_present |= bool(entries)
            row.append(cell_versions(entries, detail=True))
        if any_present:
            out.append("| " + " | ".join(row) + " |")
    out += ["", "## The stack in the target graphs (features after unification for `--target`)", ""]
    if not report["target"]:
        out += ["No `--target` was given.", ""]
    else:
        out += ["| crate | " + " | ".join(report["projects"]) + " |", "|---|" + "---|" * len(report["projects"])]
        for crate in WATCH:
            row = [crate]
            any_present = False
            for g in report["projects"].values():
                features = g.get("target", {}).get("features", {}).get(crate)
                any_present |= features is not None
                row.append("-" if features is None else (", ".join(features) or "none"))
            if any_present:
                out.append("| " + " | ".join(row) + " |")
        out += [""]
    out += ["## Crates with more than one version in the locked graphs", "",
            "| project | count | crates |", "|---|---:|---|"]
    for name, g in report["projects"].items():
        listed = ", ".join(f"{k} {'/'.join(v)}" for k, v in g["duplicates"].items())
        out.append(f"| {name} | {g['duplicate_crates']} | {listed or '-'} |")
    out += ["", "## Licenses of the stack (per project, the crates it uses)", "",
            "| project | licenses |", "|---|---|"]
    for name, g in report["projects"].items():
        licenses = Counter()
        for entries in g["watched"].values():
            for e in entries:
                licenses[e["license"] or "(none declared)"] += 1
        out.append(f"| {name} | " + ", ".join(f"{k} ({v})" for k, v in sorted(licenses.items())) + " |")
    out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", action="append", required=True,
                    help="NAME=DIRECTORY[;root=PACKAGE][;features=a,b][;no-default][;all-features]")
    ap.add_argument("--target", help="a target triple; adds the graph of each root crate for that target")
    ap.add_argument("--out", help="Markdown report (stdout when absent)")
    ap.add_argument("--json", help="the full result, machine-readable")
    args = ap.parse_args()
    projects = {}
    for project in args.project:
        name, result = analyse(project, args.target)
        projects[name] = result
    report = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "toolchain": os.environ.get("RUSTUP_TOOLCHAIN", "rust-toolchain file or default"),
        "cargo": subprocess.run(["cargo", "--version"], capture_output=True, text=True).stdout.strip(),
        "target": args.target,
        "watch": WATCH,
        "projects": projects,
    }
    text = render(report)
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
