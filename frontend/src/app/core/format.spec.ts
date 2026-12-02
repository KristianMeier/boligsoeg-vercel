import { describe, expect, it } from 'vitest';
import { fmtDec, fmtKr, fmtKrM2, fmtPct } from './format';

const norm = (s: string) => s.replace(/ /g, ' ');

describe('format (da-DK)', () => {
  it('formaterer kroner og kr/m²', () => {
    expect(norm(fmtKr(6_495_000))).toBe('6.495.000 kr.');
    expect(norm(fmtKrM2(57_351))).toBe('57.351 kr/m²');
  });
  it('bruger komma som decimaltegn', () => {
    expect(fmtDec(113.25, 2)).toBe('113,25');
    expect(norm(fmtPct(4.4))).toBe('4,4 %');
  });
  it('viser tankestreg for manglende værdi', () => {
    expect(fmtKr(null)).toBe('–');
  });
});
