#!/usr/bin/env python3
"""Spike 002b runner: the real harness loop and gates, with only two spike substitutions:
a thin keyword library over the simulator, and the prompt rule that points the model at it.

    .venv/bin/python spikes/002b-keyword-library/run.py <label> <test file stem> [more stems]

The templates come from ./prompts (the package templates with rule 5 replaced), the
keyword catalogue from ./keywords.txt (BuiltIn + Collections + SpecterSim).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, "/root/rewrite")

from rewrite import pytest_robot  # noqa: E402
from rewrite.cli import _ledger, backend_for  # noqa: E402
from rewrite.config import load_config  # noqa: E402
from rewrite.pipeline import discover, run_units, write_inventory  # noqa: E402

OLD = "call these through `Library    util.controller`; never re-implement them as Robot keywords"
NEW = ("drive it ONLY through the keyword library `SpecterSim` listed in the catalogue "
       "(`Library    SpecterSim`); never import it and never call it through `Evaluate`")

_original = pytest_robot.PytestRobotMigration.describe


def describe(self, unit):
    return _original(self, unit).replace(OLD, NEW)


pytest_robot.PytestRobotMigration.describe = describe


def main() -> int:
    label, stems = sys.argv[1], sys.argv[2:]
    cfg = load_config("/root/rewrite/dogfood/specter-tests.toml")
    cfg.template_dir = HERE / "prompts"
    cfg.keywords_file = str(HERE / "keywords.txt")
    cfg.robot_pythonpath = cfg.robot_pythonpath + [str(HERE / "lib")]
    ledger = _ledger(cfg)
    units, skipped = discover(cfg)
    write_inventory(cfg, units, skipped, ledger)
    units = [u for u in units if Path(u.rel).stem in stems]
    print(f"spike 002b: {len(units)} unit(s), templates={cfg.resolved_template_dir()}, "
          f"keywords={cfg.keywords_file}, label={label}", flush=True)
    backend, _ = backend_for(cfg)
    results = run_units(units, cfg, backend, ledger, label, jobs=1)
    return 0 if results and all(r["verdict"] == "done" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
