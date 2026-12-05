import pytest

from utils import count_vowels, normalize


def test_normalize_lowercases_and_strips():
    assert normalize("  Hello World ") == "hello world"


@pytest.mark.fast
def test_count_vowels_ignores_case():
    assert count_vowels("AEIOU") == 5
    assert count_vowels("xyz") == 0


def test_normalize_empty():
    with pytest.raises(ValueError, match="empty"):
        normalize("")
