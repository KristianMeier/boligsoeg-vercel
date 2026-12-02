import { fmtDays, fmtDec, fmtKm, fmtKr, fmtKrM2, fmtKrMd, fmtNum, fmtPct, DASH } from './format';
import { Home } from './models';

export type ColKind = 'text' | 'num' | 'energy' | 'link' | 'rating';

export interface Column {
  key: string;
  label: string;
  kind: ColKind;
  /** Værdi der sorteres og sammenlignes på */
  value: (h: Home) => number | string | null;
  /** Visningstekst */
  text: (h: Home) => string;
  /** Hvilken retning er "bedst" i kolonnen */
  best?: 'min' | 'max';
}

const ENERGY_ORDER = ['A2020', 'A2015', 'A2010', 'A', 'B', 'C', 'D', 'E', 'F', 'G'];
export const energyRank = (label: string | null): number | null => {
  if (!label) return null;
  const i = ENERGY_ORDER.indexOf(label.toUpperCase());
  return i < 0 ? null : i;
};

const withDist = (name: string | null, km: number | null): string =>
  name && km != null ? `${name} · ${fmtKm(km)}` : DASH;

const num = (
  key: string,
  label: string,
  get: (h: Home) => number | null,
  text: (h: Home) => string,
  best?: 'min' | 'max',
): Column => ({ key, label, kind: 'num', value: get, text, best });

export const COLUMNS: Column[] = [
  {
    key: 'address',
    label: 'Adresse',
    kind: 'link',
    value: (h) => h.address || h.slug,
    text: (h) => h.address || h.slug,
  },
  num(
    'price',
    'Pris',
    (h) => h.price,
    (h) => fmtKr(h.price),
    'min',
  ),
  num(
    'price_drop_pct',
    'Prisfald %',
    (h) => h.price_drop_pct,
    (h) => fmtPct(h.price_drop_pct),
  ),
  num(
    'housing_area',
    'Bolig m²',
    (h) => h.housing_area,
    (h) => fmtNum(h.housing_area),
    'max',
  ),
  num(
    'weighted_area',
    'Vægtet m²',
    (h) => h.weighted_area,
    (h) => fmtDec(h.weighted_area, 2),
    'max',
  ),
  num(
    'price_per_m2',
    'Kr/m²',
    (h) => h.price_per_m2,
    (h) => fmtKrM2(h.price_per_m2),
    'min',
  ),
  num(
    'lot_area',
    'Grund m²',
    (h) => h.lot_area,
    (h) => fmtNum(h.lot_area),
    'max',
  ),
  num(
    'rooms',
    'Værelser',
    (h) => h.rooms,
    (h) => fmtNum(h.rooms),
    'max',
  ),
  num(
    'toilets',
    'Toiletter',
    (h) => h.toilets,
    (h) => fmtNum(h.toilets),
    'max',
  ),
  num(
    'year_built',
    'Byggeår',
    (h) => h.year_built,
    (h) => (h.year_built == null ? DASH : String(h.year_built)),
  ),
  {
    key: 'energy_label',
    label: 'Energimærke',
    kind: 'energy',
    value: (h) => energyRank(h.energy_label),
    text: (h) => h.energy_label ?? DASH,
  },
  num(
    'monthly_expense',
    'Ejerudgift/md',
    (h) => h.monthly_expense,
    (h) => fmtKrMd(h.monthly_expense),
    'min',
  ),
  num(
    'down_payment',
    'Udbetaling',
    (h) => h.down_payment,
    (h) => fmtKr(h.down_payment),
  ),
  num(
    'public_valuation',
    'Off. vurdering',
    (h) => h.public_valuation,
    (h) => fmtKr(h.public_valuation),
  ),
  num(
    'price_to_valuation',
    'Pris/vurdering',
    (h) => h.price_to_valuation,
    (h) => fmtDec(h.price_to_valuation, 2),
    'min',
  ),
  num(
    'days_on_market',
    'Dage til salg',
    (h) => h.days_on_market,
    (h) => fmtDays(h.days_on_market),
  ),
  {
    key: 'nearest_school',
    label: 'Nærmeste skole',
    kind: 'num',
    best: 'min',
    value: (h) => h.nearest_school_m,
    text: (h) =>
      h.nearest_school
        ? `${h.nearest_school}${h.nearest_school_m != null ? ` · ${fmtNum(h.nearest_school_m)} m` : ''}`
        : DASH,
  },
  {
    key: 'nearest_stog',
    label: 'Nærmeste S-tog',
    kind: 'num',
    best: 'min',
    value: (h) => h.nearest_stog_km,
    text: (h) => withDist(h.nearest_stog, h.nearest_stog_km),
  },
  {
    key: 'nearest_letbane',
    label: 'Nærmeste letbane',
    kind: 'num',
    best: 'min',
    value: (h) => h.nearest_letbane_km,
    text: (h) => withDist(h.nearest_letbane, h.nearest_letbane_km),
  },
  {
    key: 'open_house',
    label: 'Åbent hus',
    kind: 'text',
    value: (h) => h.open_house,
    text: (h) => h.open_house ?? DASH,
  },
  { key: 'realtor', label: 'Mægler', kind: 'text', value: (h) => h.realtor, text: (h) => h.realtor ?? DASH },
  {
    key: 'rating_a',
    label: 'Vurdering A',
    kind: 'rating',
    value: (h) => h.rating_a,
    text: (h) => (h.rating_a ? `${h.rating_a}/5` : DASH),
  },
  {
    key: 'rating_b',
    label: 'Vurdering B',
    kind: 'rating',
    value: (h) => h.rating_b,
    text: (h) => (h.rating_b ? `${h.rating_b}/5` : DASH),
  },
];

export type SortDir = 'asc' | 'desc';

/** Sorterer uden at mutere. Manglende værdier havner altid til sidst. */
export function sortHomes(homes: Home[], col: Column, dir: SortDir): Home[] {
  const sign = dir === 'asc' ? 1 : -1;
  return [...homes].sort((a, b) => {
    const va = col.value(a);
    const vb = col.value(b);
    if (va == null && vb == null) return 0;
    if (va == null) return 1;
    if (vb == null) return -1;
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * sign;
    return String(va).localeCompare(String(vb), 'da') * sign;
  });
}

/** id'er på de boliger, der har bedste værdi i kolonnen (kræver mindst to værdier). */
export function bestIds(homes: Home[], col: Column): Set<number> {
  if (!col.best) return new Set();
  const vals = homes
    .map((h) => ({ id: h.id, v: col.value(h) }))
    .filter((x): x is { id: number; v: number } => typeof x.v === 'number');
  if (vals.length < 2) return new Set();
  const target = col.best === 'min' ? Math.min(...vals.map((x) => x.v)) : Math.max(...vals.map((x) => x.v));
  return new Set(vals.filter((x) => x.v === target).map((x) => x.id));
}
