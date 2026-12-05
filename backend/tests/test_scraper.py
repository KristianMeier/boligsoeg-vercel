import gzip
from pathlib import Path

import pytest

from app import scraper

FX = Path(__file__).parent / "fixtures"
URL = "https://www.boligsiden.dk/adresse/vandtaarnsvej-38-2860-soeborg"


def test_parse_payload_picks_own_home_not_similar():
    res = scraper.parse_payload((FX / "vandtaarnsvej-38.html").read_text(encoding="utf-8"), URL)
    assert res is not None
    f = res.fields
    assert f["price"] == 6495000  # ikke "lignende bolig" (4.995.000)
    assert f["housing_area"] == 112
    assert f["weighted_area"] == 113.25
    assert f["lot_area"] == 414
    assert f["rooms"] == 4 and f["toilets"] == 1
    assert f["year_built"] == 1956
    assert f["energy_label"] == "C"
    assert f["monthly_expense"] == 4528 and f["down_payment"] == 325000
    assert f["days_on_market"] == 99
    assert f["lat"] == 55.737392 and f["lon"] == 12.502246
    assert f["property_type"] == "Rækkehus"
    assert (f["address"], f["postal_code"], f["city"]) == ("Vandtårnsvej 38", "2860", "Søborg")
    assert f["realtor"] == "Eksempel Mægler"
    assert res.complete


def test_payload_without_own_home_returns_none():
    page = (FX / "kun-lignende.html").read_text(encoding="utf-8")
    assert (
        scraper.parse_payload(page, "https://www.boligsiden.dk/adresse/elletoften-8-2800-kongens-lyngby")
        is None
    )


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("4.840.000", 4840000),
        ("113.25", 113.25),
        ("113,25", 113.25),
        ("4.528", 4528),
        ("414", 414),
        (None, None),
        ("x", None),
    ],
)
def test_parse_number(raw, expected):
    assert scraper.parse_number(raw) == expected


def test_normalize_energy():
    assert scraper.normalize_energy("c") == "C"
    assert scraper.normalize_energy("a2020") == "A2020"
    assert scraper.normalize_energy("unknown") is None


def test_scrape_uses_http_when_complete(monkeypatch):
    monkeypatch.setattr(
        scraper, "fetch_html", lambda u: (FX / "vandtaarnsvej-38.html").read_text(encoding="utf-8")
    )
    monkeypatch.setattr(scraper, "fetch_browser", lambda u: pytest.fail("browser skulle ikke bruges"))
    assert scraper.scrape(URL).fields["price"] == 6495000


def test_scrape_falls_back_to_browser(monkeypatch):
    page = (FX / "kun-lignende.html").read_text(encoding="utf-8")
    text = (FX / "real-vandtaarnsvej-38-2860-soeborg.txt").read_text(encoding="utf-8")
    monkeypatch.setattr(scraper, "fetch_html", lambda u: page)
    monkeypatch.setattr(scraper, "fetch_browser", lambda u: (page, text))
    monkeypatch.setattr(scraper, "geocode", lambda a, z: (55.737, 12.502))
    res = scraper.scrape(URL)
    assert res.used_browser and res.fields["price"] == 6495000
    # koordinater må aldrig komme fra en 'lignende bolig' (55.78), men fra geokodning
    assert res.fields["lat"] == 55.737 and res.raw["coordinates_from"] == "dawa"


def test_scrape_gone(monkeypatch):
    def gone(u):
        raise scraper.HomeGone("væk")

    monkeypatch.setattr(scraper, "fetch_html", gone)
    with pytest.raises(scraper.HomeGone):
        scraper.scrape(URL)


# ------------------------------------------------ ægte sider (gemt med scripts/save_fixtures.py)

SLUGS = [
    "vandtaarnsvej-38-2860-soeborg",
    "pilevaenget-6-2800-kongens-lyngby",
    "moellestien-17-2800-kongens-lyngby",
    "elletoften-8-2800-kongens-lyngby",
    "aeblegaarden-21-2800-kongens-lyngby",
    "peder-hesselsvej-30-2880-bagsvaerd",
    "graevlingestien-23a-2880-bagsvaerd",
]


def real(slug: str) -> tuple[str, str, str]:
    html = gzip.open(FX / f"real-{slug}.html.gz", "rt", encoding="utf-8").read()
    text = (FX / f"real-{slug}.txt").read_text(encoding="utf-8")
    return html, text, f"https://www.boligsiden.dk/adresse/{slug}"


def test_real_vandtaarnsvej_matches_expected_values():
    html, _, url = real("vandtaarnsvej-38-2860-soeborg")
    res = scraper.parse_payload(html, url)
    assert res and res.status == "active" and res.complete
    f = res.fields
    assert (f["price"], f["housing_area"], f["weighted_area"], f["lot_area"]) == (6495000, 112, 113.25, 414)
    assert (f["rooms"], f["toilets"], f["year_built"], f["energy_label"]) == (4, 1, 1956, "C")
    assert (f["monthly_expense"], f["down_payment"], f["public_valuation"]) == (4528, 325000, 4840000)
    assert f["days_on_market"] == 99 and f["lat"] == 55.737392 and f["lon"] == 12.502246
    assert f["original_price"] == 6995000 and f["property_type"] == "Rækkehus"
    assert (f["address"], f["postal_code"], f["city"]) == ("Vandtårnsvej 38", "2860", "Søborg")
    assert f["realtor"] == "danbolig Søborg"


@pytest.mark.parametrize("slug", SLUGS)
def test_real_payload_agrees_with_visible_text(slug):
    """Payload (JSON) og synlig tekst er to uafhængige kilder – de skal give samme tal."""
    html, text, url = real(slug)
    payload = scraper.parse_payload(html, url)
    assert payload is not None and payload.complete
    txt = scraper.parse_text(text, html, url)
    shared = [
        "price",
        "housing_area",
        "weighted_area",
        "lot_area",
        "monthly_expense",
        "down_payment",
        "days_on_market",
        "rooms",
        "toilets",
        "year_built",
        "public_valuation",
        "original_price",
        "address",
        "postal_code",
        "city",
        "energy_label",
    ]
    for k in shared:
        assert payload.fields.get(k) == txt.fields.get(k), (slug, k, payload.fields.get(k), txt.fields.get(k))
    assert txt.fields["nearest_school"] and txt.fields["nearest_school_m"] > 0
    assert 55.6 < payload.fields["lat"] < 55.9 and 12.3 < payload.fields["lon"] < 12.7


def test_real_text_extras():
    _, text, url = real("vandtaarnsvej-38-2860-soeborg")
    t = scraper.parse_text(text, "", url)
    assert t.fields["nearest_school"] == "Buddinge Skole" and t.fields["nearest_school_m"] == 464
    assert "højere end gns" in (t.area_stats or "")
    _, text2, url2 = real("aeblegaarden-21-2800-kongens-lyngby")
    assert scraper.parse_text(text2, "", url2).fields["open_house"].startswith("Åbent hus d. 6/12")


def test_real_browser_path_end_to_end(monkeypatch):
    html, text, url = real("vandtaarnsvej-38-2860-soeborg")
    monkeypatch.setattr(scraper, "_http_blocked_until", 0.0)
    monkeypatch.setattr(scraper, "fetch_html", lambda u: (_ for _ in ()).throw(scraper.ScrapeError("403")))
    monkeypatch.setattr(scraper, "fetch_browser", lambda u: (html, text))
    res = scraper.scrape(url)
    assert (
        res.used_browser
        and res.fields["lat"] == 55.737392
        and res.fields["nearest_school"] == "Buddinge Skole"
    )


def test_fetch_browser_uses_render_endpoint(monkeypatch):
    import httpx

    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "render_url", "https://x.test/api/render")
    monkeypatch.setattr(s, "render_secret", "hemmelig")
    monkeypatch.setattr(s, "scrape_min_interval_s", 0)
    seen = {}

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, body=json, secret=headers["x-render-secret"])
        return httpx.Response(
            200, json={"html": "<main>x</main>", "text": "x"}, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(scraper.httpx, "post", fake_post)
    assert scraper.fetch_browser("https://www.boligsiden.dk/adresse/a") == ("<main>x</main>", "x")
    assert seen["secret"] == "hemmelig" and seen["body"]["url"].endswith("/a")

    monkeypatch.setattr(
        scraper.httpx, "post", lambda *a, **k: httpx.Response(410, request=httpx.Request("POST", "u"))
    )
    with pytest.raises(scraper.HomeGone):
        scraper.fetch_browser("https://www.boligsiden.dk/adresse/a")


def test_postgres_url_normalized():
    from app.db import normalize_url

    assert normalize_url("postgres://u:p@h/db?sslmode=require").startswith("postgresql+psycopg://u:p@h/db")
    assert normalize_url("sqlite:///x.db") == "sqlite:///x.db"


@pytest.mark.parametrize("fx", sorted(p.name for p in FX.glob("real-*.txt")))
def test_from_pasted_full_page(fx, monkeypatch):
    """Hel-side-kopi (menu foran, 'lignende boliger' bagefter) giver samme kernefelter som main-teksten."""
    monkeypatch.setattr(scraper, "geocode", lambda a, z: (55.7, 12.5))
    slug = fx.removeprefix("real-").removesuffix(".txt")
    url = f"https://www.boligsiden.dk/adresse/{slug}"
    main = (FX / fx).read_text(encoding="utf-8")
    pasted = (
        "Boligsiden\nKøb\nSælg\n" * 30 + main + "\nLignende boliger\nAndenvej 1\n2800 Lyngby\n9.999.999 kr.\n"
    )
    want = scraper.parse_text(main).fields
    got = scraper.from_text(url, pasted).fields
    for k in ("price", "housing_area", "postal_code", "rooms"):
        assert got.get(k) == want.get(k), k
    assert got["lat"] == 55.7


def test_from_text_without_price_fails():
    with pytest.raises(scraper.ScrapeError, match="pris og boligareal"):
        scraper.from_text("https://www.boligsiden.dk/adresse/a-1-2800-x", "intet brugbart her " * 10)
