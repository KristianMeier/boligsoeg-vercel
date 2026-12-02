const nf = new Intl.NumberFormat('da-DK');
const nf1 = new Intl.NumberFormat('da-DK', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('da-DK', { maximumFractionDigits: 2 });

export const DASH = '–';

export const fmtNum = (n: number | null | undefined): string => (n == null ? DASH : nf.format(n));
export const fmtDec = (n: number | null | undefined, digits = 1): string =>
  n == null ? DASH : (digits === 2 ? nf2 : nf1).format(n);
export const fmtKr = (n: number | null | undefined): string => (n == null ? DASH : `${nf.format(n)} kr.`);
export const fmtKrM2 = (n: number | null | undefined): string => (n == null ? DASH : `${nf.format(n)} kr/m²`);
export const fmtKrMd = (n: number | null | undefined): string => (n == null ? DASH : `${nf.format(n)} kr/md`);
export const fmtM2 = (n: number | null | undefined): string => (n == null ? DASH : `${nf2.format(n)} m²`);
export const fmtPct = (n: number | null | undefined): string => (n == null ? DASH : `${nf1.format(n)} %`);
export const fmtKm = (n: number | null | undefined): string => (n == null ? DASH : `${nf1.format(n)} km`);
export const fmtDays = (n: number | null | undefined): string => (n == null ? DASH : `${nf.format(n)} dage`);

export const shortAddress = (h: { address: string; slug: string }): string => h.address || h.slug;
