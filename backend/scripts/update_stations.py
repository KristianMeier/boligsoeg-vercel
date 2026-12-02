"""Hent S-togs- og letbanestationer i Hovedstadsområdet fra Overpass og skriv data/stations.json.

Kør ved build:  python scripts/update_stations.py
Appen afhænger ikke af Overpass i runtime. Fejler hentningen, beholdes den eksisterende fil.
"""

import json
import sys
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parent.parent / "data" / "stations.json"
OVERPASS = "https://overpass-api.de/api/interpreter"
# Hovedstadsområdet (syd, vest, nord, øst)
BBOX = "55.55,12.20,56.10,12.75"
QUERY = f"""
[out:json][timeout:60];
(
  nwr["railway"~"^(station|halt)$"]["network"~"S-tog|Letbane"]({BBOX});
  nwr["railway"~"^(station|halt|tram_stop)$"]["network"~"Letbane"]({BBOX});
);
out center tags;
"""


def classify(tags: dict) -> str | None:
    net = (tags.get("network") or "") + ";" + (tags.get("operator") or "")
    if "Letbane" in net or "letbane" in net.lower():
        return "letbane"
    if "S-tog" in net or tags.get("station") == "light_rail" or "S-tog" in tags.get("name", ""):
        return "stog"
    return None


def parse(elements: list[dict]) -> list[dict]:
    seen: dict[tuple[str, str], dict] = {}
    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name")
        kind = classify(tags)
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if not (name and kind and lat and lon):
            continue
        seen.setdefault(
            (kind, name), {"name": name, "type": kind, "lat": round(lat, 5), "lon": round(lon, 5)}
        )
    return sorted(seen.values(), key=lambda s: (s["type"], s["name"]))


def main() -> int:
    try:
        r = httpx.post(OVERPASS, data={"data": QUERY}, timeout=90)
        r.raise_for_status()
        stations = parse(r.json()["elements"])
    except Exception as exc:  # noqa: BLE001
        print(f"Kunne ikke hente stationer ({exc}). Beholder eksisterende {OUT}.", file=sys.stderr)
        return 0 if OUT.exists() else 1
    if len(stations) < 10:
        print("Mistænkeligt få stationer – beholder eksisterende fil.", file=sys.stderr)
        return 0 if OUT.exists() else 1
    OUT.write_text(json.dumps(stations, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Skrev {len(stations)} stationer til {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
