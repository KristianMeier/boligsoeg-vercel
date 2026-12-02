"""Genererer SYNTETISKE fixtures, der efterligner Boligsidens RSC-payload.

Ægte sider kunne ikke hentes, da Boligsiden var blokeret i udviklingsmiljøet. Erstat med
gemte originaler (curl/Playwright) og kør testene, så parseren kan rettes mod virkeligheden.
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "fixtures"


def rsc(obj: dict) -> str:
    inner = json.dumps(obj, ensure_ascii=False).replace('"', '\\"')
    return f'<script>self.__next_f.push([1,"3a:[\\"$\\",\\"div\\",null,{inner}]"])</script>'


def page(title: str, objs: list[dict]) -> str:
    return f"<!doctype html><html><head><title>{title}</title></head><body><main>{''.join(rsc(o) for o in objs)}</main></body></html>"


decoy = {
    "similarCases": [
        {
            "slug": "pilevaenget-6-2800-kongens-lyngby",
            "priceCash": 4995000,
            "housingArea": 98,
            "weightedArea": 98,
            "numberOfRooms": 4,
            "yearBuilt": 1971,
            "energyLabel": "d",
            "monthlyExpense": 3900,
            "latitude": 55.78,
            "longitude": 12.51,
            "addressType": "villa",
        }
    ]
}
main_case = {
    "case": {
        "priceCash": 6495000,
        "downPayment": 325000,
        "monthlyExpense": 4528,
        "housingArea": 112,
        "weightedArea": 113.25,
        "lotArea": 414,
        "numberOfRooms": 4,
        "numberOfToilets": 1,
        "numberOfBathrooms": 1,
        "numberOfFloors": 2,
        "yearBuilt": 1956,
        "energyLabel": "c",
        "daysOnMarket": 99,
        "addressType": "terraced house",
        "perAreaPrice": 1,
        "latitude": 55.737392,
        "longitude": 12.502246,
        "address": {"slug": "vandtaarnsvej-38-2860-soeborg"},
        "realtor": {"name": "Eksempel Mægler"},
        "descriptionBody": "Charmerende rækkehus.",
    }
}
(OUT / "vandtaarnsvej-38.html").write_text(
    page("Vandtårnsvej 38, 2860 Søborg - Rækkehus til salg | Boligsiden", [decoy, main_case]),
    encoding="utf-8",
)

# Side hvor kun lignende boliger findes (den rigtige bolig mangler) -> skal ikke matche
(OUT / "kun-lignende.html").write_text(
    page("Elletoften 8, 2800 Kongens Lyngby - Boligsiden", [decoy]), encoding="utf-8"
)

(OUT / "vandtaarnsvej-38.txt").write_text(
    """Vandtårnsvej 38
6.495.000 kr.
Boligareal: 112 m²
Vægtet areal: 113.25 m²
Grund: 414 m²
Værelser: 4
Toiletter: 1
Opført: 1956
Offentlig vurdering 2024: 4.840.000 kr.
Ejerudgift 4.528 kr/md
Udbetaling 325.000 kr.
Til salg i alt: 99 dage
Nærmeste skole: Søborg Skole 650 m
Boligens historie
15. okt. 2026 Prisændring 6.495.000 kr.
10. sep. 2026 Udbudt 6.795.000 kr.
""",
    encoding="utf-8",
)
