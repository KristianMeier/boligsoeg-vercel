"""Gem ægte Boligsiden-sider som test-fixtures (html + main.innerText).

Bruger samme headless-browser som appens fallback, 1 side ad gangen med 2 s pause.
Kør:  python scripts/save_fixtures.py [url ...]
"""

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from app.scraper import UA

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
URLS = [
    "https://www.boligsiden.dk/adresse/vandtaarnsvej-38-2860-soeborg",
    "https://www.boligsiden.dk/adresse/pilevaenget-6-2800-kongens-lyngby",
    "https://www.boligsiden.dk/adresse/moellestien-17-2800-kongens-lyngby",
    "https://www.boligsiden.dk/adresse/elletoften-8-2800-kongens-lyngby",
    "https://www.boligsiden.dk/adresse/aeblegaarden-21-2800-kongens-lyngby",
    "https://www.boligsiden.dk/adresse/peder-hesselsvej-30-2880-bagsvaerd",
    "https://www.boligsiden.dk/adresse/graevlingestien-23a-2880-bagsvaerd",
]


def main(urls: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            for url in urls:
                slug = url.rstrip("/").rsplit("/", 1)[-1]
                page = browser.new_page(user_agent=UA, locale="da-DK")
                page.goto(url, timeout=30000, wait_until="domcontentloaded")
                page.wait_for_selector("main", timeout=30000)
                page.wait_for_timeout(2500)
                (OUT / f"real-{slug}.html").write_text(page.content(), encoding="utf-8")
                (OUT / f"real-{slug}.txt").write_text(page.inner_text("main"), encoding="utf-8")
                print("gemt", slug)
                page.close()
                time.sleep(2)
        finally:
            browser.close()


if __name__ == "__main__":
    main(sys.argv[1:] or URLS)
