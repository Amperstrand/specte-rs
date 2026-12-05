import pytest

from utils import moving_average


class TestMovingAverage:
    @pytest.fixture
    def series(self):
        return [1, 2, 3, 4]

    def test_window_two(self, series):
        assert moving_average(series, 2) == [1.5, 2.5, 3.5]

    @pytest.mark.slow
    def test_window_larger_than_series(self, series):
        with pytest.raises(ValueError):
            moving_average(series, 10)
