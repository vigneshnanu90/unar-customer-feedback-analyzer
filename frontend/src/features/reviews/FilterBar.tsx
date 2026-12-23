import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { ReviewFilters } from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MultiSelect, type Option } from "@/components/ui/multi-select";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { activeFilterCount, type MultiKey } from "./filters";

const VALUES: Record<Exclude<MultiKey, "rating">, string[]> = {
  platform: ["Google", "Zomato", "Swiggy", "Amazon"],
  language: ["English", "Tamil", "Tanglish"],
  category: ["food_quality", "delivery", "price", "staff", "packaging", "app"],
  urgency: ["high", "medium", "low"],
  sentiment: ["positive", "neutral", "negative"],
  status: ["open", "resolved", "needs_review", "pending"],
};
const LABEL_PREFIX: Partial<Record<MultiKey, string>> = {
  category: "category.",
  urgency: "urgency.",
  sentiment: "sentiment.",
  status: "triage.",
};

interface FilterBarProps {
  filters: ReviewFilters;
  onChange: (patch: Partial<ReviewFilters>) => void;
  onClear: () => void;
  hide?: MultiKey[];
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

  const keys: MultiKey[] = (["urgency", "sentiment", "category", "language", "platform", "rating", "status"] as MultiKey[]).filter(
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
    </div>
  );
}
