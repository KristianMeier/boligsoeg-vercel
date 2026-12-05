# Boligjagt

Fælles webapp til to personer, der leder efter bolig. Indsæt et link fra Boligsiden → appen henter data,
får Claude til at vurdere boligen og viser alle boliger på kort og i en sorterbar sammenligningstabel.

Stack: FastAPI + SQLModel/Postgres (SQLite lokalt) · Anthropic SDK · Angular 22 (signals) · MapLibre/OpenFreeMap · én Docker-container.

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

## Deploy på Vercel (primært)

Repoet er koblet til Vercel; hvert push til `main` deployer. Opbygning:

- `frontend/` bygges statisk (`npm run build` i roden) og serveres fra Vercels CDN.
- `api/index.py` er FastAPI-backenden som Python-funktion (alle `/api/*`-kald, max 300 s).
- `api/render.js` er en Node-funktion med headless Chromium (`@sparticuz/chromium` + `puppeteer-core`),
  som backenden kalder for at hente Boligsiden-sider. Den kræver `x-render-secret` og henter kun boligsiden.dk.
- Databasen er Postgres (Neon via Vercel Marketplace). Tabellerne oprettes automatisk ved første kald.
- Serverless kan ikke køre baggrundsjobs, så frontenden kalder `POST /api/homes/{id}/process` lige efter
  tilføj/opdater (hentning + Claude kører i det kald) og `POST /api/comparison/run` efter sletning.
  En bolig der hænger i `pending` i mere end 6 min. frigives automatisk.
- **Cloudflare blokerer Vercels IP'er** (testet dec. 2026: 403 "Et øjeblik …" også i headless Chromium). Appen
  forsøger ikke at omgå det. I stedet viser detaljevisningen "Indsæt sidens tekst manuelt": åbn boligen på
  Boligsiden, Ctrl+A, Ctrl+C, indsæt → `POST /api/homes/{id}/text` parser teksten (samme parser som før),
  slår koordinater op via DAWA og kører Claude-vurderingen.

Miljøvariabler i Vercel: `DATABASE_URL` (sættes af Neon), `ANTHROPIC_API_KEY`, `APP_PASSWORD` (valgfri; uden den er der intet login),
`SESSION_SECRET`, `RENDER_SECRET`. Backenden finder render-funktionen via `VERCEL_PROJECT_PRODUCTION_URL`
(eller `RENDER_URL`).

## Deploy med Docker (Render / Railway / Fly.io)

Dockerfilen virker stadig. Sæt `ANTHROPIC_API_KEY`, `APP_PASSWORD` (og gerne `SESSION_SECRET`), og montér en
persistent disk på `/data` (SQLite) – eller sæt `DATABASE_URL` til en Postgres. Platformens `PORT` respekteres.
Tilføjelser er begrænset til 30 pr. døgn for at beskytte API-nøglen.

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
