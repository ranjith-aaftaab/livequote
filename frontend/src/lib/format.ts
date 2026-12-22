const LOCALE = "en-GB";
const eurFmt = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "EUR" });
const eur0Fmt = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const numFmt = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 3 });
const pctFmt = new Intl.NumberFormat(LOCALE, { style: "percent", maximumFractionDigits: 1 });
const dateFmt = new Intl.DateTimeFormat(LOCALE, {
  day: "2-digit",
  month: "short",
  year: "numeric",
});
const timeFmt = new Intl.DateTimeFormat(LOCALE, {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

// Display only. All arithmetic happens in the backend; strings come in as exact decimals.
export const eur = (v: string | number | null | undefined): string =>
  v === null || v === undefined || v === "" ? "–" : eurFmt.format(Number(v));
// Whole euros for modelled figures, where cents would suggest false precision.
export const eur0 = (v: string | number | null | undefined): string =>
  v === null || v === undefined || v === "" ? "–" : eur0Fmt.format(Number(v));
export const num = (v: string | number | null | undefined): string =>
  v === null || v === undefined || v === "" ? "–" : numFmt.format(Number(v));
export const pct = (v: string | number | null | undefined): string =>
  v === null || v === undefined || v === "" ? "–" : pctFmt.format(Number(v));
export const day = (iso: string | null | undefined): string =>
  iso ? dateFmt.format(new Date(iso)) : "–";
export const stamp = (iso: string | null | undefined): string =>
  iso ? timeFmt.format(new Date(iso)) : "–";

export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "not measured yet";
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  if (m >= 120) return `${Math.round(m / 60)} h`;
  return m > 0 ? `${m} min ${s} s` : `${s} s`;
}
