from app import scraper, service
from app.scraper import ScrapeResult

URL = "https://www.boligsiden.dk/adresse/vandtaarnsvej-38-2860-soeborg"
FIELDS = dict(
    price=6495000,
    housing_area=112,
    weighted_area=113.25,
    lot_area=414,
    rooms=4,
    toilets=1,
    year_built=1956,
    energy_label="C",
    public_valuation=4840000,
    original_price=6795000,
    lat=55.737392,
    lon=12.502246,
    address="Vandtårnsvej 38",
    postal_code="2860",
    city="Søborg",
)


def fake_scrape(monkeypatch, **over):
    monkeypatch.setattr(scraper, "scrape", lambda url: ScrapeResult(fields={**FIELDS, **over}))


def add_sync(c, url=URL):
    """Kør baggrundsjobbet synkront."""
    r = c.post("/api/homes", json={"url": url})
    assert r.status_code == 202, r.text
    service.process_home(r.json()["id"])
    return r.json()["id"]


def test_requires_login(client):
    assert client.get("/api/homes").status_code == 401
    assert client.post("/api/homes", json={"url": URL}).status_code == 401
    assert client.post("/api/login", json={"password": "forkert"}).status_code == 401
    assert client.get("/api/health").status_code == 200


def test_login_sets_httponly_cookie(client):
    r = client.post("/api/login", json={"password": "hemmeligt"})
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/api/homes").status_code == 200
    client.post("/api/logout")
    assert client.get("/api/homes").status_code == 401


def test_invalid_and_duplicate_links(authed, monkeypatch, fake_ai):
    for bad in [
        "https://example.com/adresse/x",
        "http://www.boligsiden.dk/adresse/x",
        "tekst",
        "https://evil.com/?u=https://www.boligsiden.dk/adresse/x",
    ]:
        r = authed.post("/api/homes", json={"url": bad})
        assert r.status_code == 422 and "Boligsiden" in r.json()["detail"]
    fake_scrape(monkeypatch)
    add_sync(authed)
    r = authed.post("/api/homes", json={"url": URL + "?utm=1"})
    assert r.status_code == 409 and "allerede" in r.json()["detail"]


def test_add_enrich_and_derived(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    hid = add_sync(authed)
    h = authed.get(f"/api/homes/{hid}").json()
    assert h["status"] == "active"
    assert h["price_per_m2"] == 57351  # 6.495.000 / 113,25
    assert h["price_drop_pct"] == 4.4
    assert h["price_to_valuation"] == round(6495000 / 4840000, 3)
    assert h["nearest_stog"] == "Kildebakke"
    assert h["ai_summary"] == "Fin bolig" and h["ai_highlights"] == ["a"]
    assert "raw_snapshot" not in h
    row = service.run_comparison()  # kun 1 bolig -> tom sammenligning
    assert row is not None and row.headline == ""


def test_home_saved_even_if_claude_fails(authed, monkeypatch):
    from app import enrich

    fake_scrape(monkeypatch)
    monkeypatch.setattr(
        enrich, "enrich_home", lambda *a, **k: (_ for _ in ()).throw(enrich.EnrichError("nej"))
    )
    h = authed.get(f"/api/homes/{add_sync(authed)}").json()
    assert h["status"] == "active" and h["ai_summary"] == ""


def test_scrape_error_sets_error_status(authed, monkeypatch, fake_ai):
    def boom(url):
        raise scraper.ScrapeError("Kunne ikke finde pris og areal på siden.")

    monkeypatch.setattr(scraper, "scrape", boom)
    h = authed.get(f"/api/homes/{add_sync(authed)}").json()
    assert h["status"] == "error" and "pris" in h["status_message"]


def test_patch_ratings_note_and_delete(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    hid = add_sync(authed)
    r = authed.patch(f"/api/homes/{hid}", json={"rating_a": 4, "note": "Dejlig have"})
    assert r.json()["rating_a"] == 4 and r.json()["note"] == "Dejlig have"
    r = authed.patch(f"/api/homes/{hid}", json={"rating_b": 2})
    assert r.json()["rating_a"] == 4 and r.json()["rating_b"] == 2  # rører ikke A
    assert authed.patch(f"/api/homes/{hid}", json={"rating_a": 9}).status_code == 422
    assert authed.patch(f"/api/homes/{hid}", json={"rating_a": None}).json()["rating_a"] is None
    assert authed.delete(f"/api/homes/{hid}").status_code == 204
    assert authed.get(f"/api/homes/{hid}").status_code == 404


def test_refresh_keeps_data_when_scrape_fails(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    hid = add_sync(authed)
    r = authed.post(f"/api/homes/{hid}/refresh")
    assert r.status_code == 202 and r.json()["status"] == "pending"
    monkeypatch.setattr(scraper, "scrape", lambda u: (_ for _ in ()).throw(scraper.ScrapeError("nede")))
    service.process_home(hid, "active")
    h = authed.get(f"/api/homes/{hid}").json()
    assert h["status"] == "active" and h["price"] == 6495000 and "nede" in h["status_message"]


def test_sold_when_gone(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    hid = add_sync(authed)
    monkeypatch.setattr(scraper, "scrape", lambda u: (_ for _ in ()).throw(scraper.HomeGone("væk")))
    service.process_home(hid)
    h = authed.get(f"/api/homes/{hid}").json()
    assert h["status"] == "removed" and h["price"] == 6495000


def test_rate_limit(authed, monkeypatch, fake_ai):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_adds_per_day", 2)
    for i in range(2):
        assert (
            authed.post(
                "/api/homes", json={"url": f"https://www.boligsiden.dk/adresse/a-{i}-2800-x"}
            ).status_code
            == 202
        )
    r = authed.post("/api/homes", json={"url": "https://www.boligsiden.dk/adresse/a-9-2800-x"})
    assert r.status_code == 429


def test_comparison_and_stations(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    add_sync(authed)
    monkeypatch.setattr(scraper, "scrape", lambda u: ScrapeResult(fields={**FIELDS, "price": 5000000}))
    add_sync(authed, "https://www.boligsiden.dk/adresse/pilevaenget-6-2800-kongens-lyngby")
    service.run_comparison()
    c = authed.get("/api/comparison").json()
    assert c["headline"] == "Konklusion" and len(c["home_ids"]) == 2
    assert len(authed.get("/api/stations").json()) >= 12
    assert len(authed.get("/api/homes").json()) == 2


def test_spa_does_not_shadow_api(authed):
    assert authed.get("/api/findes-ikke").status_code == 404


def test_process_endpoint_runs_once(authed, monkeypatch, fake_ai):
    calls = []
    monkeypatch.setattr(scraper, "scrape", lambda u: calls.append(u) or ScrapeResult(fields=dict(FIELDS)))
    hid = authed.post("/api/homes", json={"url": URL}).json()["id"]
    r = authed.post(f"/api/homes/{hid}/process")
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["ai_summary"] == "Fin bolig"
    assert authed.post(f"/api/homes/{hid}/process").json()["status"] == "active"
    assert len(calls) == 1


def test_refresh_then_process_restores_previous_status(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    hid = add_sync(authed)
    authed.post(f"/api/homes/{hid}/refresh")
    monkeypatch.setattr(scraper, "scrape", lambda u: (_ for _ in ()).throw(scraper.ScrapeError("nede")))
    h = authed.post(f"/api/homes/{hid}/process").json()
    assert h["status"] == "active" and "nede" in h["status_message"]


def test_stale_pending_is_released(authed, monkeypatch):
    from app.config import get_settings

    hid = authed.post("/api/homes", json={"url": URL}).json()["id"]
    monkeypatch.setattr(get_settings(), "pending_timeout_s", -1)
    h = next(x for x in authed.get("/api/homes").json() if x["id"] == hid)
    assert h["status"] == "error" and "afbrudt" in h["status_message"]


def test_comparison_run_endpoint(authed, monkeypatch, fake_ai):
    fake_scrape(monkeypatch)
    add_sync(authed)
    add_sync(authed, "https://www.boligsiden.dk/adresse/pilevaenget-6-2800-kongens-lyngby")
    assert authed.post("/api/comparison/run").json()["headline"] == "Konklusion"


def test_home_from_pasted_text(authed, monkeypatch, fake_ai):
    monkeypatch.setattr(
        scraper, "scrape", lambda u: (_ for _ in ()).throw(scraper.ScrapeError(scraper.BLOCKED_MSG))
    )
    monkeypatch.setattr(scraper, "geocode", lambda a, z: (55.73, 12.50))
    hid = authed.post("/api/homes", json={"url": URL}).json()["id"]
    h = authed.post(f"/api/homes/{hid}/process").json()
    assert h["status"] == "error" and "Ctrl+A" in h["status_message"]
    text = "Vandtårnsvej 38\n2860 Søborg\n6.495.000 kr.\nBoligareal: 112 m²\n4 værelser\n"
    h = authed.post(f"/api/homes/{hid}/text", json={"text": text}).json()
    assert h["status"] == "active" and h["price"] == 6495000 and h["ai_summary"] == "Fin bolig"
    assert authed.post(f"/api/homes/{hid}/text", json={"text": "kort"}).status_code == 422


def test_open_mode_without_password(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "app_password", "")
    assert client.get("/api/session").json() == {"ok": True, "open": True}
    assert client.get("/api/homes").status_code == 200
