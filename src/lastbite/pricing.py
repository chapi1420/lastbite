"""Discount and alert rules. Pure functions: no database, no clock.

Every category has a markdown schedule: the closer a batch gets to its expiry date, the deeper the
discount. Perishables start late and go deep; shelf-stable food starts weeks out and stays mild.
Expired food is never offered for sale.
"""

from dataclasses import dataclass
from datetime import date

# (days left at most, discount) — checked from the tightest window outward
SCHEDULES: dict[str, list[tuple[int, float]]] = {
    "bakery": [(0, 0.60), (1, 0.40), (2, 0.20)],
    "dairy": [(0, 0.60), (1, 0.50), (3, 0.30), (5, 0.15)],
    "meat": [(0, 0.50), (1, 0.40), (3, 0.20)],
    "produce": [(0, 0.50), (1, 0.40), (3, 0.20)],
    "ready_meals": [(0, 0.50), (1, 0.30)],
    "frozen": [(3, 0.40), (7, 0.30), (14, 0.15)],
    "beverages": [(7, 0.25), (21, 0.10)],
    "pantry": [(7, 0.35), (14, 0.20), (30, 0.10)],
}

CATEGORY_NAMES = {
    "bakery": "Bakery",
    "dairy": "Dairy & eggs",
    "meat": "Meat & fish",
    "produce": "Fruit & veg",
    "ready_meals": "Ready meals",
    "frozen": "Frozen",
    "beverages": "Drinks",
    "pantry": "Pantry",
}

# Alert levels, from mild to urgent
OK, WATCH, ACT, EXPIRED = "ok", "watch", "act", "expired"
LEVEL_ORDER = {OK: 0, WATCH: 1, ACT: 2, EXPIRED: 3}


def days_left(expiry: date, today: date) -> int:
    return (expiry - today).days


def discount_for(category: str, days: int) -> float:
    """Share of the price taken off (0.0 to 1.0). Expired food gets no discount: it must not be sold."""
    if days < 0:
        return 0.0
    for limit, off in SCHEDULES[category]:
        if days <= limit:
            return off
    return 0.0


def level_for(category: str, days: int) -> str:
    """ok: nothing to do. watch: inside the discount window. act: last day. expired: take it off the shelf."""
    if days < 0:
        return EXPIRED
    if days == 0 or (days <= 1 and category in ("bakery", "dairy", "meat", "produce", "ready_meals")):
        return ACT
    if discount_for(category, days) > 0:
        return WATCH
    return OK


def round_price(value: float) -> float:
    """Prices end in whole birr, or half birr under 20 ETB."""
    step = 0.5 if value < 20 else 1.0
    return round(round(value / step) * step, 2)


@dataclass(frozen=True)
class Offer:
    days_left: int
    discount: float
    price: float
    level: str

    @property
    def on_sale(self) -> bool:
        return self.discount > 0 and self.days_left >= 0


def offer(category: str, unit_price: float, expiry: date, today: date) -> Offer:
    days = days_left(expiry, today)
    off = discount_for(category, days)
    price = round_price(unit_price * (1 - off))
    return Offer(days_left=days, discount=off, price=price, level=level_for(category, days))
