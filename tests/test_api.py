from datetime import timedelta

from conftest import TODAY


def test_public_endpoints(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert len(client.get("/api/categories").json()) == 8
    stores = client.get("/api/stores").json()
    assert len(stores) == 8 and all("deals" in s for s in stores)
    impact = client.get("/api/impact").json()
    assert impact["stores"] == 8 and impact["deals_live"] > 0


def test_deals_are_on_sale_unexpired_nearby_and_sorted(client):
    res = client.get("/api/deals", params={"lat": 8.9967, "lng": 38.7889, "km": 4, "sort": "distance"}).json()
    items = res["items"]
    assert items and res["count"] == len(items)
    assert all(i["discount"] > 0 and i["days_left"] >= 0 and i["distance_km"] <= 4 for i in items)
    assert [i["distance_km"] for i in items] == sorted(i["distance_km"] for i in items)
    assert all(abs(i["unit_price"] - i["price"] - i["saving"]) < 0.01 for i in items)


def test_deals_filters(client):
    dairy = client.get("/api/deals", params={"category": "dairy", "km": 50}).json()["items"]
    assert dairy and {i["category"] for i in dairy} == {"dairy"}
    by_discount = client.get("/api/deals", params={"sort": "discount", "km": 50}).json()["items"]
    assert [i["discount"] for i in by_discount] == sorted((i["discount"] for i in by_discount), reverse=True)


def test_login(client):
    assert client.post("/api/login", json={"email": "bole@lastbite.demo", "password": "wrong"}).status_code == 401
    assert client.post("/api/login", json={"email": "nobody@x.y", "password": "x"}).status_code == 401
    ok = client.post("/api/login", json={"email": " BOLE@lastbite.demo ", "password": "lastbite-demo"})
    assert ok.status_code == 200 and ok.json()["store"]["area"] == "Bole"


def test_owner_endpoints_need_a_token(client):
    for path in ["/api/me", "/api/inventory", "/api/alerts", "/api/stats"]:
        assert client.get(path).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_inventory_lifecycle(client, owner):
    expiry = (TODAY + timedelta(days=1)).isoformat()
    new = client.post("/api/inventory", headers=owner, json={
        "product": "Plain yogurt", "category": "dairy", "unit": "500 g",
        "unit_price": 110, "quantity": 10, "expiry": expiry,
    })
    assert new.status_code == 201
    b = new.json()
    assert (b["discount"], b["price"], b["level"]) == (0.5, 55, "act")

    sold = client.post(f"/api/inventory/{b['id']}/sold", headers=owner, json={"quantity": 4}).json()
    assert sold["quantity"] == 6 and sold["sold_discounted"] == 4
    assert client.post(f"/api/inventory/{b['id']}/sold", headers=owner, json={"quantity": 99}).status_code == 422
    wasted = client.post(f"/api/inventory/{b['id']}/waste", headers=owner, json={"quantity": 1}).json()
    assert wasted["quantity"] == 5 and wasted["wasted"] == 1

    stats = client.get("/api/stats", headers=owner).json()
    assert stats["units_rescued"] >= 4 and len(stats["timeline"]) == 14

    assert client.delete(f"/api/inventory/{b['id']}", headers=owner).status_code == 204
    assert all(i["id"] != b["id"] for i in client.get("/api/inventory", headers=owner).json())


def test_cannot_sell_expired_food(client, owner):
    expiry = (TODAY - timedelta(days=1)).isoformat()
    b = client.post("/api/inventory", headers=owner, json={
        "product": "Old bread", "category": "bakery", "unit_price": 45, "quantity": 3, "expiry": expiry,
    }).json()
    assert b["level"] == "expired"
    assert client.post(f"/api/inventory/{b['id']}/sold", headers=owner, json={"quantity": 1}).status_code == 422


def test_validation(client, owner):
    bad = {"product": "X", "category": "candy", "unit_price": 10, "quantity": 1, "expiry": TODAY.isoformat()}
    assert client.post("/api/inventory", headers=owner, json=bad).status_code == 422
    negative = {**bad, "category": "dairy", "unit_price": -5}
    assert client.post("/api/inventory", headers=owner, json=negative).status_code == 422


def test_stores_only_see_their_own_stock(client, owner):
    other = client.post("/api/login", json={"email": "piassa@lastbite.demo", "password": "lastbite-demo"}).json()
    other_auth = {"Authorization": f"Bearer {other['token']}"}
    theirs = client.get("/api/inventory", headers=other_auth).json()[0]
    assert client.post(f"/api/inventory/{theirs['id']}/sold", headers=owner, json={"quantity": 1}).status_code == 404
    assert client.delete(f"/api/inventory/{theirs['id']}", headers=owner).status_code == 404


def test_alerts_and_acknowledge(client, owner):
    alerts = client.get("/api/alerts", headers=owner).json()
    assert alerts and alerts[0]["level"] in ("expired", "act")  # most urgent first
    first = alerts[0]["id"]
    assert client.post(f"/api/alerts/{first}/ack", headers=owner).json()["acknowledged"]
    assert all(a["id"] != first for a in client.get("/api/alerts", headers=owner).json())
    assert any(a["id"] == first for a in client.get("/api/alerts?include_done=true", headers=owner).json())


def test_store_settings(client, owner):
    res = client.patch("/api/store", headers=owner, json={"telegram_chat_id": " 12345 "}).json()
    assert res["telegram_chat_id"] == "12345"


def test_web_pages_are_served(client):
    assert "LastBite" in client.get("/").text
    assert "Store sign in" in client.get("/owner.html").text
