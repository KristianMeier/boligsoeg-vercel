import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlmodel import SQLModel

from .models import HomeBase

URL_RE = re.compile(r"^https://(www\.)?boligsiden\.dk/(adresse|viderestilling|bolig)/.+")


def normalize_url(raw: str) -> str:
    """Valider og normaliser et Boligsiden-link (uden query/fragment). Rejser ValueError."""
    raw = raw.strip()
    if not URL_RE.match(raw):
        raise ValueError("Det ligner ikke et gyldigt link fra Boligsiden.")
    clean = raw.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    if not URL_RE.match(clean):
        raise ValueError("Det ligner ikke et gyldigt link fra Boligsiden.")
    return clean.replace("https://boligsiden.dk", "https://www.boligsiden.dk", 1)


class LoginIn(BaseModel):
    password: str


class HomeText(BaseModel):
    text: str = Field(min_length=50, max_length=300_000)


class HomeCreate(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def _check(cls, v: str) -> str:
        return normalize_url(v)


class HomePatch(BaseModel):
    rating_a: int | None = Field(default=None, ge=1, le=5)
    rating_b: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=4000)


class HomeRead(HomeBase):
    id: int
    ai_highlights: list[str] = []
    ai_concerns: list[str] = []
    ai_questions_for_viewing: list[str] = []


class ObservationOut(BaseModel):
    home_id: int | None = None
    title: str
    body: str


class ComparisonRead(SQLModel):
    id: int | None = None
    created_at: datetime | None = None
    home_ids: list[int] = []
    headline: str = ""
    observations: list[dict[str, Any]] = []


class StationOut(BaseModel):
    name: str
    type: str
    lat: float
    lon: float
