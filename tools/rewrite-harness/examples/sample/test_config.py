import pytest

from utils import load_config


@pytest.mark.smoke
def test_defaults():
    cfg = load_config("")
    assert cfg["retries"] == 3
    assert cfg["name"] == "default"


@pytest.mark.skip(reason="requires network")
def test_remote():
    assert load_config("http://example.invalid")["name"] == "remote"
