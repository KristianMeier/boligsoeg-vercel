"""Forretningslogik: hent -> beregn -> berig -> gem, samt debounced sammenligning."""

from __future__ import annotations

import logging
import threading
from datetime import timedelta

from sqlalchemy import update
from sqlmodel import Session, col, select

from . import enrich, geo, scraper
from .config import get_settings
from .db import get_engine
from .models import Comparison, Home, utcnow

log = logging.getLogger("boligjagt")


def compute_derived(home: Home) -> None:
    area = home.weighted_area or home.housing_area
    home.price_per_m2 = round(home.price / area) if home.price and area else None
    home.price_to_valuation = (
        round(home.price / home.public_valuation, 3) if home.price and home.public_valuation else None
    )
    if home.original_price and home.price and home.original_price > 0:
        home.price_drop_pct = round((home.original_price - home.price) / home.original_price * 100, 1)
    else:
        home.price_drop_pct = None


def apply_scrape(home: Home, result: scraper.ScrapeResult) -> None:
    for k, v in result.fields.items():
        setattr(home, k, v)
    compute_derived(home)
    geo.apply_distances(home)
    home.status = result.status
    home.status_message = None if result.complete else "Nogle felter kunne ikke læses (fx koordinater)."
    home.scraped_at = utcnow()
    home.raw_snapshot = {"scraped": result.raw, "used_browser": result.used_browser}


def apply_ai(home: Home, ai: enrich.HomeAI) -> None:
    home.ai_summary = ai.summary
    home.ai_highlights = ai.highlights
    home.ai_concerns = ai.concerns
    home.ai_questions_for_viewing = ai.questions_for_viewing


def process_home(home_id: int, previous_status: str | None = None, text: str | None = None) -> None:
    """Kører i baggrunden. Gemmer altid boligen, også hvis Claude fejler."""
    with Session(get_engine()) as s:
        home = s.get(Home, home_id)
        if home is None:
            return
        had_data = home.price is not None
        description = area_stats = None
        try:
            result = scraper.from_text(home.url, text) if text else scraper.scrape(home.url)
            apply_scrape(home, result)
            description, area_stats = result.description, result.area_stats
        except scraper.HomeGone as exc:
            if had_data:
                home.status, home.status_message = "removed", str(exc)
            else:
                home.status, home.status_message = "error", str(exc)
        except Exception as exc:  # noqa: BLE001
            log.exception("Scraping fejlede for %s", home.url)
            msg = (
                exc.args[0]
                if isinstance(exc, scraper.ScrapeError) and exc.args
                else "Uventet fejl ved hentning."
            )
            if had_data:
                home.status = previous_status or "active"
                home.status_message = f"Opdatering fejlede: {msg}"
            else:
                home.status, home.status_message = "error", str(msg)
        home.updated_at = utcnow()
        s.add(home)
        s.commit()

        if home.status == "active":
            try:
                apply_ai(home, enrich.enrich_home(home, description, area_stats))
            except Exception:  # noqa: BLE001
                log.exception("Claude-berigelse fejlede for %s", home.url)
            home.updated_at = utcnow()
            s.add(home)
            s.commit()


PROCESSING = "Henter boligen…"


def claim(s: Session, home_id: int) -> bool:
    """Sikrer at kun ét kald behandler en 'pending' bolig (serverless kan kalde parallelt)."""
    res = s.exec(  # type: ignore[call-overload]
        update(Home)
        .where(col(Home.id) == home_id, col(Home.status) == "pending", col(Home.status_message).is_(None))
        .values(status_message=PROCESSING, updated_at=utcnow())
    )
    s.commit()
    return bool(res.rowcount)


def expire_stale(s: Session) -> None:
    """En funktion der blev afbrudt (timeout/deploy) efterlader 'pending' – frigiv den."""
    limit = utcnow() - timedelta(seconds=get_settings().pending_timeout_s)
    changed = False
    for h in s.exec(select(Home).where(Home.status == "pending")):
        updated = h.updated_at if h.updated_at.tzinfo else h.updated_at.replace(tzinfo=limit.tzinfo)
        if updated < limit:
            had_data = h.price is not None
            h.status = str(h.raw_snapshot.get("previous_status") or "active") if had_data else "error"
            h.status_message = "Hentningen blev afbrudt – tryk 'Prøv igen'."
            s.add(h)
            changed = True
    if changed:
        s.commit()


# ----------------------------------------------------------- sammenligning

_run_lock = threading.Lock()


def run_comparison() -> Comparison | None:
    """Ét kald ad gangen. Gemmer en ny Comparison-række."""
    with _run_lock, Session(get_engine()) as s:
        homes = list(s.exec(select(Home).where(Home.status == "active").order_by(col(Home.id))))
        ids = [h.id for h in homes if h.id is not None]
        if len(homes) < 2:
            row = Comparison(home_ids=ids, headline="", observations=[])
        else:
            try:
                res = enrich.compare_homes(homes)
            except Exception:  # noqa: BLE001
                log.exception("Sammenligning fejlede")
                return None
            row = Comparison(
                home_ids=ids, headline=res.headline, observations=[o.model_dump() for o in res.observations]
            )
        s.add(row)
        s.commit()
        s.refresh(row)
        return row


def too_many_adds(s: Session) -> bool:
    from .models import AddLog

    since = utcnow() - timedelta(days=1)
    n = len(s.exec(select(AddLog).where(AddLog.created_at > since)).all())
    return n >= get_settings().max_adds_per_day
