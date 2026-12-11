"""Shared setup for experiments that use the research tap (QR capture, event_send press mode)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("SPECTER_TRACE_DEBUG", "")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import h  # noqa: E402
from specter_harness import legacy_sim as ls  # noqa: E402

TAP = Path(os.environ.get("RESEARCH_OUT", "/tmp/opencode/specte-research/out")) / "legacy_sim" / "trace_sim_rq.py"


def use_research_tap(**env):
    """Point the harness at the generated research launcher. Call before creating a session."""
    import subprocess
    TAP.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "make_research_tap.py"),
                    str(h.WT), str(TAP)],
                   check=True, stdout=subprocess.DEVNULL)
    ls.TRACE_SIM = TAP
    os.environ.update(env)
