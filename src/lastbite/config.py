"""Settings, read from environment variables."""

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get("LASTBITE_DB", f"sqlite:///{ROOT / 'lastbite.db'}")
    )
    # Signs login tokens. Set your own in production.
    secret: str = field(default_factory=lambda: os.environ.get("LASTBITE_SECRET", "dev-secret-change-me"))
    # Optional: alerts go to each store's Telegram chat when a bot token is set
    telegram_token: str = field(default_factory=lambda: os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    # How often the alert scan runs while the server is up (minutes)
    scan_every: int = field(default_factory=lambda: int(os.environ.get("LASTBITE_SCAN_MINUTES", "60")))
    # Seed demo stores on first start
    demo: bool = field(default_factory=lambda: os.environ.get("LASTBITE_DEMO", "1") == "1")


settings = Settings()
