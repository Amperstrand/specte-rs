import os, sys
sys.path.insert(0, "python")
from robot import run_cli
tgt = os.environ["RT"]
out = "/tmp/opencode/specte-research/out/f-nightly-" + tgt
rc = run_cli(["--pythonpath", "python", "--log", "NONE", "--report", "NONE", "--outputdir", out,
              "--variable", "SPECTER_TARGET:" + tgt, "tests/robot/nightly"])
raise SystemExit(rc if isinstance(rc, int) else 0)
