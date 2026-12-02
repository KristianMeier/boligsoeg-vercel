import { describe, expect, it } from 'vitest';
import { computeKpis } from './kpi';
import { mkHome } from './testing';

describe('computeKpis', () => {
  const homes = [
    mkHome({ id: 1, price: 6_495_000, price_per_m2: 57_351, lot_area: 414, days_on_market: 99 }),
    mkHome({ id: 2, price: 4_495_000, price_per_m2: 49_000, lot_area: 800, days_on_market: 210 }),
    mkHome({ id: 3, price: 3_000_000, price_per_m2: 20_000, lot_area: 900, days_on_market: 500, status: 'sold' }),
  ];
  it('finder vinder pr. nøgletal og ignorerer solgte boliger', () => {
    const k = Object.fromEntries(computeKpis(homes).map((x) => [x.key, x.home.id]));
    expect(k).toEqual({ cheapest: 2, m2: 2, lot: 2, days: 2 });
  });
  it('udelader nøgletal uden data', () => {
    expect(computeKpis([mkHome({ id: 1, price: 1 })]).map((k) => k.key)).toEqual(['cheapest']);
    expect(computeKpis([])).toEqual([]);
  });
});
