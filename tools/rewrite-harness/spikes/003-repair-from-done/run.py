"""Spike: does a `done` verdict predict behaviour on the firmware simulator, and does the
repair loop converge when the real run output is the feedback?  Throwaway.

Runs only the behavioural gate (dryrun + contract already passed for this unit) against
dogfood/simrig.py, and feeds its per-test failures back through the harness's own repair
prompt and backend. Nothing is written into the ledger or the checkout."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/rewrite")
from rewrite.cli import backend_for  # noqa: E402
from rewrite.config import load_config  # noqa: E402
from rewrite.extract import extract_robot  # noqa: E402
from rewrite.gates import RunGate  # noqa: E402
from rewrite.pipeline import build_repair, discover, format_feedback, load_template  # noqa: E402

RIG = Path.home() / ".cache/rewrite-harness/specter-sim"
EMBIT = "/root/src/specter-diy/f469-disco/libs/common/embit/src"
PY, ROBOT = "/root/rewrite/.venv/bin/python", "/root/rewrite/.venv/bin/robot"
SIMRIG = "/root/rewrite/dogfood/simrig.py"
OUT = Path("/root/.hermes/cache/scratch/rw-spike-attempts")
OUT.mkdir(exist_ok=True)
MAX_REPAIRS = int(os.environ.get("SPIKE_MAX", "3"))
TAG = os.environ.get("SPIKE_TAG", "test_with_rpc")

cfg = load_config("/root/rewrite/dogfood/specter-tests.toml")
cfg.run_cmd = [PY, SIMRIG, "run", "--core", "--timeout", "240", "--",
               ROBOT, "--log", "NONE", "--report", "NONE", "{file}"]
cfg.source_run_cmd = None  # the legacy baseline is known from this spike: 13 passed
cfg.robot_pythonpath = [str(RIG / "test/integration"), EMBIT]
cfg.run_timeout = 300
unit, = [u for u in discover(cfg)[0] if u.rel.endswith("test_with_rpc.py")]
cfg.current_source_path = str(unit.path)
backend, _ = backend_for(cfg)
sys_tpl, _ = load_template(cfg, cfg.system_template)
rep_tpl, _ = load_template(cfg, cfg.repair_template)

start = os.environ.get("SPIKE_START", "/root/rewrite/dogfood/specter-tests/.rewrite/out/test/integration/"
                                 "tests/test_with_rpc.robot")
candidate = Path(start).read_text(encoding="utf-8")
for attempt in range(MAX_REPAIRS + 1):
    t0 = time.time()
    r = RunGate().run(unit.contract, candidate, cfg)
    print(f"attempt {attempt}: run gate ok={r.ok} | {r.summary} | {len(r.violations)} failure(s) "
          f"| rig {time.time() - t0:.0f}s", flush=True)
    for v in r.violations[:3]:
        print("   -", v[:220], flush=True)
    for w in r.warnings[:3]:
        print("   (w)", w[:220], flush=True)
    (OUT / f"{TAG}.attempt{attempt}.robot").write_text(candidate, encoding="utf-8")
    if r.ok or attempt == MAX_REPAIRS:
        break
    system, user = build_repair(cfg, unit, candidate, format_feedback([r]), sys_tpl, rep_tpl)
    comp = backend.complete(system, user)
    print(f"   repair call: {comp.seconds:.0f}s tokens_in={comp.tokens_in} tokens_out={comp.tokens_out} "
          f"tools={comp.tools} error={comp.error}", flush=True)
    (OUT / f"{TAG}.repair{attempt}.reply.txt").write_text(comp.text, encoding="utf-8")
    clean, why = extract_robot(comp.text)
    if clean is None:
        print("   extract failed:", why, flush=True)
        break
    candidate = clean
print("spike finished", flush=True)
