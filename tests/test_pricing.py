from datetime import date, timedelta

import pytest

from lastbite.pricing import ACT, EXPIRED, OK, SCHEDULES, WATCH, discount_for, level_for, offer, round_price

TODAY = date(2026, 6, 15)


@pytest.mark.parametrize(
    "category, days, expected",
    [
        ("dairy", 10, 0.0), ("dairy", 5, 0.15), ("dairy", 3, 0.30), ("dairy", 1, 0.50), ("dairy", 0, 0.60),
        ("bakery", 3, 0.0), ("bakery", 2, 0.20), ("bakery", 0, 0.60),
        ("pantry", 31, 0.0), ("pantry", 30, 0.10), ("pantry", 7, 0.35),
    ],
)
def test_discount_schedule(category, days, expected):
    assert discount_for(category, days) == expected


@pytest.mark.parametrize("category", list(SCHEDULES))
def test_expired_food_is_never_discounted(category):
    assert discount_for(category, -1) == 0.0
    assert level_for(category, -1) == EXPIRED


@pytest.mark.parametrize("category", list(SCHEDULES))
def test_discount_never_shrinks_as_the_date_gets_closer(category):
    offs = [discount_for(category, d) for d in range(60, -1, -1)]
    assert offs == sorted(offs)


def test_levels():
    assert level_for("dairy", 10) == OK
    assert level_for("dairy", 4) == WATCH
    assert level_for("dairy", 1) == ACT  # perishables: act on the last two days
    assert level_for("pantry", 1) == WATCH  # shelf-stable: only on the day itself
    assert level_for("pantry", 0) == ACT


def test_round_price():
    assert round_price(73.6) == 74
    assert round_price(12.3) == 12.5


def test_offer():
    o = offer("dairy", 110, TODAY + timedelta(days=1), TODAY)
    assert (o.days_left, o.discount, o.price, o.level, o.on_sale) == (1, 0.5, 55, ACT, True)
    gone = offer("dairy", 110, TODAY - timedelta(days=1), TODAY)
    assert not gone.on_sale
