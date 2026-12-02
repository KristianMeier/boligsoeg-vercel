import { expect, test, Page } from '@playwright/test';

const LINK = 'https://www.boligsiden.dk/adresse/vandtaarnsvej-38-2860-soeborg';
const HOME = {
  id: 1,
  url: LINK,
  slug: 'vandtaarnsvej-38-2860-soeborg',
  address: 'Vandtårnsvej 38',
  postal_code: '2860',
  city: 'Søborg',
  property_type: 'Rækkehus',
  price: 6495000,
  original_price: null,
  price_drop_pct: null,
  housing_area: 112,
  weighted_area: 113.25,
  lot_area: 414,
  rooms: 4,
  toilets: 1,
  year_built: 1956,
  energy_label: 'C',
  monthly_expense: 4528,
  down_payment: 325000,
  public_valuation: 4840000,
  days_on_market: 99,
  realtor: null,
  open_house: null,
  nearest_school: null,
  nearest_school_m: null,
  lat: 55.737392,
  lon: 12.502246,
  price_per_m2: 57351,
  price_to_valuation: 1.342,
  nearest_stog: 'Kildebakke',
  nearest_stog_km: 0.9,
  nearest_letbane: 'Gladsaxe Rådhus',
  nearest_letbane_km: 0.8,
  ai_summary: 'Rækkehus med god grund.',
  ai_highlights: ['Stor grund'],
  ai_concerns: ['Kun ét toilet'],
  ai_questions_for_viewing: ['Hvornår er taget skiftet?'],
  status: 'active',
  status_message: null,
  rating_a: null,
  rating_b: null,
  note: null,
  created_at: '2026-12-02T10:00:00',
  updated_at: '2026-12-02T10:00:00',
  scraped_at: null,
};
const STATIONS = [
  { name: 'Kildebakke', type: 'stog', lat: 55.74466, lon: 12.50793 },
  { name: 'Gladsaxe Rådhus', type: 'letbane', lat: 55.74302, lon: 12.49351 },
];

async function mockBackend(page: Page) {
  let loggedIn = false;
  let added = false;
  const json = (body: unknown, status = 200) => ({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });

  await page.route('https://tiles.openfreemap.org/**', (r) =>
    r.fulfill(
      json({
        version: 8,
        sources: {},
        layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#e8e8e4' } }],
      }),
    ),
  );
  await page.route('**/api/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const m = req.method();
    if (path === '/api/login' && m === 'POST') {
      const ok = req.postDataJSON().password === 'hemmeligt';
      loggedIn = loggedIn || ok;
      return route.fulfill(ok ? json({ ok: true }) : json({ detail: 'Forkert adgangskode.' }, 401));
    }
    if (!loggedIn) return route.fulfill(json({ detail: 'Du skal logge ind.' }, 401));
    if (path === '/api/session') return route.fulfill(json({ ok: true }));
    if (path === '/api/stations') return route.fulfill(json(STATIONS));
    if (path === '/api/comparison')
      return route.fulfill(
        json(
          added
            ? { id: 1, home_ids: [1], headline: 'Vandtårnsvej er eneste bolig', observations: [] }
            : { id: null, home_ids: [], headline: '', observations: [] },
        ),
      );
    if (path === '/api/homes' && m === 'POST') {
      added = true;
      return route.fulfill(
        json({ ...HOME, status: 'pending', address: '', price: null, lat: null, lon: null, ai_summary: '' }, 202),
      );
    }
    if (path === '/api/homes') return route.fulfill(json(added ? [HOME] : []));
    return route.fulfill(json({ detail: 'ikke mocket' }, 404));
  });
}

test('login → tilføj link → bolig på kort og i tabel', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');

  await page.getByLabel('Adgangskode').fill('forkert');
  await page.getByRole('button', { name: 'Log ind' }).click();
  await expect(page.getByRole('alert')).toHaveText('Forkert adgangskode.');

  await page.getByLabel('Adgangskode').fill('hemmeligt');
  await page.getByRole('button', { name: 'Log ind' }).click();
  await expect(page.getByRole('button', { name: 'Tilføj bolig' })).toBeVisible();

  await page.getByLabel('Link til bolig på Boligsiden').fill(LINK);
  await page.getByRole('button', { name: 'Tilføj bolig' }).click();

  // Efter næste poll er boligen færdig
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Vandtårnsvej er eneste bolig', { timeout: 15_000 });
  await expect(page.locator('table').getByRole('link', { name: 'Vandtårnsvej 38' })).toBeVisible();
  await expect(page.locator('td', { hasText: '57.351 kr/m²' })).toBeVisible();
  await expect(page.locator('.pin')).toHaveCount(1);
  await expect(page.locator('.kpi', { hasText: 'Billigst' })).toContainText('6.495.000 kr.');
  await expect(page.locator('.maplibregl-ctrl-attrib')).toContainText('OpenFreeMap');

  // Nyoprettet bolig er valgt: detaljepanel + stiplet linje til nærmeste S-tog
  await expect(page.getByRole('heading', { name: 'Vandtårnsvej 38' })).toBeVisible();
  await expect(page.locator('.pin.sel')).toHaveCount(1);
  await expect(page.locator('.route-label')).toContainText('til Kildebakke');
  await expect(page.getByText('Rækkehus med god grund.')).toBeVisible();

  // Klik på markøren fravælger; klik i listen vælger igen (kort, liste og tabel er synkroniseret)
  await page.locator('.pin').click();
  await expect(page.locator('.pin.sel')).toHaveCount(0);
  await page.locator('.item').click();
  await expect(page.locator('.pin.sel')).toHaveCount(1);
  await expect(page.locator('tbody tr.sel')).toHaveCount(1);
});
