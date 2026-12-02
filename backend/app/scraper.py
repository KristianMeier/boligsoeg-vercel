"""Hent og parse en bolig fra Boligsiden.

Boligsiden er en Next.js-app: data ligger i det indlejrede RSC-payload som JSON med
escapede citationstegn. Vi finder det JSON-objekt, hvis slug matcher URL'en, så
"lignende boliger" aldrig forveksles med den rigtige bolig. Mangler payloadet felter,
falder vi tilbage til en headless browser og læser den synlige tekst.
"""

from __future__ import annotations

import html as htmllib
import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from .config import get_settings

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
TIMEOUT = 20.0

PROPERTY_TYPES = {
    "terraced house": "Rækkehus",
    "villa": "Villa",
    "condo": "Ejerlejlighed",
    "cooperative": "Andelsbolig",
    "farm": "Landejendom",
    "hobby farm": "Landejendom",
    "full year plot": "Helårsgrund",
    "holiday house": "Fritidshus",
    "holiday plot": "Fritidsgrund",
    "villa apartment": "Villalejlighed",
}


class ScrapeError(Exception):
    """Siden kunne ikke hentes eller læses."""


class HomeGone(ScrapeError):
    """Siden findes ikke længere (404/410)."""


@dataclass
class ScrapeResult:
    fields: dict[str, Any] = field(default_factory=dict)
    status: str = "active"
    description: str | None = None
    area_stats: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    used_browser: bool = False

    @property
    def complete(self) -> bool:
        f = self.fields
        return bool(f.get("price") and f.get("housing_area") and f.get("lat") and f.get("lon"))


# ---------------------------------------------------------------- hjælpere


def slug_from_url(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1]


def parse_number(s: str | None) -> float | None:
    """Dansk/engelsk talformat -> float. '4.840.000' -> 4840000, '113.25' -> 113.25, '113,25' -> 113.25."""
    if s is None:
        return None
    s = re.sub(r"[^\d.,]", "", str(s))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif "." in s and re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _int(v: Any) -> int | None:
    n = parse_number(v) if isinstance(v, str) else v
    if n is None or isinstance(n, bool):
        return None
    try:
        return int(round(float(n)))
    except (TypeError, ValueError):
        return None


def _float(v: Any) -> float | None:
    n = parse_number(v) if isinstance(v, str) else v
    if n is None or isinstance(n, bool):
        return None
    try:
        return float(n)
    except (TypeError, ValueError):
        return None


def normalize_energy(v: Any) -> str | None:
    if not isinstance(v, str):
        return None
    m = re.fullmatch(r"\s*([a-gA-G])(2010|2015|2020)?\s*", v)
    return (m.group(1).upper() + (m.group(2) or "")) if m else None


def unescape_rsc(page: str) -> str:
    return page.replace('\\"', '"').replace("\\u0026", "&").replace("\\/", "/")


_decoder = json.JSONDecoder()


def enclosing_objects(text: str, pos: int, max_back: int = 80_000, max_levels: int = 10) -> list[dict]:
    """JSON-objekter der omslutter position `pos`, inderst først."""
    out: list[dict] = []
    floor = max(0, pos - max_back)
    i = pos
    while len(out) < max_levels:
        i = text.rfind("{", floor, i)
        if i == -1:
            break
        try:
            obj, end = _decoder.raw_decode(text, i)
        except ValueError:
            continue
        if end > pos and isinstance(obj, dict):
            out.append(obj)
    return out


def flatten(obj: Any) -> dict[str, Any]:
    """Bredde-først: ydre nøgler vinder over indre. Værdier kan være hvad som helst."""
    flat: dict[str, Any] = {}
    queue: list[Any] = [obj]
    while queue:
        cur = queue.pop(0)
        if isinstance(cur, dict):
            for k, v in cur.items():
                flat.setdefault(k, v)
                if isinstance(v, (dict, list)):
                    queue.append(v)
        elif isinstance(cur, list):
            queue.extend(x for x in cur if isinstance(x, (dict, list)))
    return flat


def _contains_string(obj: Any, needle: str) -> bool:
    if isinstance(obj, str):
        return needle in obj and len(obj) < 400
    if isinstance(obj, dict):
        return any(_contains_string(v, needle) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_string(v, needle) for v in obj)
    return False


def find_case_object(text: str, slug: str) -> dict | None:
    """Find boligens eget objekt (ikke en 'lignende bolig')."""
    for m in re.finditer(r'"priceCash"\s*:\s*\d+', text):
        for obj in enclosing_objects(text, m.start()):
            flat = flatten(obj)
            if "priceCash" in flat and "housingArea" in flat:
                if _contains_string(obj, slug):
                    return obj
                break  # innerste fuldstændige objekt matcher ikke -> anden bolig
    return None


# ---------------------------------------------------------------- payload


def title_address(page: str) -> tuple[str, str, str] | None:
    m = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    if not m:
        m = re.search(r'property="og:title"\s+content="([^"]+)"', page)
    if not m:
        return None
    t = htmllib.unescape(m.group(1)).strip()
    mm = re.match(r"^(?P<a>.+?),\s*(?P<z>\d{4})\s+(?P<c>.+?)(?:\s+[-–|]\s+.*|\s*\|.*)?$", t)
    return (mm["a"].strip(), mm["z"], mm["c"].strip()) if mm else None


def address_from_slug(slug: str) -> tuple[str, str, str] | None:
    m = re.fullmatch(r"(?P<a>.+)-(?P<z>\d{4})-(?P<c>.+)", slug)
    if not m:
        return None
    nice = lambda s: s.replace("-", " ").title()  # noqa: E731
    return nice(m["a"]), m["z"], nice(m["c"])


def _realtor(flat: dict) -> str | None:
    r = flat.get("realtor")
    if isinstance(r, dict):
        return r.get("name") or r.get("displayName")
    return r if isinstance(r, str) else None


def _open_house(flat: dict) -> str | None:
    o = flat.get("openHouse") or flat.get("nextOpenHouse")
    if isinstance(o, str):
        return o
    if isinstance(o, dict):
        a, b = o.get("from") or o.get("start"), o.get("to") or o.get("end")
        return f"{a} – {b}" if a and b else (a or None)
    return None


def fields_from_flat(flat: dict, page: str, slug: str) -> dict[str, Any]:
    f: dict[str, Any] = {
        "price": _int(flat.get("priceCash")),
        "housing_area": _int(flat.get("housingArea")),
        "weighted_area": _float(flat.get("weightedArea")),
        "lot_area": _int(flat.get("lotArea")),
        "rooms": _int(flat.get("numberOfRooms")),
        "toilets": _int(flat.get("numberOfToilets")),
        "year_built": _int(flat.get("yearBuilt")),
        "energy_label": normalize_energy(flat.get("energyLabel")),
        "monthly_expense": _int(flat.get("monthlyExpense")),
        "down_payment": _int(flat.get("downPayment")),
        "public_valuation": _int(flat.get("publicValuation") or flat.get("latestValuation")),
        "days_on_market": _int(flat.get("daysOnMarket")),
        "lat": _float(flat.get("latitude")),
        "lon": _float(flat.get("longitude")),
        "realtor": _realtor(flat),
        "open_house": _open_house(flat),
    }
    at = flat.get("addressType")
    if isinstance(at, str):
        f["property_type"] = PROPERTY_TYPES.get(at.lower(), at.capitalize())
    op = _int(flat.get("initialPrice") or flat.get("originalPrice"))
    if op:
        f["original_price"] = op
    addr = title_address(page) or address_from_slug(slug)
    if addr:
        f["address"], f["postal_code"], f["city"] = addr
    return {k: v for k, v in f.items() if v is not None}


def parse_payload(page: str, url: str) -> ScrapeResult | None:
    slug = slug_from_url(url)
    text = unescape_rsc(page)
    obj = find_case_object(text, slug)
    if obj is None:
        return None
    flat = flatten(obj)
    res = ScrapeResult(fields=fields_from_flat(flat, page, slug))
    desc = flat.get("descriptionBody") or flat.get("description")
    res.description = desc if isinstance(desc, str) else None
    status = str(flat.get("caseStatus") or flat.get("status") or "").lower()
    if status in ("sold", "solgt"):
        res.status = "sold"
    res.raw = {"source": "payload", "case": obj}
    return res


# ---------------------------------------------------------------- tekst (browser-fallback)


def _m(pattern: str, text: str, flags: int = 0) -> re.Match[str] | None:
    return re.search(pattern, text, flags)


def parse_text(text: str, page: str = "", url: str = "") -> ScrapeResult:
    f: dict[str, Any] = {}

    def num(label: str, unit: str, as_float: bool = False) -> None:
        m = _m(label + r"\s*:?\s*([\d.,]+)\s*" + unit, text, re.I)
        if m:
            v = parse_number(m.group(1))
            if v is not None:
                f[key_of[label]] = v if as_float else int(round(v))

    key_of = {
        r"Boligareal": "housing_area",
        r"Vægtet areal": "weighted_area",
        r"Grund": "lot_area",
        r"Ejerudgift": "monthly_expense",
        r"Udbetaling": "down_payment",
        r"Værelser": "rooms",
        r"Toiletter": "toilets",
        r"Opført": "year_built",
    }
    num(r"Boligareal", r"m²")
    num(r"Vægtet areal", r"m²", as_float=True)
    num(r"Grund", r"m²")
    num(r"Ejerudgift", r"kr")
    num(r"Udbetaling", r"kr")
    for lbl, unit in ((r"Værelser", r""), (r"Toiletter", r""), (r"Opført", r"")):
        num(lbl, unit)
    if m := _m(r"Offentlig vurdering\s*\d{4}\s*:?\s*([\d.]+)\s*kr", text, re.I):
        f["public_valuation"] = int(parse_number(m.group(1)) or 0) or None
    if m := _m(r"Til salg i alt\s*:?\s*(\d+)\s*dag", text, re.I):
        f["days_on_market"] = int(m.group(1))
    if (m := _m(r"(?:Kontantpris|Pris)\s*:?\s*([\d.]{5,})\s*kr", text, re.I)) or (
        m := _m(r"^\s*([\d.]{7,})\s*kr\.?\s*$", text, re.M)
    ):
        f["price"] = int(parse_number(m.group(1)) or 0) or None
    if m := _m(r"Mægler\s*:?\s*([^\n]+)", text):
        f["realtor"] = m.group(1).strip()
    if m := _m(r"Nærmeste skole\s*:?\s*(.+?)\s+([\d.,]+)\s*(km|m)\b", text, re.I):
        f["nearest_school"] = m.group(1).strip()
        d = parse_number(m.group(2)) or 0
        f["nearest_school_m"] = int(d * 1000) if m.group(3).lower() == "km" else int(d)
    if m := _m(r"Åbent hus\s*:?\s*([^\n]+)", text, re.I):
        f["open_house"] = m.group(1).strip()
    if m := _m(r'title="Energimærke\s+([A-G]\d{0,4})"', page):
        f["energy_label"] = normalize_energy(m.group(1))
    # Prishistorik: første udbudspris = sidste tal i sektionen (nyeste først)
    if h := _m(r"Boligens historie(.*)", text, re.S | re.I):
        prices = [int(parse_number(p) or 0) for p in re.findall(r"([\d.]{6,})\s*kr", h.group(1))]
        prices = [p for p in prices if p]
        if len(prices) >= 2:
            f["original_price"] = prices[-1]
    if url:
        addr = title_address(page) or address_from_slug(slug_from_url(url))
        if addr:
            f["address"], f["postal_code"], f["city"] = addr
    res = ScrapeResult(fields={k: v for k, v in f.items() if v is not None}, used_browser=True)
    if re.search(r"ikke længere til salg|\bsolgt\b", text[:3000], re.I):
        res.status = "sold"
    stats = _m(r"([^\n]*pris[^\n]*(?:højere|lavere)[^\n]*gns[^\n]*)", text, re.I)
    res.area_stats = stats.group(1).strip() if stats else None
    res.raw = {"source": "text", "text": text[:20000]}
    return res


def merge(primary: ScrapeResult | None, secondary: ScrapeResult) -> ScrapeResult:
    if primary is None:
        return secondary
    fields = {**secondary.fields, **primary.fields}
    out = ScrapeResult(
        fields=fields,
        status=primary.status,
        description=primary.description,
        area_stats=secondary.area_stats or primary.area_stats,
        raw={"payload": primary.raw, "text": secondary.raw},
        used_browser=secondary.used_browser,
    )
    if secondary.status != "active" and primary.status == "active":
        out.status = secondary.status
    out.description = primary.description or secondary.description
    return out


# ---------------------------------------------------------------- hentning

_lock = threading.Lock()
_last_request = 0.0


def _throttle() -> None:
    global _last_request
    with _lock:
        wait = _last_request + get_settings().scrape_min_interval_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def fetch_html(url: str) -> str:
    _throttle()
    try:
        r = httpx.get(
            url,
            headers={"User-Agent": UA, "Accept-Language": "da-DK,da;q=0.9"},
            timeout=TIMEOUT,
            follow_redirects=True,
        )
    except httpx.HTTPError as exc:
        raise ScrapeError(f"Kunne ikke hente siden: {exc}") from exc
    if r.status_code in (404, 410):
        raise HomeGone("Boligen findes ikke længere på Boligsiden.")
    if r.status_code >= 400:
        raise ScrapeError(f"Boligsiden svarede {r.status_code}.")
    return r.text


def fetch_browser(url: str) -> tuple[str, str]:
    """Returnerer (html, main.innerText) via headless Chromium."""
    from playwright.sync_api import sync_playwright

    _throttle()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(user_agent=UA, locale="da-DK")
            page.goto(url, timeout=int(TIMEOUT * 1000), wait_until="domcontentloaded")
            page.wait_for_selector("main", timeout=int(TIMEOUT * 1000))
            page.wait_for_timeout(1500)
            return page.content(), page.inner_text("main")
        finally:
            browser.close()


def scrape(url: str) -> ScrapeResult:
    result: ScrapeResult | None = None
    try:
        page = fetch_html(url)
        result = parse_payload(page, url)
    except HomeGone:
        raise
    except ScrapeError:
        page = ""
    if result and result.complete:
        return result
    try:
        html, text = fetch_browser(url)
    except HomeGone:
        raise
    except Exception as exc:  # noqa: BLE001
        if result and result.fields.get("price") and result.fields.get("housing_area"):
            _ensure_coordinates(result)
            return result  # delvis data er bedre end ingenting
        raise ScrapeError(f"Kunne ikke læse boligen ({exc}).") from exc
    browser_payload = parse_payload(html, url)
    merged = merge(merge(result, browser_payload) if browser_payload else result, parse_text(text, html, url))
    if not (merged.fields.get("price") and merged.fields.get("housing_area")):
        raise ScrapeError("Kunne ikke finde pris og areal på siden.")
    _ensure_coordinates(merged)
    return merged


def geocode(address: str, postal_code: str) -> tuple[float, float] | None:
    """Fallback: Danmarks Adressers API (DAWA). Returnerer (lat, lon)."""
    try:
        r = httpx.get(
            "https://api.dataforsyningen.dk/adresser",
            params={"q": f"{address} {postal_code}", "struktur": "mini", "per_side": 1},
            timeout=10,
        )
        r.raise_for_status()
        rows = r.json()
        return (float(rows[0]["y"]), float(rows[0]["x"])) if rows else None
    except Exception:  # noqa: BLE001
        return None


def _ensure_coordinates(res: ScrapeResult) -> None:
    f = res.fields
    if (f.get("lat") is None or f.get("lon") is None) and f.get("address") and f.get("postal_code"):
        if pos := geocode(f["address"], f["postal_code"]):
            f["lat"], f["lon"] = pos
            res.raw["coordinates_from"] = "dawa"
