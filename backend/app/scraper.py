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
BLOCKED_MSG = (
    "Boligsiden blokerede automatisk hentning. "
    "Åbn boligen, kopiér hele siden (Ctrl+A, Ctrl+C) og indsæt teksten her."
)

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


def _coords(flat: dict) -> tuple[float | None, float | None]:
    c = flat.get("coordinates")
    if isinstance(c, dict) and c.get("lat") is not None and c.get("lon") is not None:
        return _float(c["lat"]), _float(c["lon"])
    return _float(flat.get("latitude")), _float(flat.get("longitude"))


def _address_parts(addr: Any) -> tuple[str, str, str] | None:
    """Fra case.address: roadName, houseNumber, floor, door, zipCode, cityName."""
    if not isinstance(addr, dict) or not addr.get("roadName"):
        return None
    street = f"{addr['roadName']} {addr.get('houseNumber') or ''}".strip()
    floor, door = addr.get("floor"), addr.get("door")
    extra = " ".join(
        x for x in (f"{floor}." if isinstance(floor, str) and floor.isdigit() else floor, door) if x
    )
    if extra:
        street += f", {extra}"
    return street, str(addr.get("zipCode") or ""), str(addr.get("cityName") or "")


def _days_total(flat: dict) -> int | None:
    """'Til salg i alt' (alle mæglere/annonceringer) – ellers dage hos nuværende mægler."""
    tom = flat.get("timeOnMarket")
    total = ((tom or {}).get("total") or {}).get("days") if isinstance(tom, dict) else None
    listed = flat.get("daysListed")
    listed = listed.get("days") if isinstance(listed, dict) else None
    return _int(total or listed or flat.get("daysOnMarket"))


def fields_from_flat(flat: dict, page: str, slug: str) -> dict[str, Any]:
    lat, lon = _coords(flat)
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
        "public_valuation": _int(flat.get("latestValuation")),
        "days_on_market": _days_total(flat),
        "lat": lat,
        "lon": lon,
        "realtor": _realtor(flat),
        "open_house": _open_house(flat),
    }
    at = flat.get("addressType")
    if isinstance(at, str):
        f["property_type"] = PROPERTY_TYPES.get(at.lower(), at.capitalize())
    addr = _address_parts(flat.get("address")) or title_address(page) or address_from_slug(slug)
    if addr:
        f["address"], f["postal_code"], f["city"] = addr
    return {k: v for k, v in f.items() if v is not None}


def _object_at(text: str, pos: int) -> dict | None:
    try:
        obj, _ = _decoder.raw_decode(text, pos)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def find_public_valuation(text: str, address_id: str) -> int | None:
    """Offentlig vurdering: foreløbig 2024, ellers 2022, ellers gældende."""
    key = f'"publicValuation":{{"addressID":"{address_id}"'
    i = text.find(key)
    obj = _object_at(text, i + len('"publicValuation":')) if i >= 0 else None
    data = (obj or {}).get("valuationData") or {}
    for k in (
        "preliminaryPropertyValuation2024",
        "preliminaryPropertyValuation2022",
        "applicablePropertyValuation",
    ):
        if data.get(k):
            return _int(data[k])
    return None


def find_original_price(text: str, slug: str) -> int | None:
    """Første udbudspris i den aktuelle annoncering: nyeste 'open'-begivenhed på boligens adresse."""
    for m in re.finditer(r'"events":\[', text):
        for obj in enclosing_objects(text, m.start(), max_back=40_000, max_levels=3):
            if obj.get("slug") == slug and isinstance(obj.get("events"), list):
                opens = sorted(
                    (e for e in obj["events"] if isinstance(e, dict) and e.get("type") == "open"),
                    key=lambda e: e.get("at", ""),
                    reverse=True,
                )
                return _int(opens[0].get("price")) if opens else None
    return None


def parse_payload(page: str, url: str) -> ScrapeResult | None:
    slug = slug_from_url(url)
    text = unescape_rsc(page)
    obj = find_case_object(text, slug)
    if obj is None:
        return None
    flat = flatten(obj)
    res = ScrapeResult(fields=fields_from_flat(flat, page, slug))
    raw_addr = flat.get("address")
    addr: dict[str, Any] = raw_addr if isinstance(raw_addr, dict) else {}
    if addr.get("addressID") and (v := find_public_valuation(text, addr["addressID"])):
        res.fields["public_valuation"] = v
    if op := find_original_price(text, slug):
        res.fields["original_price"] = op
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
    """Parser main.innerText (etiketter som "Boligareal: 112 m²", "4 værelser", "Ejerudgift\n4.528 kr/md")."""
    text = text.replace("\xa0", " ").replace("\u202f", " ")
    f: dict[str, Any] = {}

    def grab(pattern: str, key: str, kind: str = "int") -> None:
        m = _m(pattern, text, re.I | re.M)
        if m and (v := parse_number(m.group(1))) is not None:
            f[key] = int(round(v)) if kind == "int" else v

    grab(r"Boligareal\s*:?\s*([\d.,]+)\s*m²", "housing_area")
    grab(r"Vægtet areal\s*:?\s*([\d.,]+)\s*m²", "weighted_area", "float")
    grab(r"Grund\s*:?\s*([\d.,]+)\s*m²", "lot_area")
    grab(r"Ejerudgift\s*:?\s*([\d.,]+)\s*kr", "monthly_expense")
    grab(r"Udbetaling\s*:?\s*([\d.,]+)\s*kr", "down_payment")
    grab(r"Offentlig vurdering\s*\d{4}\s*:?\s*([\d.,]+)\s*kr", "public_valuation")
    grab(r"Til salg i alt\s*:?\s*(\d+)\s*dag", "days_on_market")
    grab(r"^\s*(\d+)\s+værelser?\s*$", "rooms")
    grab(r"^\s*(\d+)\s+toilet(?:ter)?\s*$", "toilets")
    if m := _m(r"^\s*(1[5-9]\d\d|20\d\d)\s*$", text[:1500], re.M):
        f["year_built"] = int(m.group(1))
    if m := _m(r"^\s*([\d.]{7,})\s*kr\.?\s*$", text, re.M):
        f["price"] = int(parse_number(m.group(1)) or 0) or None
    # Adresse: linjen før "2860 Søborg"
    if m := _m(r"^(?P<a>[^\n]+)\n(?P<z>\d{4}) (?P<c>[^\n]+)$", text[:1500], re.M):
        f["address"], f["postal_code"], f["city"] = m["a"].strip(), m["z"], m["c"].strip()
    if m := _m(r"^Åbent hus\s+\S[^\n]*", text[:2500], re.M | re.I):
        f["open_house"] = m.group(0).strip()
    if m := _m(r"Nærmeste skole\s*:?\s*(.+?)\s+([\d.,]+)\s*(km|m)\b", text, re.I):
        f["nearest_school"] = m.group(1).strip()
        d = parse_number(m.group(2)) or 0
        f["nearest_school_m"] = int(d * 1000) if m.group(3).lower() == "km" else int(d)
    elif m := _m(r"Navn\tAfstand[^\n]*\n([^\t\n]+)\t([\d.,]+)\s*(km|m)\b", text):
        # Tabellen "Skoler ... tæt på boligen": første række er den nærmeste
        f["nearest_school"] = m.group(1).strip()
        d = parse_number(m.group(2)) or 0
        f["nearest_school_m"] = int(d * 1000) if m.group(3).lower() == "km" else int(d)
    if m := _m(r'title="Energimærke\s+([A-G]\d{0,4})"', page):
        f["energy_label"] = normalize_energy(m.group(1))
    # Prishistorik (nyeste først): første udbudspris = prisen under den nyeste "Udbudt til salg"
    if h := _m(r"Boligens historie(.*?)(?:Vis hele historikken|Sammenlign boligen)", text, re.S | re.I):
        if o := _m(r"Udbudt[^\n]*\n+\s*([\d.]{6,})\s*kr", h.group(1)):
            f["original_price"] = int(parse_number(o.group(1)) or 0) or None
    res = ScrapeResult(fields={k: v for k, v in f.items() if v is not None}, used_browser=True)
    if re.search(r"ikke længere til salg|\bsolgt\b", text[:600], re.I):
        res.status = "sold"
    stats = re.findall(r"[^\n]*(?:højere|lavere) end gns[^\n]*", text, re.I)
    res.area_stats = " ".join(x.strip() for x in stats[:3]) or None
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
_http_blocked_until = 0.0  # Boligsiden bag Cloudflare: spring ren HTTP over et stykke tid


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
    if r.status_code in (403, 429, 503) or "Just a moment" in r.text[:400]:
        global _http_blocked_until
        _http_blocked_until = time.monotonic() + 3600
        raise ScrapeError(f"Boligsiden afviste almindelig hentning ({r.status_code}).")
    if r.status_code >= 400:
        raise ScrapeError(f"Boligsiden svarede {r.status_code}.")
    return r.text


def fetch_browser(url: str) -> tuple[str, str]:
    """Returnerer (html, main.innerText) via headless Chromium.

    På Vercel kører Chromium i Node-funktionen /api/render; lokalt/Docker bruges Playwright direkte.
    """
    settings = get_settings()
    _throttle()
    if endpoint := settings.render_endpoint:
        try:
            r = httpx.post(
                endpoint,
                json={"url": url},
                headers={"x-render-secret": settings.render_secret},
                timeout=90,
            )
        except httpx.HTTPError as exc:
            raise ScrapeError(f"Browser-tjenesten svarede ikke: {exc}") from exc
        if r.status_code == 410:
            raise HomeGone("Boligen findes ikke længere på Boligsiden.")
        if r.status_code >= 400:
            try:
                detail = str(r.json().get("error", r.text[:200]))
            except ValueError:
                detail = r.text[:200]
            if "status 403" in detail or "øjeblik" in detail.lower() or "moment" in detail.lower():
                raise ScrapeError(BLOCKED_MSG)
            raise ScrapeError(f"Browser-hentning fejlede ({r.status_code}): {detail}")
        data = r.json()
        return data["html"], data["text"]

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"], executable_path=settings.chromium_path or None)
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
    if time.monotonic() >= _http_blocked_until:
        try:
            result = parse_payload(fetch_html(url), url)
        except HomeGone:
            raise
        except ScrapeError:
            pass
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
        if isinstance(exc, ScrapeError) and exc.args and exc.args[0] == BLOCKED_MSG:
            raise
        raise ScrapeError(f"Kunne ikke læse boligen ({exc}).") from exc
    browser_payload = parse_payload(html, url)
    merged = merge(merge(result, browser_payload) if browser_payload else result, parse_text(text, html, url))
    if not (merged.fields.get("price") and merged.fields.get("housing_area")):
        raise ScrapeError("Kunne ikke finde pris og areal på siden.")
    _ensure_coordinates(merged)
    return merged


def from_text(url: str, text: str) -> ScrapeResult:
    """Fallback når Boligsiden blokerer: brugeren har kopieret sidens tekst (Ctrl+A, Ctrl+C) ind."""
    text = text.replace("\r\n", "\n").replace("\xa0", " ")
    slug_addr = address_from_slug(slug_from_url(url))
    # En hel-side-kopi starter med menu/header: start ved adresselinjen, så pris/adresse findes først.
    if slug_addr and (m := re.search(rf"^[^\n]+\n{slug_addr[1]} [^\n]+$", text, re.M)):
        text = text[max(0, m.start() - 200) :]
    res = parse_text(text, "", url)
    f = res.fields
    if not (f.get("price") and f.get("housing_area")):
        raise ScrapeError(
            "Kunne ikke finde pris og boligareal i teksten. Kopiér hele siden (Ctrl+A, Ctrl+C) og prøv igen."
        )
    if slug_addr and (not f.get("address") or f.get("postal_code") != slug_addr[1]):
        f["address"], f["postal_code"], f["city"] = slug_addr
    res.raw["source"] = "pasted"
    _ensure_coordinates(res)
    return res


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
