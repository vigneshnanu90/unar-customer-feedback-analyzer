import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { ReviewFilters } from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MultiSelect, type Option } from "@/components/ui/multi-select";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { activeFilterCount, MULTI_KEYS, type MultiKey } from "./filters";

const VALUES: Record<Exclude<MultiKey, "rating">, string[]> = {
  platform: ["Google", "Zomato", "Swiggy", "Amazon"],
  language: ["English", "Tamil", "Tanglish"],
  category: ["food_quality", "delivery", "price", "staff", "packaging", "app"],
  urgency: ["high", "medium", "low"],
  sentiment: ["positive", "neutral", "negative"],
  status: ["open", "resolved", "needs_review", "pending"],
  aspect: ["food_quality", "delivery", "price", "staff", "packaging", "app"],
  aspect_sentiment: ["positive", "neutral", "negative"],
};
const LABEL_PREFIX: Partial<Record<MultiKey, string>> = {
  category: "category.",
  urgency: "urgency.",
  sentiment: "sentiment.",
  status: "triage.",
  aspect: "category.",
  aspect_sentiment: "sentiment.",
};

interface FilterBarProps {
  filters: ReviewFilters;
  onChange: (patch: Partial<ReviewFilters>) => void;
  onClear: () => void;
  hide?: MultiKey[];
}

/** One removable chip per active filter value, so the current drill-down is always visible and undoable. */
export function FilterChips({ filters, onChange }: { filters: ReviewFilters; onChange: (patch: Partial<ReviewFilters>) => void }) {
  const { t, formatDate } = useI18n();
  const chips: { id: string; label: string; remove: () => void }[] = [];
  if (filters.q) chips.push({ id: "q", label: `“${filters.q}”`, remove: () => onChange({ q: undefined }) });
  if (filters.date_from)
    chips.push({ id: "from", label: `${t("common.from")} ${formatDate(filters.date_from)}`, remove: () => onChange({ date_from: undefined }) });
  if (filters.date_to)
    chips.push({ id: "to", label: `${t("common.to")} ${formatDate(filters.date_to)}`, remove: () => onChange({ date_to: undefined }) });
  for (const key of MULTI_KEYS) {
    for (const v of filters[key] ?? []) {
      const value = LABEL_PREFIX[key] ? t(`${LABEL_PREFIX[key]}${v}` as MessageKey) : v;
      chips.push({
        id: `${key}:${v}`,
        label: `${t(`filter.${key}` as MessageKey)}: ${value}`,
        remove: () => onChange({ [key]: (filters[key] ?? []).filter((x) => x !== v) }),
      });
    }
  }
  for (const r of filters.rating ?? [])
    chips.push({ id: `rating:${r}`, label: `${t("filter.rating")}: ${r}★`, remove: () => onChange({ rating: (filters.rating ?? []).filter((x) => x !== r) }) });
  if (!chips.length) return null;
  return (
    <ul aria-label={t("reviews.activeFilters")} className="flex flex-wrap gap-1.5">
      {chips.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            onClick={c.remove}
            aria-label={t("reviews.removeFilter", { label: c.label })}
            className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary-soft px-2.5 py-0.5 text-xs text-primary hover:border-primary"
          >
            {c.label}
            <X className="size-3" aria-hidden="true" />
          </button>
        </li>
      ))}
    </ul>
  );
}

export function FilterBar({ filters, onChange, onClear, hide = [] }: FilterBarProps) {
  const { t } = useI18n();
  const [q, setQ] = useState(filters.q ?? "");

  // Follow URL changes (back/forward, "Clear filters") by adjusting state during render, not in an effect.
  const [syncedQ, setSyncedQ] = useState(filters.q);
  if (filters.q !== syncedQ) {
    setSyncedQ(filters.q);
    setQ(filters.q ?? "");
  }
  useEffect(() => {
    const handle = window.setTimeout(() => {
      if ((filters.q ?? "") !== q) onChange({ q: q || undefined });
    }, 300);
    return () => window.clearTimeout(handle);
  }, [q, filters.q, onChange]);

  const options = (key: MultiKey): Option[] =>
    key === "rating"
      ? [5, 4, 3, 2, 1].map((r) => ({ value: String(r), label: `${r}★` }))
      : VALUES[key].map((v) => ({ value: v, label: LABEL_PREFIX[key] ? t(`${LABEL_PREFIX[key]}${v}` as MessageKey) : v }));

  const keys: MultiKey[] = (
    ["urgency", "sentiment", "category", "language", "platform", "rating", "status", "aspect", "aspect_sentiment"] as MultiKey[]
  ).filter(
    (k) => !hide.includes(k),
  );
  const count = activeFilterCount(filters);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative min-w-0 flex-1 sm:max-w-sm">
          <span className="sr-only">{t("reviews.search")}</span>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
          <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("reviews.search")} className="w-full pl-9" />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-muted">
          {t("common.from")}
          <Input
            type="date"
            value={filters.date_from ?? ""}
            onChange={(e) => onChange({ date_from: e.target.value || undefined })}
            className="h-8 w-[9.5rem] text-xs"
          />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-muted">
          {t("common.to")}
          <Input
            type="date"
            value={filters.date_to ?? ""}
            onChange={(e) => onChange({ date_to: e.target.value || undefined })}
            className="h-8 w-[9.5rem] text-xs"
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filters">
        {keys.map((key) => (
          <MultiSelect
            key={key}
            label={t(`filter.${key}` as MessageKey)}
            options={options(key)}
            value={key === "rating" ? (filters.rating ?? []).map(String) : (filters[key] ?? [])}
            onChange={(v) => onChange(key === "rating" ? { rating: v.map(Number) } : { [key]: v })}
            allLabel={t("common.all")}
            clearLabel={t("common.clear")}
          />
        ))}
        {count > 0 && (
          <Button variant="ghost" size="sm" onClick={onClear}>
            <X aria-hidden="true" />
            {t("common.clear")}
          </Button>
        )}
      </div>
      <FilterChips filters={filters} onChange={onChange} />
    </div>
  );
}
