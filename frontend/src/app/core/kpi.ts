import { Home } from './models';

export interface Kpi {
  key: string;
  label: string;
  home: Home;
  value: number;
}

function best(homes: Home[], get: (h: Home) => number | null, mode: 'min' | 'max') {
  let out: { home: Home; value: number } | null = null;
  for (const h of homes) {
    const v = get(h);
    if (v == null) continue;
    if (!out || (mode === 'min' ? v < out.value : v > out.value)) out = { home: h, value: v };
  }
  return out;
}

/** Fire nøgletal der beregnes ud fra aktive boliger. */
export function computeKpis(all: Home[]): Kpi[] {
  const homes = all.filter((h) => h.status === 'active');
  const defs: [string, string, (h: Home) => number | null, 'min' | 'max'][] = [
    ['cheapest', 'Billigst', (h) => h.price, 'min'],
    ['m2', 'Laveste m²-pris', (h) => h.price_per_m2, 'min'],
    ['lot', 'Største grund', (h) => h.lot_area, 'max'],
    ['days', 'Længst til salg', (h) => h.days_on_market, 'max'],
  ];
  const out: Kpi[] = [];
  for (const [key, label, get, mode] of defs) {
    const b = best(homes, get, mode);
    if (b) out.push({ key, label, home: b.home, value: b.value });
  }
  return out;
}
