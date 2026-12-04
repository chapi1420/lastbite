"""Demo data: fictional stores in real Addis Ababa neighbourhoods, with stock that expires around today.

Every store's batches are generated from a fixed seed, with dates relative to `today`, so the demo
always shows a realistic mix: fresh stock, deals, last-day items and a few expired ones.
"""

import random
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from lastbite.alerts import scan
from lastbite.auth import hash_password
from lastbite.models import Batch, Owner, Store

DEMO_PASSWORD = "lastbite-demo"

STORES = [
    ("Bole Fresh Market", "Bole", "Near Edna Mall", 8.9967, 38.7889, "07:00–22:00"),
    ("Kazanchis Grocery", "Kazanchis", "Off Ras Desta Damtew St", 9.0180, 38.7640, "07:30–21:00"),
    ("Piassa Corner Shop", "Piassa", "Behind Taitu Hotel", 9.0352, 38.7517, "06:30–21:30"),
    ("Megenagna Mart", "Megenagna", "Next to the roundabout", 9.0205, 38.8014, "07:00–22:00"),
    ("Sarbet Supermarket", "Sarbet", "Old Airport road", 8.9963, 38.7347, "08:00–21:00"),
    ("CMC Family Store", "CMC", "Michael area", 9.0215, 38.8430, "07:00–21:00"),
    ("Gerji Daily", "Gerji", "Near Gerji Mebrat Hail", 8.9988, 38.8110, "07:00–22:00"),
    ("Arat Kilo Bakery & Grocery", "Arat Kilo", "Opposite the university gate", 9.0331, 38.7627, "06:00–20:30"),
]

# name, category, unit, price in ETB, shelf life in days when delivered
PRODUCTS = [
    ("Fresh milk", "dairy", "1 L", 85, 7),
    ("Plain yogurt", "dairy", "500 g", 110, 14),
    ("Ayib (fresh cheese)", "dairy", "500 g", 180, 6),
    ("Eggs", "dairy", "tray of 30", 360, 21),
    ("Kibe (spiced butter)", "dairy", "250 g", 300, 30),
    ("Injera", "bakery", "pack of 5", 75, 3),
    ("White bread loaf", "bakery", "600 g", 45, 4),
    ("Dabo (whole wheat)", "bakery", "1 loaf", 60, 4),
    ("Croissants", "bakery", "pack of 4", 120, 3),
    ("Minced beef", "meat", "1 kg", 900, 4),
    ("Whole chicken", "meat", "1.2 kg", 650, 5),
    ("Tilapia fillet", "meat", "500 g", 420, 3),
    ("Bananas", "produce", "1 kg", 60, 6),
    ("Tomatoes", "produce", "1 kg", 50, 7),
    ("Avocados", "produce", "1 kg", 90, 5),
    ("Mangoes", "produce", "1 kg", 120, 6),
    ("Spinach (gomen)", "produce", "bunch", 30, 4),
    ("Shiro wat, ready to heat", "ready_meals", "400 g", 95, 3),
    ("Sambusa", "ready_meals", "pack of 6", 80, 2),
    ("Frozen peas", "frozen", "500 g", 140, 120),
    ("Frozen chicken wings", "frozen", "1 kg", 520, 90),
    ("Orange juice", "beverages", "1 L", 150, 45),
    ("Mango juice", "beverages", "1 L", 140, 45),
    ("Pasta", "pantry", "500 g", 75, 365),
    ("Rice", "pantry", "1 kg", 140, 365),
    ("Lentils (misir)", "pantry", "1 kg", 160, 300),
    ("Teff flour", "pantry", "1 kg", 180, 120),
    ("Peanut butter", "pantry", "350 g", 210, 200),
]


def seed(db: Session, today: date | None = None, rng_seed: int = 7) -> None:
    """Fill an empty database with the demo stores, one owner per store, and stock."""
    if db.exec(select(Store)).first():
        return
    today = today or date.today()
    rng = random.Random(rng_seed)
    for k, (name, area, address, lat, lng, hours) in enumerate(STORES):
        store = Store(name=name, area=area, address=address, lat=lat, lng=lng, opening_hours=hours,
                      phone=f"+251 11 {550 + k * 7} {1200 + k * 37}")
        db.add(store)
        db.flush()
        slug = area.lower().replace(" ", "")
        db.add(Owner(email=f"{slug}@lastbite.demo", name=f"{area} manager", store_id=store.id,
                     password_hash=hash_password(DEMO_PASSWORD)))
        for product, category, unit, price, life in rng.sample(PRODUCTS, k=rng.randint(16, 22)):
            # Mostly fresh stock, some inside the discount window, a few at or past the date
            roll = rng.random()
            if roll < 0.55:
                days = rng.randint(min(max(1, life // 2), 30), min(life, 40))
            elif roll < 0.88:
                days = rng.randint(0, min(5, life))
            else:
                days = rng.randint(-2, 0)
            received = today + timedelta(days=days - life)
            qty = rng.randint(3, 40)
            sold = rng.randint(0, qty)
            db.add(Batch(
                store_id=store.id, product=product, category=category, unit=unit,
                unit_price=float(round(price * rng.uniform(0.95, 1.08))), quantity=qty,
                expiry=today + timedelta(days=days), received=received,
                sold_full=sold, sold_discounted=(rescued := rng.randint(0, qty // 2) if days < 5 else 0),
                rescued_value=round(rescued * price * rng.uniform(0.55, 0.8)),
                wasted=rng.randint(0, 3) if days < 0 else 0,
            ))
    db.commit()
    scan(db, today, now=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc).replace(hour=4), send=False)
