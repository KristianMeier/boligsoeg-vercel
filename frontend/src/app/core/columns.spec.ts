import { describe, expect, it } from 'vitest';
import { COLUMNS, bestIds, sortHomes } from './columns';
import { mkHome } from './testing';

const col = (key: string) => COLUMNS.find((c) => c.key === key)!;
const homes = [
  mkHome({ id: 1, address: 'Møllestien 17', price: 5_995_000, lot_area: 300, energy_label: 'D' }),
  mkHome({ id: 2, address: 'Elletoften 8', price: 4_495_000, lot_area: 800, energy_label: 'A2020' }),
  mkHome({ id: 3, address: 'Ålevej 1', price: null, lot_area: null, energy_label: null }),
  mkHome({ id: 4, address: 'Pilevænget 6', price: 6_495_000, lot_area: 414, energy_label: 'C' }),
];

describe('sortHomes', () => {
  it('sorterer tal stigende og faldende', () => {
    expect(sortHomes(homes, col('price'), 'asc').map((h) => h.id)).toEqual([2, 1, 4, 3]);
    expect(sortHomes(homes, col('price'), 'desc').map((h) => h.id)).toEqual([4, 1, 2, 3]);
  });
  it('lægger manglende værdier til sidst i begge retninger', () => {
    expect(sortHomes(homes, col('lot_area'), 'asc').at(-1)!.id).toBe(3);
    expect(sortHomes(homes, col('lot_area'), 'desc').at(-1)!.id).toBe(3);
  });
  it('sorterer tekst med dansk rækkefølge (Å sidst)', () => {
    expect(sortHomes(homes, col('address'), 'asc').map((h) => h.id)).toEqual([2, 1, 4, 3]);
  });
  it('sorterer energimærke efter kvalitet', () => {
    expect(sortHomes(homes, col('energy_label'), 'asc').map((h) => h.id)).toEqual([2, 4, 1, 3]);
  });
  it('muterer ikke inputtet', () => {
    const copy = [...homes];
    sortHomes(homes, col('price'), 'asc');
    expect(homes).toEqual(copy);
  });
});

describe('bestIds', () => {
  it('laveste pris og største grund', () => {
    expect([...bestIds(homes, col('price'))]).toEqual([2]);
    expect([...bestIds(homes, col('lot_area'))]).toEqual([2]);
  });
  it('markerer alle ved uafgjort', () => {
    const tie = [mkHome({ id: 1, rooms: 4 }), mkHome({ id: 2, rooms: 4 }), mkHome({ id: 3, rooms: 3 })];
    expect([...bestIds(tie, col('rooms'))].sort()).toEqual([1, 2]);
  });
  it('markerer intet med færre end to værdier eller uden best-retning', () => {
    expect(bestIds([mkHome({ id: 1, price: 1 })], col('price')).size).toBe(0);
    expect(bestIds(homes, col('year_built')).size).toBe(0);
  });
});
