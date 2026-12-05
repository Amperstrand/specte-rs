"""Spike 004 runner: the repair loop of spike 003 with one sentence added to the repair
template ("fix the whole class of mistakes, not only the reported line").

    .venv/bin/python spikes/004-class-of-error/run.py

Starts from the same artifact as 003 (the offline `done` suite of `test_with_rpc.py`),
runs only the behavioural gate through dogfood/simrig.py, and feeds the failures back
through the harness's own repair prompt (./prompts/repair.md) and the cheap backend.
Nothing is written into the ledger or the checkout."""
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/rewrite")
from rewrite.cli import backend_for  # noqa: E402
from rewrite.config import load_config  # noqa: E402
from rewrite.extract import extract_robot  # noqa: E402
from rewrite.gates import RunGate  # noqa: E402
from rewrite.pipeline import build_repair, discover, format_feedback, load_template  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "attempts"
OUT.mkdir(exist_ok=True)
MAX_REPAIRS = 3

cfg = load_config("/root/rewrite/dogfood/specter-tests.toml")
cfg.template_dir = HERE / "prompts"
backend, _ = backend_for(cfg)
unit, = [u for u in discover(cfg)[0] if u.rel.endswith("test_with_rpc.py")]
cfg.current_source_path = str(unit.path)
sys_tpl, _ = load_template(cfg, cfg.system_template)
rep_tpl, _ = load_template(cfg, cfg.repair_template)
assert "class of mistakes" in rep_tpl, "the spike's repair template is not the one in use"

candidate = Path("/root/rewrite/dogfood/specter-tests/.rewrite/out/test/integration/tests/"
                 "test_with_rpc.robot").read_text(encoding="utf-8")
for attempt in range(MAX_REPAIRS + 1):
    t0 = time.time()
    r = RunGate().run(unit.contract, candidate, cfg)
    print(f"attempt {attempt}: run gate ok={r.ok} | {r.summary} | {len(r.violations)} failure(s) "
          f"| rig {time.time() - t0:.0f}s", flush=True)
    for v in r.violations[:3]:
        print("   -", v[:220], flush=True)
    (OUT / f"test_with_rpc.attempt{attempt}.robot").write_text(candidate, encoding="utf-8")
    if r.ok or attempt == MAX_REPAIRS:
        break
    system, user = build_repair(cfg, unit, candidate, format_feedback([r]), sys_tpl, rep_tpl)
    comp = backend.complete(system, user)
    print(f"   repair call: {comp.seconds:.0f}s tokens_in={comp.tokens_in} tokens_out={comp.tokens_out} "
          f"tools={comp.tools} model={comp.model} error={comp.error}", flush=True)
    (OUT / f"test_with_rpc.repair{attempt}.reply.txt").write_text(comp.text, encoding="utf-8")
    clean, why = extract_robot(comp.text)
    if clean is None:
        print("   extract failed:", why, flush=True)
        break
    candidate = clean
print("spike finished", flush=True)
