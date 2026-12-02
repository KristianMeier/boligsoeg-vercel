from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

STATUSES = ("pending", "active", "sold", "removed", "error")


def utcnow() -> datetime:
    return datetime.now(UTC)


class HomeBase(SQLModel):
    url: str = Field(unique=True, index=True)
    slug: str = ""
    address: str = ""
    postal_code: str = ""
    city: str = ""
    property_type: str | None = None
    price: int | None = None
    original_price: int | None = None
    price_drop_pct: float | None = None
    housing_area: int | None = None
    weighted_area: float | None = None
    lot_area: int | None = None
    rooms: int | None = None
    toilets: int | None = None
    year_built: int | None = None
    energy_label: str | None = None
    monthly_expense: int | None = None
    down_payment: int | None = None
    public_valuation: int | None = None
    days_on_market: int | None = None
    realtor: str | None = None
    open_house: str | None = None
    nearest_school: str | None = None
    nearest_school_m: int | None = None
    lat: float | None = None
    lon: float | None = None
    price_per_m2: int | None = None
    price_to_valuation: float | None = None
    nearest_stog: str | None = None
    nearest_stog_km: float | None = None
    nearest_letbane: str | None = None
    nearest_letbane_km: float | None = None
    ai_summary: str = ""
    status: str = "pending"
    status_message: str | None = None
    rating_a: int | None = None
    rating_b: int | None = None
    note: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    scraped_at: datetime | None = None


class Home(HomeBase, table=True):
    __tablename__ = "homes"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    ai_highlights: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    ai_concerns: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    ai_questions_for_viewing: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    raw_snapshot: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class Comparison(SQLModel, table=True):
    __tablename__ = "comparisons"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)
    home_ids: list[int] = Field(default_factory=list, sa_column=Column(JSON))
    headline: str = ""
    observations: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))


class AddLog(SQLModel, table=True):
    """Bruges til døgn-rate-limit, så sletning af boliger ikke kan omgå grænsen."""

    __tablename__ = "add_log"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)
