import { de } from "./de";

// gettext-style layer: the English string is the key, so the English pack is complete by
// construction. Other packs translate what they know and fall back to English.
type Locale = "en" | "de";
const packs: Record<Locale, Record<string, string>> = { en: {}, de };
let current: Locale = "en";

export function setLocale(locale: Locale): void {
  current = locale;
}

export function t(text: string, vars?: Record<string, string | number>): string {
  let out = packs[current][text] ?? text;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, String(v));
  }
  return out;
}
