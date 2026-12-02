from app import geo
from app.models import Home


def test_haversine_known_distance():
    # Lyngby st. -> Bagsværd st. ca. 3,06 km
    assert 3.0 < geo.haversine_km(55.76920, 12.50149, 55.76162, 12.45454) < 3.1
    assert geo.haversine_km(55.0, 12.0, 55.0, 12.0) == 0


def test_nearest_and_apply():
    h = Home(url="x", lat=55.737392, lon=12.502246)
    geo.apply_distances(h)
    assert h.nearest_stog == "Kildebakke"
    assert h.nearest_letbane == "Gladsaxe Rådhus"
    assert 0 < h.nearest_stog_km < 2


def test_stations_file_valid():
    st = geo.load_stations()
    assert {s["type"] for s in st} == {"stog", "letbane"}
