import json
import math
from functools import lru_cache
from pathlib import Path

STATIONS_PATH = Path(__file__).resolve().parent.parent / "data" / "stations.json"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@lru_cache
def load_stations() -> list[dict]:
    return json.loads(STATIONS_PATH.read_text(encoding="utf-8"))


def nearest(
    lat: float, lon: float, kind: str, stations: list[dict] | None = None
) -> tuple[str, float] | None:
    best: tuple[str, float] | None = None
    for s in stations if stations is not None else load_stations():
        if s["type"] != kind:
            continue
        d = haversine_km(lat, lon, s["lat"], s["lon"])
        if best is None or d < best[1]:
            best = (s["name"], d)
    return (best[0], round(best[1], 2)) if best else None


def apply_distances(home) -> None:
    """Sæt nærmeste S-tog og letbane (fugleflugt) på en Home."""
    if home.lat is None or home.lon is None:
        return
    if s := nearest(home.lat, home.lon, "stog"):
        home.nearest_stog, home.nearest_stog_km = s
    if s := nearest(home.lat, home.lon, "letbane"):
        home.nearest_letbane, home.nearest_letbane_km = s
