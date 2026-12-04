"""HTTP API and the web app.

Public:  stores, deals near a location, city-wide impact.
Owners:  inventory, recording sales and waste, alerts, store stats, settings.

Run with:  uvicorn lastbite.api:app --reload
"""

import asyncio
import contextlib
from collections import defaultdict
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from lastbite import alerts as alert_scan
from lastbite.auth import check_password, make_token, read_token
from lastbite.config import ROOT, settings
from lastbite.db import get_engine, init_db, session
from lastbite.geo import distance_km
from lastbite.models import Alert, Batch, Owner, Store
from lastbite.pricing import ACT, CATEGORY_NAMES, EXPIRED, LEVEL_ORDER, SCHEDULES, WATCH, offer


def today() -> date:
    return date.today()


DB = Annotated[Session, Depends(session)]
Today = Annotated[date, Depends(today)]


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.demo:
        from lastbite.seed import seed

        with Session(get_engine()) as db:
            seed(db)
    task = asyncio.create_task(scan_forever())
    yield
    task.cancel()


async def scan_forever():
    while True:
        with Session(get_engine()) as db:
            alert_scan.scan(db, date.today())
        await asyncio.sleep(settings.scan_every * 60)


app = FastAPI(
    title="LastBite",
    description="Track expiry dates, alert store owners, and show shoppers discounted food before it goes to waste.",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------- helpers ----------
def batch_view(b: Batch, day: date) -> dict:
    o = offer(b.category, b.unit_price, b.expiry, day)
    return {
        "id": b.id, "product": b.product, "category": b.category, "unit": b.unit,
        "unit_price": b.unit_price, "price": o.price, "discount": o.discount, "quantity": b.quantity,
        "expiry": b.expiry.isoformat(), "received": b.received.isoformat(), "days_left": o.days_left,
        "level": o.level, "on_sale": o.on_sale,
        "sold_discounted": b.sold_discounted, "sold_full": b.sold_full, "wasted": b.wasted,
    }


def store_view(s: Store) -> dict:
    return {"id": s.id, "name": s.name, "area": s.area, "address": s.address, "lat": s.lat, "lng": s.lng,
            "phone": s.phone, "opening_hours": s.opening_hours}


def current_owner(db: DB, authorization: Annotated[str | None, Header()] = None) -> Owner:
    token = (authorization or "").removeprefix("Bearer ").strip()
    owner_id = read_token(token) if token else None
    owner = db.get(Owner, owner_id) if owner_id else None
    if not owner:
        raise HTTPException(401, "Sign in first")
    return owner


Me = Annotated[Owner, Depends(current_owner)]


def own_batch(db: Session, owner: Owner, batch_id: int) -> Batch:
    batch = db.get(Batch, batch_id)
    if not batch or batch.store_id != owner.store_id:
        raise HTTPException(404, "No such batch in your store")
    return batch


# ---------- public ----------
@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/categories")
def categories() -> list[dict]:
    return [{"id": k, "name": CATEGORY_NAMES[k], "schedule": SCHEDULES[k]} for k in SCHEDULES]


@app.get("/api/stores")
def stores(db: DB, day: Today) -> list[dict]:
    out = []
    for s in db.exec(select(Store)).all():
        batches = db.exec(select(Batch).where(Batch.store_id == s.id, Batch.quantity > 0)).all()
        deals = [b for b in batches if offer(b.category, b.unit_price, b.expiry, day).on_sale]
        out.append({**store_view(s), "deals": len(deals)})
    return out


@app.get("/api/deals")
def deals(
    db: DB,
    day: Today,
    lat: float = 9.0108,
    lng: float = 38.7613,
    km: float = Query(10, gt=0, le=50),
    category: str | None = None,
    sort: Literal["distance", "discount", "soonest", "price"] = "distance",
    limit: int = Query(100, ge=1, le=500),
) -> dict:
    """Discounted food that hasn't expired, within `km` of the shopper."""
    nearby = {s.id: (s, distance_km(lat, lng, s.lat, s.lng)) for s in db.exec(select(Store)).all()}
    nearby = {k: v for k, v in nearby.items() if v[1] <= km}
    query = select(Batch).where(Batch.quantity > 0, Batch.expiry >= day)
    if category:
        query = query.where(Batch.category == category)
    items = []
    for b in db.exec(query).all():
        if b.store_id not in nearby:
            continue
        view = batch_view(b, day)
        if not view["on_sale"]:
            continue
        store, dist = nearby[b.store_id]
        items.append({**view, "store": store_view(store), "distance_km": round(dist, 2),
                      "saving": round(b.unit_price - view["price"], 2)})
    keys = {
        "distance": lambda i: (i["distance_km"], -i["discount"]),
        "discount": lambda i: (-i["discount"], i["distance_km"]),
        "soonest": lambda i: (i["days_left"], i["distance_km"]),
        "price": lambda i: (i["price"], i["distance_km"]),
    }
    items.sort(key=keys[sort])
    return {"count": len(items), "items": items[:limit]}


@app.get("/api/impact")
def impact(db: DB, day: Today) -> dict:
    batches = db.exec(select(Batch)).all()
    live = [b for b in batches if b.quantity > 0 and offer(b.category, b.unit_price, b.expiry, day).on_sale]
    return {
        "stores": len(db.exec(select(Store)).all()),
        "deals_live": len(live),
        "units_rescued": sum(b.sold_discounted for b in batches),
        "value_rescued": round(sum(b.rescued_value for b in batches)),
        "shopper_savings": round(sum(b.sold_discounted * b.unit_price - b.rescued_value for b in batches)),
    }


# ---------- owners ----------
class Login(BaseModel):
    email: str
    password: str


@app.post("/api/login")
def login(body: Login, db: DB) -> dict:
    owner = db.exec(select(Owner).where(Owner.email == body.email.strip().lower())).first()
    if not owner or not check_password(body.password, owner.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"token": make_token(owner.id), "owner": {"name": owner.name, "email": owner.email},
            "store": store_view(db.get(Store, owner.store_id))}


@app.get("/api/me")
def me(owner: Me, db: DB) -> dict:
    store = db.get(Store, owner.store_id)
    return {"owner": {"name": owner.name, "email": owner.email},
            "store": {**store_view(store), "telegram_chat_id": store.telegram_chat_id}}


class StoreSettings(BaseModel):
    phone: str | None = None
    opening_hours: str | None = None
    telegram_chat_id: str | None = None


@app.patch("/api/store")
def update_store(body: StoreSettings, owner: Me, db: DB) -> dict:
    store = db.get(Store, owner.store_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(store, key, value.strip())
    db.add(store)
    db.commit()
    return {**store_view(store), "telegram_chat_id": store.telegram_chat_id}


@app.get("/api/inventory")
def inventory(owner: Me, db: DB, day: Today, level: str | None = None) -> list[dict]:
    batches = db.exec(select(Batch).where(Batch.store_id == owner.store_id, Batch.quantity > 0)).all()
    views = [batch_view(b, day) for b in batches]
    if level:
        views = [v for v in views if v["level"] == level]
    return sorted(views, key=lambda v: (v["days_left"], v["product"]))


class NewBatch(BaseModel):
    product: str = Field(min_length=1, max_length=80)
    category: str
    unit: str = Field("", max_length=30)
    unit_price: float = Field(gt=0, le=1_000_000)
    quantity: int = Field(ge=1, le=100_000)
    expiry: date
    received: date | None = None


@app.post("/api/inventory", status_code=201)
def add_batch(body: NewBatch, owner: Me, db: DB, day: Today) -> dict:
    if body.category not in SCHEDULES:
        raise HTTPException(422, f"Category must be one of: {', '.join(SCHEDULES)}")
    batch = Batch(store_id=owner.store_id, **body.model_dump(exclude={"received"}), received=body.received or day)
    batch.product = batch.product.strip()
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch_view(batch, day)


class Count(BaseModel):
    quantity: int = Field(ge=1)


@app.post("/api/inventory/{batch_id}/sold")
def record_sale(batch_id: int, body: Count, owner: Me, db: DB, day: Today) -> dict:
    batch = own_batch(db, owner, batch_id)
    if body.quantity > batch.quantity:
        raise HTTPException(422, f"Only {batch.quantity} left")
    o = offer(batch.category, batch.unit_price, batch.expiry, day)
    if o.days_left < 0:
        raise HTTPException(422, "This batch has expired and can't be sold")
    batch.quantity -= body.quantity
    if o.on_sale:
        batch.sold_discounted += body.quantity
        batch.rescued_value += o.price * body.quantity
    else:
        batch.sold_full += body.quantity
    db.add(batch)
    db.commit()
    return batch_view(batch, day)


@app.post("/api/inventory/{batch_id}/waste")
def record_waste(batch_id: int, body: Count, owner: Me, db: DB, day: Today) -> dict:
    batch = own_batch(db, owner, batch_id)
    if body.quantity > batch.quantity:
        raise HTTPException(422, f"Only {batch.quantity} left")
    batch.quantity -= body.quantity
    batch.wasted += body.quantity
    db.add(batch)
    db.commit()
    return batch_view(batch, day)


@app.delete("/api/inventory/{batch_id}", status_code=204)
def delete_batch(batch_id: int, owner: Me, db: DB) -> None:
    batch = own_batch(db, owner, batch_id)
    for alert in db.exec(select(Alert).where(Alert.batch_id == batch.id)).all():
        db.delete(alert)
    db.delete(batch)
    db.commit()


@app.get("/api/alerts")
def list_alerts(owner: Me, db: DB, include_done: bool = False) -> list[dict]:
    query = select(Alert, Batch).join(Batch).where(Alert.store_id == owner.store_id)
    if not include_done:
        query = query.where(Alert.acknowledged == False)  # noqa: E712
    rows = db.exec(query).all()
    rows = sorted(rows, key=lambda r: (-LEVEL_ORDER[r[0].level], r[1].expiry))
    return [{"id": a.id, "level": a.level, "message": a.message, "created": a.created.isoformat(timespec="minutes"),
             "acknowledged": a.acknowledged, "batch_id": a.batch_id, "product": b.product} for a, b in rows]


@app.post("/api/alerts/{alert_id}/ack")
def acknowledge(alert_id: int, owner: Me, db: DB) -> dict:
    alert = db.get(Alert, alert_id)
    if not alert or alert.store_id != owner.store_id:
        raise HTTPException(404, "No such alert")
    alert.acknowledged = True
    db.add(alert)
    db.commit()
    return {"id": alert.id, "acknowledged": True}


@app.post("/api/alerts/scan")
def run_scan(owner: Me, db: DB, day: Today) -> dict:
    created = alert_scan.scan(db, day)
    return {"new_alerts": len([a for a in created if a.store_id == owner.store_id])}


@app.get("/api/stats")
def stats(owner: Me, db: DB, day: Today) -> dict:
    batches = db.exec(select(Batch).where(Batch.store_id == owner.store_id)).all()
    live = [(b, offer(b.category, b.unit_price, b.expiry, day)) for b in batches if b.quantity > 0]
    at_risk = [(b, o) for b, o in live if 0 <= o.days_left <= 3]
    timeline = defaultdict(lambda: {"units": 0, "value": 0.0})
    for b, o in live:
        if 0 <= o.days_left < 14:
            key = (day + timedelta(days=o.days_left)).isoformat()
            timeline[key]["units"] += b.quantity
            timeline[key]["value"] += b.quantity * b.unit_price
    by_category = defaultdict(float)
    for b, _ in at_risk:
        by_category[b.category] += b.quantity * b.unit_price
    rescued = sum(b.sold_discounted for b in batches)
    wasted = sum(b.wasted for b in batches)
    return {
        "units_on_shelf": sum(b.quantity for b, _ in live),
        "stock_value": round(sum(b.quantity * b.unit_price for b, _ in live)),
        "units_at_risk": sum(b.quantity for b, _ in at_risk),
        "value_at_risk": round(sum(b.quantity * b.unit_price for b, _ in at_risk)),
        "deals_live": sum(1 for _, o in live if o.on_sale),
        "to_remove": sum(1 for _, o in live if o.level == EXPIRED),
        "act_today": sum(1 for _, o in live if o.level == ACT),
        "watching": sum(1 for _, o in live if o.level == WATCH),
        "units_rescued": rescued,
        "value_rescued": round(sum(b.rescued_value for b in batches)),
        "units_wasted": wasted,
        "value_wasted": round(sum(b.wasted * b.unit_price for b in batches)),
        "rescue_rate": round(rescued / (rescued + wasted), 3) if rescued + wasted else None,
        "timeline": [{"date": (day + timedelta(days=k)).isoformat(), **timeline[(day + timedelta(days=k)).isoformat()]}
                     for k in range(14)],
        "at_risk_by_category": [{"category": k, "name": CATEGORY_NAMES[k], "value": round(v)}
                                for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])],
    }


# The web app (mounted last so /api routes win)
app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")

