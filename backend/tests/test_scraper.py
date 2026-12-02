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


def test_parse_text_labels():
    res = scraper.parse_text(
        (FX / "vandtaarnsvej-38.txt").read_text(encoding="utf-8"), '<svg title="Energimærke C">', URL
    )
    f = res.fields
    assert f["price"] == 6495000
    assert f["housing_area"] == 112 and f["weighted_area"] == 113.25 and f["lot_area"] == 414
    assert f["public_valuation"] == 4840000
    assert f["monthly_expense"] == 4528 and f["down_payment"] == 325000
    assert f["days_on_market"] == 99
    assert f["energy_label"] == "C"
    assert f["nearest_school"] == "Søborg Skole" and f["nearest_school_m"] == 650
    assert f["original_price"] == 6795000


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
    text = (FX / "vandtaarnsvej-38.txt").read_text(encoding="utf-8")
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
