# Boligjagt

Fælles webapp til to personer, der leder efter bolig. Indsæt et link fra Boligsiden → appen henter data,
får Claude til at vurdere boligen og viser alle boliger på kort og i en sorterbar sammenligningstabel.

Stack: FastAPI + SQLModel/SQLite · Anthropic SDK · Angular 22 (signals) · MapLibre/OpenFreeMap · én Docker-container.

## Kør lokalt

```bash
cp .env.example .env          # udfyld ANTHROPIC_API_KEY og APP_PASSWORD

# backend (Python 3.12+)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]' && playwright install chromium   # eller CHROMIUM_PATH=/sti/til/chromium
uvicorn app.main:app --reload --port 8000

# frontend (nyt terminalvindue) – proxy /api til backend
cd frontend && npm ci && npx ng serve --proxy-config proxy.conf.json
```

## Docker

```bash
docker build -t boligjagt .
docker run --env-file .env -p 8000:8000 -v boligjagt-data:/data boligjagt
```

Åbn http://localhost:8000. Databasen ligger i volumen `/data`. Dockerfilen kører `scripts/update_stations.py`
ved build (Overpass); fejler det, bruges den medfølgende `data/stations.json`. Appen kalder aldrig Overpass i runtime.

## Deploy (Render / Railway / Fly.io)

Deploy Dockerfilen. Sæt miljøvariablerne `ANTHROPIC_API_KEY`, `APP_PASSWORD` (og gerne `SESSION_SECRET`),
og montér en persistent disk på `/data` – ellers mistes boliger ved hver deploy. Platformens `PORT` respekteres.
Kør kun én instans (SQLite). Tilføjelser er begrænset til 30 pr. døgn for at beskytte API-nøglen.

## Test og kvalitet

```bash
cd backend && pytest && ruff check . && mypy app
cd frontend && npm test && npm run lint && npm run build && npm run e2e   # e2e kræver build; CHROMIUM_PATH kan pege på egen Chromium
```

## Vigtigt at vide

- **Boligsiden ligger bag Cloudflare.** Almindelig HTTP-hentning får 403 ("Just a moment…") fra datacenter-IP'er, så appen
  husker det i en time og går direkte til headless Chromium (4–8 s pr. bolig). Det virkede fra udviklingsmiljøet, men
  Cloudflare kan behandle andre hosting-IP'er anderledes – test på jeres hosting. Appen forsøger ikke at omgå beskyttelsen
  ud over at åbne siden som en almindelig browser.
- **Fixtures er ægte.** `tests/fixtures/real-*.html.gz` / `.txt` er gemt med `python scripts/save_fixtures.py` (1 side ad
  gangen, 2 s pause). Testene krydstjekker payload-parseren mod den synlige tekst for alle 7 boliger. Genhent, hvis
  Boligsiden ændrer format. Bemærk at åbent hus kun er set som tekst, så payload-stien udfylder det ikke.
- `days_on_market` er "Til salg i alt" (`timeOnMarket.total.days`), ikke dage hos nuværende mægler (Elletoften: 633 vs. 280).
- Offentlig vurdering er den foreløbige 2024-vurdering (`preliminaryPropertyValuation2024`), og første udbudspris er
  den nyeste "Udbudt til salg" i prishistorikken.
- Mangler koordinater, slås de op via DAWA (Danmarks Adresser); de tages aldrig fra "lignende boliger".
- Tjek Boligsidens vilkår for automatiseret hentning. Appen henter én side ad gangen (min. 2 s mellem kald) og kun til privat brug.
- Claude-kald fejler blødt: boligen gemmes, og UI viser "Vurdering mangler – prøv igen".
- Afstande til stationer er fugleflugt.
