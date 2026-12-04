import json
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from lastbite.alerts import scan
from lastbite.auth import check_password, hash_password, make_token, read_token
from lastbite.geo import distance_km
from lastbite.models import Alert, Batch, Store
from lastbite.notify import send_telegram

TODAY = date(2026, 6, 15)


def test_password_hashing():
    h = hash_password("injera")
    assert check_password("injera", h)
    assert not check_password("Injera", h)
    assert not check_password("injera", "garbage")


def test_tokens_expire_and_cannot_be_forged():
    t = make_token(7, secret="s", now=1000)
    assert read_token(t, secret="s", now=2000) == 7
    assert read_token(t, secret="other", now=2000) is None
    assert read_token(t, secret="s", now=1000 + 8 * 24 * 3600) is None
    payload, sig = t.split(".")
    assert read_token(f"{payload}x.{sig}", secret="s", now=2000) is None
    assert read_token("nonsense", secret="s") is None


def test_distance():
    # Bole to Piassa is about 6 km
    assert 5 < distance_km(8.9967, 38.7889, 9.0352, 38.7517) < 7
    assert distance_km(9, 38, 9, 38) == 0


def make_batch(db, store_id, days, category="dairy", qty=10):
    b = Batch(store_id=store_id, product="Test milk", category=category, unit="1 L", unit_price=100, quantity=qty,
              expiry=TODAY + timedelta(days=days), received=TODAY - timedelta(days=3))
    db.add(b)
    db.commit()
    db.refresh(b)
    return b


def test_scan_alerts_once_per_level(engine):
    with Session(engine) as db:
        store = db.exec(select(Store)).first()
        b = make_batch(db, store.id, days=4)
        now = datetime(2026, 6, 15, 6, tzinfo=timezone.utc)
        first = [a for a in scan(db, TODAY, now=now, send=False) if a.batch_id == b.id]
        assert [a.level for a in first] == ["watch"]
        assert not [a for a in scan(db, TODAY, now=now, send=False) if a.batch_id == b.id]  # no repeat
        later = [a for a in scan(db, TODAY + timedelta(days=3), now=now, send=False) if a.batch_id == b.id]
        assert [a.level for a in later] == ["act"]
        gone = [a for a in scan(db, TODAY + timedelta(days=5), now=now, send=False) if a.batch_id == b.id]
        assert [a.level for a in gone] == ["expired"]
        assert "Take it off the shelf" in gone[0].message


def test_scan_skips_empty_batches(engine):
    with Session(engine) as db:
        store = db.exec(select(Store)).first()
        b = make_batch(db, store.id, days=0, qty=0)
        scan(db, TODAY, send=False)
        assert not db.exec(select(Alert).where(Alert.batch_id == b.id)).all()


class FakeResponse:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_telegram_message():
    sent = {}

    def opener(request, timeout):
        sent["url"] = request.full_url
        sent["body"] = json.loads(request.data)
        return FakeResponse({"ok": True})

    assert send_telegram("42", "<b>hi</b>", token="T", opener=opener)
    assert sent["url"] == "https://api.telegram.org/botT/sendMessage"
    assert sent["body"] == {"chat_id": "42", "text": "<b>hi</b>", "parse_mode": "HTML"}


def test_telegram_needs_token_and_chat_and_survives_errors():
    assert not send_telegram("", "x", token="T")
    assert not send_telegram("42", "x", token="")

    def broken(request, timeout):
        raise OSError("network down")

    assert not send_telegram("42", "x", token="T", opener=broken)


