import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { en, ta, type MessageKey } from "./strings";

export type Locale = "en" | "ta";
const DICTS: Record<Locale, Record<MessageKey, string>> = { en, ta };
const STORAGE_KEY = "unar.locale";

export type Translate = (key: MessageKey, vars?: Record<string, string | number>) => string;

interface I18nValue {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: Translate;
  formatNumber: (n: number, opts?: Intl.NumberFormatOptions) => string;
  formatDate: (iso: string, opts?: Intl.DateTimeFormatOptions) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

export function interpolate(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (_, name: string) => (name in vars ? String(vars[name]) : `{${name}}`));
}

function initialLocale(): Locale {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    return saved === "ta" ? "ta" : "en";
  } catch {
    return "en";
  }
}

export function I18nProvider({ children, locale: forced }: { children: ReactNode; locale?: Locale }) {
  const [locale, setLocaleState] = useState<Locale>(forced ?? initialLocale);

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const setLocale = useCallback((l: Locale) => {
    setLocaleState(l);
    try {
      window.localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* storage unavailable: keep in memory */
    }
  }, []);

  const value = useMemo<I18nValue>(() => {
    const tag = locale === "ta" ? "ta-IN" : "en-IN";
    return {
      locale,
      setLocale,
      t: (key, vars) => interpolate(DICTS[locale][key] ?? en[key], vars),
      formatNumber: (n, opts) => numberFormat(tag, opts).format(n),
      formatDate: (iso, opts) => dateFormat(tag, opts ?? DEFAULT_DATE).format(new Date(iso.length === 10 ? `${iso}T00:00:00+05:30` : iso)),
    };
  }, [locale, setLocale]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

// Constructing an Intl formatter costs far more than formatting with one (it was ~300 ms of CPU while rendering the
// dashboard on a throttled phone profile), so formatters are cached per locale tag and option set.
const DEFAULT_DATE: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" };
const numberFormats = new Map<string, Intl.NumberFormat>();
const dateFormats = new Map<string, Intl.DateTimeFormat>();

function numberFormat(tag: string, opts?: Intl.NumberFormatOptions): Intl.NumberFormat {
  const key = `${tag}|${JSON.stringify(opts ?? {})}`;
  let f = numberFormats.get(key);
  if (!f) numberFormats.set(key, (f = new Intl.NumberFormat(tag, opts)));
  return f;
}

function dateFormat(tag: string, opts: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  const key = `${tag}|${JSON.stringify(opts)}`;
  let f = dateFormats.get(key);
  if (!f) dateFormats.set(key, (f = new Intl.DateTimeFormat(tag, opts)));
  return f;
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}
