"""Check the most important rules of the tool. No database is needed."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from forecast import make_forecast
from make_bookings import weekly_share
from price_rules import advise


def test_raise_advice():
    advice, new_price, reason = advise(0.95, 0.99, 1000, 1000)
    assert advice == "raise"
    assert new_price == pytest.approx(1050)


def test_lower_advice():
    advice, new_price, reason = advise(0.60, 0.80, 1000, 1000)
    assert advice == "lower"
    assert new_price == pytest.approx(950)


def test_keep_advice():
    advice, new_price, reason = advise(0.85, 0.95, 1000, 1000)
    assert advice == "keep"
    assert new_price == pytest.approx(1000)


def test_lowest_limit():
    advice, new_price, reason = advise(0.60, 0.80, 860, 1000)
    assert new_price == pytest.approx(850)

    advice, new_price, reason = advise(0.60, 0.80, 850, 1000)
    assert advice == "keep"


def test_highest_limit():
    advice, new_price, reason = advise(0.95, 0.99, 1290, 1000)
    assert new_price == pytest.approx(1300)

    advice, new_price, reason = advise(0.95, 0.99, 1300, 1000)
    assert advice == "keep"


def test_weekly_share():
    shares = weekly_share()
    assert len(shares) == 52
    assert shares.sum() == pytest.approx(1)


def test_forecast_clips_at_full_ship():
    current = pd.DataFrame(
        [{
            "region": "Caribbean",
            "suite_name": "Penthouse",
            "days_before": 28,
            "booked_share": 0.95,
        }]
    )
    ranges = pd.DataFrame(
        [{
            "region": "Caribbean",
            "suite_name": "Penthouse",
            "days_before": 28,
            "low_pickup": -0.02,
            "middle_pickup": 0.03,
            "high_pickup": 0.10,
        }]
    )

    result = make_forecast(current, ranges).iloc[0]
    assert result["low"] == pytest.approx(0.93)
    assert result["middle"] == pytest.approx(0.98)
    assert result["high"] == pytest.approx(1)
