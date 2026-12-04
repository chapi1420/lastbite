# LastBite

**Sell food before it expires.** LastBite helps grocers in Addis Ababa track the expiry date of every batch on their shelves, alerts them as dates close in, marks food down on a schedule, and shows shoppers nearby where the discounts are.

Stores recover money from stock they would have thrown away, shoppers pay less for good food, and less food ends up in the bin.

**Live demo:** https://chapi1420.github.io/lastbite/ · store dashboard: [owner.html](https://chapi1420.github.io/lastbite/owner.html) (press "Use the demo store")

![Tests](https://github.com/chapi1420/lastbite/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

![Shopper view: deals near Bole](docs/deals.png)

## For shoppers

- **Deals near you:** pick an area or use your location, set a distance, filter by food type, and sort by distance, discount, expiry or price.
- **Map:** every store with its live deal count, address, opening hours and directions.
- **Never past the date:** an item disappears from the list the moment it expires.

## For store owners

![Store dashboard](docs/dashboard.png)

- **Today:** value at risk in the next 3 days, what to sell today, what to take off the shelf, a 14-day expiry calendar, and the categories carrying the most risk.
- **Alerts:** raised automatically when a batch enters its sale window, reaches its last day, or passes its date. Each level alerts once. Shown in the dashboard and sent as one Telegram message per check.
- **Inventory:** every batch with its deal price and status. Record sales (a sale at the deal price counts as *rescued*) and waste. A live preview shows when a new batch will go on sale.
- **Impact:** units and birr rescued, and the rescue rate: rescued ÷ (rescued + wasted).

![Inventory](docs/inventory.png)

## Markdown schedules

The discount depends on the food type and the days left. Perishables start late and go deep. Shelf-stable food starts weeks out and stays mild.

| Category | Schedule |
|---|---|
| Bakery | 20% at 2 days · 40% at 1 day · 60% on the last day |
| Dairy & eggs | 15% at 5 days · 30% at 3 · 50% at 1 · 60% on the last day |
| Meat & fish | 20% at 3 days · 40% at 1 · 50% on the last day |
| Fruit & veg | 20% at 3 days · 40% at 1 · 50% on the last day |
| Ready meals | 30% at 1 day · 50% on the last day |
| Frozen | 15% at 14 days · 30% at 7 · 40% at 3 |
| Drinks | 10% at 21 days · 25% at 7 |
| Pantry | 10% at 30 days · 20% at 14 · 35% at 7 |

Prices round to whole birr (half birr under 20 ETB). Expired food gets no discount: it gets a "take it off the shelf" alert instead. Tests check that every schedule only ever deepens as the date approaches.

## How it works

```
             ┌──────────────┐   alert scan (hourly, or `lastbite scan` from cron)
 owners ───▶ │  FastAPI     │ ─────────────────────────────────────▶ Telegram
 (dashboard) │  + SQLite    │
             │              │   pricing.py: schedule × days left → deal price
 shoppers ─▶ │  /api/deals  │   geo.py: haversine distance to each store
 (deals map) └──────────────┘
```

- **`pricing.py`:** the rules (discount, alert level, rounding), as pure functions with no database and no clock.
- **`alerts.py`:** the scan. It finds batches that reached a more urgent level, records one alert per level, and sends each store a digest.
- **`notify.py`:** Telegram Bot API through the standard library. Falls back to the server log when no bot is configured, and never lets a failed send break the scan.
- **`auth.py`:** PBKDF2 password hashes and HMAC-signed, expiring sign-in tokens. Each store can only see and change its own stock.
- **`web/`:** plain HTML, CSS and JavaScript with Leaflet and OpenStreetMap. No build step.

### The live demo runs without a server

GitHub Pages can only host static files. On every deploy, the workflow starts the real API on a fresh demo database, records its answers into `demo/snapshot.json`, and publishes that with the web app. In the browser, the same API client answers from the snapshot, moves every date to *today*, and applies the same discount schedules to anything you add. Changes stay in your tab.

## Run it

```bash
git clone https://github.com/chapi1420/lastbite.git
cd lastbite
pip install -e ".[dev]"

make run      # http://127.0.0.1:8000 · demo stores are created on first start
make test     # 49 tests
```

Sign in at `/owner.html` as `bole@lastbite.demo` with the password `lastbite-demo`. Every demo store has an owner: `kazanchis@`, `piassa@`, `megenagna@` and so on.

| Setting | Default | |
|---|---|---|
| `LASTBITE_DB` | `sqlite:///lastbite.db` | Database URL |
| `LASTBITE_SECRET` | `dev-secret-change-me` | Signs sign-in tokens. **Set your own in production.** |
| `TELEGRAM_BOT_TOKEN` | *(empty)* | Enables Telegram alerts. Each store adds its chat ID in Settings. |
| `LASTBITE_SCAN_MINUTES` | `60` | How often the alert scan runs while the server is up |
| `LASTBITE_DEMO` | `1` | Create the demo stores on first start |

Or with Docker: `docker build -t lastbite . && docker run -p 8000:8000 -v lastbite:/data lastbite`

### API

| | Endpoint | |
|---|---|---|
| Public | `GET /api/deals?lat=&lng=&km=&category=&sort=` | Discounted, unexpired food nearby |
| | `GET /api/stores`, `/api/categories`, `/api/impact` | Stores with deal counts, schedules, city-wide totals |
| Owners | `POST /api/login` | Returns a bearer token |
| | `GET /api/inventory`, `POST /api/inventory` | List and add batches |
| | `POST /api/inventory/{id}/sold`, `/waste` | Record what left the shelf |
| | `GET /api/alerts`, `POST /api/alerts/{id}/ack`, `POST /api/alerts/scan` | Alerts |
| | `GET /api/stats`, `PATCH /api/store` | Dashboard figures, store settings |

Interactive docs at `/docs` while the server runs.

## Roadmap

- Barcode scanning when receiving stock
- SMS alerts for owners without Telegram
- Reserve a deal for pickup
- Amharic interface

## History

This repo started as a small Flask expiry tracker (see the early commits) and was rebuilt as LastBite.

## Credits

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, via [Leaflet](https://leafletjs.com/). Fonts: Bricolage Grotesque and Instrument Sans (SIL Open Font License). The demo stores and prices are fictional.

## Author

Nahom Temesgen Nadew · [GitHub](https://github.com/chapi1420) · [LinkedIn](https://www.linkedin.com/in/nahom-temesgen-nadew-8b504534b)
