"""Command line.

  lastbite serve [--port 8000]       run the API and web app
  lastbite seed                      fill an empty database with demo stores
  lastbite scan                      run the alert scan once (e.g. from cron)
  lastbite export-demo PATH          write a static snapshot for the GitHub Pages demo
"""

import argparse
import json
import tempfile
from datetime import date
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lastbite")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    sub.add_parser("seed")
    sub.add_parser("scan")
    export = sub.add_parser("export-demo")
    export.add_argument("path", type=Path)
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("lastbite.api:app", host=args.host, port=args.port)
    elif args.cmd in ("seed", "scan"):
        from sqlmodel import Session

        from lastbite.alerts import scan
        from lastbite.db import get_engine, init_db
        from lastbite.seed import seed

        init_db()
        with Session(get_engine()) as db:
            if args.cmd == "seed":
                seed(db)
                print("Demo data ready. Sign in as bole@lastbite.demo / lastbite-demo")
            else:
                print(f"{len(scan(db, date.today()))} new alert(s)")
    else:
        export_demo(args.path)


def export_demo(path: Path) -> None:
    """Run the real API against a fresh demo database and save its answers as one JSON file."""
    import os

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["LASTBITE_DB"] = f"sqlite:///{tmp}/demo.db"
        os.environ["LASTBITE_DEMO"] = "1"
        from fastapi.testclient import TestClient

        from lastbite import config, db
        from lastbite.api import app

        config.settings = config.Settings()
        db.settings = config.settings
        db.get_engine(config.settings.database_url)
        with TestClient(app) as client:
            login = client.post("/api/login", json={"email": "bole@lastbite.demo", "password": "lastbite-demo"}).json()
            auth = {"Authorization": f"Bearer {login['token']}"}
            snapshot = {
                "generated": date.today().isoformat(),
                "categories": client.get("/api/categories").json(),
                "stores": client.get("/api/stores").json(),
                "deals": client.get("/api/deals", params={"km": 50, "limit": 500}).json()["items"],
                "impact": client.get("/api/impact").json(),
                "owner": {
                    "me": client.get("/api/me", headers=auth).json(),
                    "inventory": client.get("/api/inventory", headers=auth).json(),
                    "alerts": client.get("/api/alerts", headers=auth).json(),
                    "stats": client.get("/api/stats", headers=auth).json(),
                },
            }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot, separators=(",", ":")))
    print(f"Wrote {path} ({path.stat().st_size // 1024} KB, {len(snapshot['deals'])} deals)")


if __name__ == "__main__":
    main()
