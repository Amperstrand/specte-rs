import pytest

from calc import add, divide


@pytest.mark.smoke
def test_add_two_numbers():
    assert add(2, 3) == 5


def test_divide_by_zero():
    with pytest.raises(ValueError, match="zero"):
        divide(1, 0)


@pytest.mark.skip(reason="not implemented yet")
def test_subtract():
    assert add(2, -3) == -1
