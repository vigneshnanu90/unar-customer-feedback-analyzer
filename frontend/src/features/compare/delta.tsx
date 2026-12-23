import { ArrowDownRight, ArrowRight, ArrowUpRight, Minus, Sparkles } from "lucide-react";
import type { MetricDelta } from "@/api/client";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { cn } from "@/lib/utils";

/*
 * Week-over-week deltas. Shares change in percentage points (pp); counts and the average rating change in their
 * own units, with the relative change alongside. Every figure comes from the server: nothing is computed here
 * beyond formatting.
 */

type Format = (n: number, opts?: Intl.NumberFormatOptions) => string;

const METRIC_KEYS = new Set([
  "reviews", "analysed", "mean_rating", "positive_rate", "neutral_rate", "negative_rate",
  "high_count", "high_rate", "high_open", "resolved_count", "resolved_rate",
]);

/** Localised metric name; falls back to the server's English label for a metric this build does not know. */
export function metricLabel(t: (k: MessageKey) => string, m: Pick<MetricDelta, "id" | "label">): string {
  return METRIC_KEYS.has(m.id) ? t(`metric.${m.id}` as MessageKey) : m.label;
}

export function formatMetricValue(m: MetricDelta, which: "current" | "previous", fmt: Format): string {
  const v = m[which];
  if (v === null || v === undefined) return "—";
  if (m.kind === "rate") return `${fmt(v, { maximumFractionDigits: 1 })}%`;
  if (m.kind === "mean") return `${fmt(v, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}★`;
  return fmt(v);
}

export function formatMetricChange(m: MetricDelta, fmt: Format): string {
  if (m.change === null || m.change === undefined) return "—";
  const sign = m.change > 0 ? "+" : m.change < 0 ? "−" : "±";
  const abs = Math.abs(m.change);
  if (m.unit === "pp") return `${sign}${fmt(abs, { maximumFractionDigits: 1 })} pp`;
  if (m.unit === "stars") return `${sign}${fmt(abs, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}★`;
  return `${sign}${fmt(abs)}`;
}

export function formatPp(value: number | null | undefined, fmt: Format): string {
  if (value === null || value === undefined) return "—";
  const sign = value > 0 ? "+" : value < 0 ? "−" : "±";
  return `${sign}${fmt(Math.abs(value), { maximumFractionDigits: 1 })} pp`;
}

const TONE: Record<MetricDelta["assessment"], string> = {
  improved: "bg-positive-bg text-positive-fg",
  deteriorated: "bg-negative-bg text-negative-fg",
  unchanged: "bg-slate-100 text-muted",
  changed: "bg-slate-100 text-ink",
  new: "bg-primary-soft text-primary",
  no_previous_data: "bg-slate-100 text-muted",
  no_current_data: "bg-slate-100 text-muted",
};

/** Arrow + change + verdict word. The arrow shows direction; the word and colour show whether that is good. */
export function DeltaBadge({ metric, compact = false }: { metric: MetricDelta; compact?: boolean }) {
  const { t, formatNumber } = useI18n();
  const Icon =
    metric.assessment === "new"
      ? Sparkles
      : metric.direction === "up"
        ? ArrowUpRight
        : metric.direction === "down"
          ? ArrowDownRight
          : metric.direction === "flat"
            ? ArrowRight
            : Minus;
  const word = t(`compare.assessment.${metric.assessment}` as MessageKey);
  const change = formatMetricChange(metric, formatNumber);
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium",
        TONE[metric.assessment],
      )}
    >
      <Icon className="size-3.5 shrink-0" aria-hidden="true" />
      <span className="tabular">{change}</span>
      {compact ? <span className="sr-only">{word}</span> : <span>· {word}</span>}
    </span>
  );
}
