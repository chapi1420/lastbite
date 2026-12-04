"""Database tables."""

from datetime import date, datetime

from sqlmodel import Field, SQLModel


class Store(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    area: str  # neighbourhood, e.g. "Bole"
    address: str = ""
    lat: float
    lng: float
    phone: str = ""
    opening_hours: str = ""
    telegram_chat_id: str = ""  # where alerts go, if the bot is configured


class Owner(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    name: str
    password_hash: str
    store_id: int = Field(foreign_key="store.id")


class Batch(SQLModel, table=True):
    """A delivery of one product with one expiry date, e.g. 24 yogurts expiring on the 12th."""

    id: int | None = Field(default=None, primary_key=True)
    store_id: int = Field(foreign_key="store.id", index=True)
    product: str
    category: str
    unit: str = ""  # "500 g", "1 L", "pack of 6"
    unit_price: float  # full price in ETB
    quantity: int  # units still on the shelf
    expiry: date = Field(index=True)
    received: date
    sold_discounted: int = 0  # rescued: sold at a discount before expiry
    rescued_value: float = 0  # ETB taken for rescued units
    sold_full: int = 0
    wasted: int = 0  # thrown away after expiry


class Alert(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    store_id: int = Field(foreign_key="store.id", index=True)
    batch_id: int = Field(foreign_key="batch.id", index=True)
    level: str  # watch, act, expired
    message: str
    created: datetime
    acknowledged: bool = False
