import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { useAspectSummary, useCompare } from "@/api/hooks";
import { Card } from "@/components/ui/card";
import { Loading } from "@/components/States";
import { Skeleton } from "@/components/ui/skeleton";
import { DeltaBadge, formatMetricValue, metricLabel } from "@/features/compare/delta";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { pctLabel } from "@/lib/utils";

const SHOWN = ["negative_rate", "mean_rating", "high_count", "resolved_rate"];

/** This batch's latest week against the week before, with direction and a verdict word for each measure. */
export function CompareStrip({ analysisId }: { analysisId: string }) {
  const { t, formatNumber, formatDate } = useI18n();
  const cmp = useCompare({ mode: "latest", analysis_id: analysisId });
  const c = cmp.data;
  if (cmp.isError) return null;
  if (!c)
    return (
      <Loading>
        <Skeleton className="h-28" />
      </Loading>
    );
  const metrics = c.metrics.filter((m) => SHOWN.includes(m.id));
  const range = (w: typeof c.current) => `${formatDate(w.week_start, { day: "numeric", month: "short" })}–${formatDate(w.week_end, { day: "numeric", month: "short" })}`;
  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">{t("dash.vsPrevious", { current: range(c.current), previous: range(c.previous) })}</p>
        <Link to="/compare" className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
          {t("dash.openCompare")}
          <ArrowRight className="size-3.5" aria-hidden="true" />
        </Link>
      </div>
      {c.previous.uploaded === 0 ? (
        <p className="text-sm text-muted">{t("compare.warning.no_previous_data")}</p>
      ) : (
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {metrics.map((m) => (
            <div key={m.id} className="flex flex-col gap-1">
              <dt className="text-xs text-muted">{metricLabel(t, m)}</dt>
              <dd className="flex flex-col items-start gap-1">
                <span className="tabular text-lg font-semibold">{formatMetricValue(m, "current", formatNumber)}</span>
                <DeltaBadge metric={m} />
              </dd>
            </div>
          ))}
        </dl>
      )}
      {c.category_verdict.most_deteriorated || c.category_verdict.most_improved ? (
        <p className="text-xs text-muted">
          {c.category_verdict.most_improved
            ? `${t("compare.mostImproved")}: ${t(`category.${c.category_verdict.most_improved}` as MessageKey)}`
            : null}
          {c.category_verdict.most_improved && c.category_verdict.most_deteriorated ? " · " : null}
          {c.category_verdict.most_deteriorated
            ? `${t("compare.mostDeteriorated")}: ${t(`category.${c.category_verdict.most_deteriorated}` as MessageKey)}`
            : null}
        </p>
      ) : null}
    </Card>
  );
}

/** Aspect mentions for this batch. Denominator: reviews analysed with aspect detection (legacy ones excluded). */
export function AspectCard({ analysisId, from, to, onSelect }: { analysisId: string; from: string; to: string; onSelect: (aspect: string) => void }) {
  const { t, formatNumber } = useI18n();
  const summary = useAspectSummary(analysisId, from, to);
  const s = summary.data;
  if (!s || s.covered === 0) return null;
  const rows = [...s.categories].filter((r) => r.mentions > 0).sort((a, b) => b.mentions - a.mentions);
  return (
    <Card className="flex flex-col p-4">
      <h2 className="text-sm font-semibold">{t("aspects.title")}</h2>
      <p className="mt-0.5 text-xs text-muted">{t("aspects.hint", { n: s.covered })}</p>
      <ul className="mt-3 flex flex-col gap-2">
        {rows.map((r) => {
          const pos = r.mentions ? (r.positive / r.mentions) * 100 : 0;
          const neg = r.mentions ? (r.negative / r.mentions) * 100 : 0;
          return (
            <li key={r.category}>
              <button
                type="button"
                onClick={() => onSelect(r.category)}
                className="flex w-full items-center gap-3 rounded-[var(--radius-sm)] px-1 py-1 text-left text-sm hover:bg-slate-50"
              >
                <span className="w-28 shrink-0">{t(`category.${r.category}` as MessageKey)}</span>
                <span className="flex h-2.5 flex-1 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
                  <span className="h-full bg-positive-chart" style={{ width: `${pos}%` }} />
                  <span className="h-full bg-negative-chart" style={{ width: `${neg}%` }} />
                </span>
                <span className="tabular w-36 shrink-0 text-right text-xs text-muted">
                  {formatNumber(r.mentions)} · {pctLabel(r.mention_pct, (n) => formatNumber(n))} · {formatNumber(r.negative)}{" "}
                  {t("sentiment.negative").toLowerCase()}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {s.analysed > s.covered ? <p className="mt-2 text-xs text-muted">{t("aspects.legacy", { n: s.analysed - s.covered })}</p> : null}
    </Card>
  );
}
