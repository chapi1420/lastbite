"""The alert scan: find batches that need the owner's attention and tell them, once per level."""

from datetime import date, datetime, timezone
from html import escape

from sqlmodel import Session, select

from lastbite.models import Alert, Batch, Store
from lastbite.notify import notify
from lastbite.pricing import ACT, EXPIRED, LEVEL_ORDER, OK, WATCH, offer

MESSAGES = {
    WATCH: "{product} ({qty} left) expires in {days} days. Now {off}% off.",
    ACT: "{product} ({qty} left) expires {when}. Now {off}% off, put it up front.",
    EXPIRED: "{product} ({qty} left) expired {ago}. Take it off the shelf.",
}


def describe(batch: Batch, today: date) -> tuple[str, str]:
    o = offer(batch.category, batch.unit_price, batch.expiry, today)
    when = "today" if o.days_left == 0 else "tomorrow"
    ago = "yesterday" if o.days_left == -1 else f"{-o.days_left} days ago"
    text = MESSAGES.get(o.level, "").format(
        product=batch.product, qty=batch.quantity, days=o.days_left, off=round(o.discount * 100), when=when, ago=ago
    )
    return o.level, text


def scan(db: Session, today: date, now: datetime | None = None, send: bool = True) -> list[Alert]:
    """Create an alert whenever a batch reaches a more urgent level than it has been alerted for."""
    now = now or datetime.now(timezone.utc)
    created: list[Alert] = []
    batches = db.exec(select(Batch).where(Batch.quantity > 0)).all()
    for batch in batches:
        level, message = describe(batch, today)
        if level == OK:
            continue
        previous = db.exec(select(Alert.level).where(Alert.batch_id == batch.id)).all()
        if previous and max(LEVEL_ORDER[p] for p in previous) >= LEVEL_ORDER[level]:
            continue
        alert = Alert(store_id=batch.store_id, batch_id=batch.id, level=level, message=message, created=now)
        db.add(alert)
        created.append(alert)
    db.commit()

    if send:
        for store_id in {a.store_id for a in created}:
            store = db.get(Store, store_id)
            mine = sorted((a for a in created if a.store_id == store_id), key=lambda a: -LEVEL_ORDER[a.level])
            lines = [f"<b>LastBite · {escape(store.name)}</b>", f"{len(mine)} item(s) need attention:"]
            icon = {EXPIRED: "🔴", ACT: "🟠"}
            lines += [f"{icon.get(a.level, '🟡')} {escape(a.message)}" for a in mine]
            notify(store.telegram_chat_id, "\n".join(lines))
    return created
