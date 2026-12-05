"""Shared fixtures: a Config pointed at the examples with a mock backend."""

from pathlib import Path

import pytest

from rewrite.config import BackendConfig, Config

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "examples" / "golden"


@pytest.fixture
def cfg(tmp_path):
    c = Config(root=ROOT, state_dir=tmp_path / ".rewrite",
               include=["examples/golden/test_*.py"], backend=BackendConfig(name="mock"))
    c.golden = [str(GOLDEN / "test_calc.py"), str(GOLDEN / "test_calc.robot")]
    c.robot_pythonpath = [str(GOLDEN)]
    return c
