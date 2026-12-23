import { AlertTriangle, ArrowDownRight, ArrowUpRight, Download, FileText, LoaderCircle, Sparkles } from "lucide-react";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { reportPdfUrl, type Comparison, type DistributionDelta } from "@/api/client";
import { useCompare, useCompareNarrative, useCompareWeeks, type CompareParams, type ReviewFilters } from "@/api/hooks";
import { ModeBadge } from "@/components/StatusBadges";
import { EmptyState, ErrorState, PageHeader, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { FadeIn } from "@/creative/motion";
import { toSearch } from "@/features/reviews/filters";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { cn, pctLabel } from "@/lib/utils";
import { DeltaBadge, formatMetricValue, formatPp, metricLabel } from "./delta";

const MODES: CompareParams["mode"][] = ["latest", "this_week", "custom"];
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Comparison settings live in the URL (mode and two dates only), so every comparison is linkable. */
function useCompareParams(): [CompareParams, (p: CompareParams) => void] {
  const [params, setParams] = useSearchParams();
  const value = useMemo<CompareParams>(() => {
    const raw = params.get("mode");
    const mode = MODES.includes(raw as CompareParams["mode"]) ? (raw as CompareParams["mode"]) : "latest";
    const week = params.get("week") ?? undefined;
    const against = params.get("against") ?? undefined;
    return mode === "custom"
      ? { mode, week: week && ISO_DATE.test(week) ? week : undefined, against: against && ISO_DATE.test(against) ? against : undefined }
      : { mode };
  }, [params]);
  const set = (p: CompareParams) => {
    const next = new URLSearchParams({ mode: p.mode });
    if (p.mode === "custom") {
      if (p.week) next.set("week", p.week);
      if (p.against) next.set("against", p.against);
    }
    setParams(next, { replace: true });
  };
  return [value, set];
}

/** Link to the matching reviews of one week across all batches (deduplicated). */
export function drillLink(weekStart: string, filters: ReviewFilters): string {
  return `/reviews?${toSearch(filters, { kind: "all", week_start: weekStart }).toString()}`;
}

function WeekCard({ title, week, duplicates }: { title: string; week: Comparison["current"]; duplicates?: number }) {
  const { t, formatDate } = useI18n();
  return (
    <Card className="flex flex-col gap-1 p-4">
      <span className="text-xs font-medium text-muted">{title}</span>
      <span className="text-base font-semibold">
        {formatDate(week.week_start, { day: "numeric", month: "short" })} – {formatDate(week.week_end)}
      </span>
      <span className="tabular text-xs text-muted">{t("compare.reviews", { n: week.uploaded, a: week.analysed })}</span>
      <span className="flex flex-wrap gap-1">
        {week.modes.map((m) => (
          <ModeBadge key={m} mode={m} short />
        ))}
      </span>
      {duplicates ? <span className="text-xs text-muted">{t("compare.duplicates", { n: duplicates })}</span> : null}
    </Card>
  );
}

function Verdict({ cmp }: { cmp: Comparison }) {
  const { t, formatNumber } = useI18n();
  const v = cmp.category_verdict;
  const row = (key: string | null | undefined) => cmp.categories.find((c) => c.key === key);
  const items = [
    { key: v.most_improved, label: t("compare.mostImproved"), icon: ArrowDownRight, tone: "text-positive-fg bg-positive-bg" },
    { key: v.most_deteriorated, label: t("compare.mostDeteriorated"), icon: ArrowUpRight, tone: "text-negative-fg bg-negative-bg" },
  ];
  return (
    <section aria-labelledby="verdict-heading" className="flex flex-col gap-2">
      <h2 id="verdict-heading" className="sr-only">
        {t("compare.mostImproved")} / {t("compare.mostDeteriorated")}
      </h2>
      {v.reason && !v.most_improved && !v.most_deteriorated ? (
        <p className="rounded-[var(--radius-md)] bg-slate-100 p-3 text-sm text-muted">{t(`compare.noVerdict.${v.reason}` as MessageKey)}</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {items.map(({ key, label, icon: Icon, tone }) => {
            const r = row(key);
            return (
              <Card key={label} className="flex flex-col gap-2 p-4">
                <span className="text-xs font-medium text-muted">{label}</span>
                {key && r ? (
                  <>
                    <span className="flex items-center gap-2 text-lg font-semibold">
                      <span className={cn("flex size-7 items-center justify-center rounded-full", tone)}>
                        <Icon className="size-4" aria-hidden="true" />
                      </span>
                      {t(`category.${key}` as MessageKey)}
                    </span>
                    <span className="tabular text-sm text-muted">
                      {t("compare.topicShare")}: {pctLabel(r.previous_pct, (n) => formatNumber(n))} →{" "}
                      {pctLabel(r.current_pct, (n) => formatNumber(n))} ({formatPp(r.change_pp, formatNumber)})
                    </span>
                    <Link
                      to={drillLink(cmp.current.week_start, { category: [key], sentiment: ["negative"] })}
                      className="text-sm font-medium text-primary underline-offset-2 hover:underline"
                    >
                      {t("compare.viewReviews")}
                    </Link>
                  </>
                ) : (
                  <span className="text-sm text-muted">—</span>
                )}
              </Card>
            );
          })}
        </div>
      )}
      <p className="text-xs text-muted">{t("compare.verdictBasis", { n: v.min_sample })}</p>
    </section>
  );
}

function MetricTable({ cmp }: { cmp: Comparison }) {
  const { t, formatNumber } = useI18n();
  const metrics = cmp.metrics.filter((m) => m.id !== "reviews" && m.id !== "analysed");
  const minSample = cmp.category_verdict.min_sample;
  return (
    <Card className="overflow-x-auto" tabIndex={0} role="region" aria-label={t("compare.title")}>
      <table className="w-full min-w-[34rem] text-sm">
        <caption className="sr-only">{t("compare.title")}</caption>
        <thead>
          <tr className="border-b border-border text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2.5 font-medium">{t("compare.metric")}</th>
            <th scope="col" className="px-4 py-2.5 text-right font-medium">{t("compare.previous")}</th>
            <th scope="col" className="px-4 py-2.5 text-right font-medium">{t("compare.current")}</th>
            <th scope="col" className="px-4 py-2.5 font-medium">{t("compare.change")}</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((m) => (
            <tr key={m.id} className="border-b border-border last:border-0">
              <th scope="row" className="px-4 py-2.5 text-left font-medium">
                {metricLabel(t, m)}
                {m.low_sample ? (
                  <span className="ml-1.5 inline-flex items-center gap-0.5 text-xs font-normal text-medium-fg" title={t("compare.lowSample", { n: minSample })}>
                    <AlertTriangle className="size-3" aria-hidden="true" />
                    <span className="sr-only">{t("compare.lowSample", { n: minSample })}</span>
                  </span>
                ) : null}
              </th>
              <td className="tabular px-4 py-2.5 text-right text-muted">{formatMetricValue(m, "previous", formatNumber)}</td>
              <td className="tabular px-4 py-2.5 text-right font-semibold">{formatMetricValue(m, "current", formatNumber)}</td>
              <td className="px-4 py-2.5">
                <span className="flex flex-wrap items-center gap-1.5">
                  <DeltaBadge metric={m} />
                  {m.kind !== "rate" && m.relative_change_pct !== null && m.relative_change_pct !== undefined ? (
                    <span className="tabular text-xs text-muted">
                      {t("compare.relative", { pct: `${m.relative_change_pct > 0 ? "+" : ""}${formatNumber(m.relative_change_pct, { maximumFractionDigits: 1 })}` })}
                    </span>
                  ) : null}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function ShareTable({
  title,
  rows,
  label,
  drill,
  note,
}: {
  title: string;
  rows: DistributionDelta[];
  label: (key: string) => string;
  drill?: (key: string) => string;
  note?: string;
}) {
  const { t, formatNumber } = useI18n();
  const shown = rows.filter((r) => r.current_count || r.previous_count);
  return (
    <Card className="flex flex-col p-4">
      <h3 className="text-sm font-semibold">{title}</h3>
      {note ? <p className="mt-0.5 text-xs text-muted">{note}</p> : null}
      {shown.length === 0 ? (
        <p className="mt-3 text-sm text-muted">—</p>
      ) : (
        <table className="mt-2 w-full text-sm">
          <thead className="sr-only">
            <tr>
              <th scope="col">{title}</th>
              <th scope="col">{t("compare.previous")}</th>
              <th scope="col">{t("compare.current")}</th>
              <th scope="col">{t("compare.change")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => {
              return (
                <tr key={r.key} className="border-b border-border/70 last:border-0">
                  <th scope="row" className="py-1.5 pr-2 text-left font-normal">
                    {drill ? (
                      <Link to={drill(r.key)} className="text-ink underline-offset-2 hover:text-primary hover:underline">
                        {label(r.key)}
                      </Link>
                    ) : (
                      label(r.key)
                    )}
                  </th>
                  <td className="tabular py-1.5 text-right text-xs text-muted">
                    {r.previous_count} · {pctLabel(r.previous_pct, (n) => formatNumber(n))}
                  </td>
                  <td className="tabular py-1.5 text-right text-xs font-medium">
                    {r.current_count} · {pctLabel(r.current_pct, (n) => formatNumber(n))}
                  </td>
                  <td className={cn("tabular w-20 py-1.5 text-right text-xs", r.change_pp ? "text-ink" : "text-muted")}>
                    {formatPp(r.change_pp, formatNumber)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Card>
  );
}

function Narrative({ params, cmp }: { params: CompareParams; cmp: Comparison }) {
  const { t } = useI18n();
  const narrative = useCompareNarrative();
  const data = narrative.data?.fingerprint === cmp.fingerprint ? narrative.data : undefined;
  const label = (id: string) => {
    if (id.startsWith("category:")) return t(`category.${id.slice(9)}` as MessageKey);
    const m = cmp.metrics.find((x) => x.id === id);
    return m ? metricLabel(t, m) : id;
  };
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <Sparkles className="size-4 text-primary" aria-hidden="true" />
          {t("compare.narrativeTitle")}
        </h2>
        {!data ? (
          <Button size="sm" variant="secondary" disabled={narrative.isPending} onClick={() => narrative.mutate(params)}>
            {narrative.isPending ? <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <FileText aria-hidden="true" />}
            {t("compare.narrative")}
          </Button>
        ) : null}
      </div>
      <div aria-live="polite">
        {narrative.isError ? <p className="mt-3 text-sm text-muted">{t("compare.narrativeUnavailable")}</p> : null}
        {data?.status === "ai_unavailable" ? <p className="mt-3 text-sm text-muted">{t("compare.narrativeUnavailable")}</p> : null}
        {data?.status === "insufficient_data" ? <p className="mt-3 text-sm text-muted">{t("compare.narrativeInsufficient")}</p> : null}
        {data?.status === "ready" ? (
          <div className="mt-3 flex flex-col gap-2">
            {data.headline ? <p className="text-[15px] font-medium">{data.headline}</p> : null}
            <ul className="flex flex-col gap-2">
              {data.points.map((p, i) => (
                <li key={i} className="text-sm">
                  {p.text}{" "}
                  <span className="inline-flex flex-wrap gap-1 align-middle">
                    {p.metric_ids.map((id) => (
                      <span key={id} className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] text-muted">
                        {label(id)}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
            <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <ModeBadge mode={data.mode} short />
              {data.mode === "demo" ? t("compare.narrativeDemo") : t("compare.narrativeNote", { provider: data.provider, mode: data.mode })}
            </p>
          </div>
        ) : null}
      </div>
    </Card>
  );
}

export function ComparePage() {
  const { t, formatDate } = useI18n();
  const [params, setParams] = useCompareParams();
  const weeks = useCompareWeeks();
  const cmp = useCompare(params);
  const c = cmp.data;
  const weekOptions = weeks.data ?? [];

  const pickCustom = () => {
    const [latest, previous] = weekOptions;
    setParams({ mode: "custom", week: params.week ?? latest?.week_start, against: params.against ?? previous?.week_start ?? latest?.week_start });
  };

  return (
    <>
      <PageHeader
        title={t("compare.title")}
        subtitle={t("compare.subtitle")}
        actions={
          c && c.current.uploaded > 0 ? (
            <Button variant="secondary" asChild>
              <a href={reportPdfUrl(c.current.week_start)} download>
                <Download aria-hidden="true" />
                {t("report.pdfAll")}
              </a>
            </Button>
          ) : null
        }
      />

      <fieldset className="mb-5 flex flex-wrap items-end gap-3">
        <legend className="sr-only">{t("compare.mode")}</legend>
        <div role="radiogroup" aria-label={t("compare.mode")} className="flex flex-wrap rounded-[var(--radius-sm)] border border-border bg-surface p-0.5">
          {MODES.map((m) => (
            <button
              key={m}
              type="button"
              role="radio"
              aria-checked={params.mode === m}
              onClick={() => (m === "custom" ? pickCustom() : setParams({ mode: m }))}
              className={cn(
                "rounded-[4px] px-3 py-1.5 text-xs font-medium",
                params.mode === m ? "bg-primary text-white" : "text-muted hover:text-ink",
              )}
            >
              {t(`compare.mode.${m}` as MessageKey)}
            </button>
          ))}
        </div>
        {params.mode === "custom" ? (
          <>
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("compare.week")}
              <Select value={params.week ?? ""} onChange={(e) => setParams({ ...params, week: e.target.value })} className="h-8 text-xs">
                {weekOptions.map((w) => (
                  <option key={w.week_start} value={w.week_start}>
                    {formatDate(w.week_start)} · {w.reviews}
                  </option>
                ))}
              </Select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("compare.against")}
              <Select value={params.against ?? ""} onChange={(e) => setParams({ ...params, against: e.target.value })} className="h-8 text-xs">
                {weekOptions.map((w) => (
                  <option key={w.week_start} value={w.week_start}>
                    {formatDate(w.week_start)} · {w.reviews}
                  </option>
                ))}
              </Select>
            </label>
          </>
        ) : null}
      </fieldset>

      {cmp.isError ? (
        <ErrorState error={cmp.error} onRetry={() => void cmp.refetch()} />
      ) : !c ? (
        params.mode === "custom" && weeks.isSuccess && weekOptions.length === 0 ? (
          <EmptyState title={t("compare.empty")} />
        ) : (
          <Loading className="flex flex-col gap-3">
            <Skeleton className="h-24" />
            <Skeleton className="h-72" />
          </Loading>
        )
      ) : c.current.uploaded === 0 && c.previous.uploaded === 0 ? (
        <EmptyState title={t("compare.empty")}>
          <Button asChild>
            <Link to="/">{t("entry.tryDemo")}</Link>
          </Button>
        </EmptyState>
      ) : (
        <FadeIn className="flex flex-col gap-5">
          {c.warnings.length > 0 ? (
            <ul role="status" className="flex flex-col gap-1.5 rounded-[var(--radius-md)] bg-medium-bg p-3 text-sm text-medium-fg">
              {c.warnings.map((w) => (
                <li key={w} className="flex gap-2">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                  {t(`compare.warning.${w}` as MessageKey, { n: c.category_verdict.min_sample })}
                </li>
              ))}
            </ul>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-2">
            <WeekCard title={t("compare.previous")} week={c.previous} />
            <WeekCard title={t("compare.current")} week={c.current} duplicates={c.scope.duplicates_removed} />
          </div>

          <Verdict cmp={c} />
          <MetricTable cmp={c} />
          <Narrative params={params} cmp={c} />

          <section aria-labelledby="breakdowns" className="flex flex-col gap-3">
            <h2 id="breakdowns" className="text-sm font-semibold">
              {t("compare.distributions")}
            </h2>
            <div className="grid gap-3 lg:grid-cols-2">
              <ShareTable
                title={t("compare.topics")}
                note={t("compare.verdictBasis", { n: c.category_verdict.min_sample })}
                rows={c.categories}
                label={(k) => t(`category.${k}` as MessageKey)}
                drill={(k) => drillLink(c.current.week_start, { category: [k], sentiment: ["negative"] })}
              />
              <ShareTable
                title={t("compare.aspects")}
                note={t("compare.aspectsNote", { prev: c.aspects.previous_covered, cur: c.aspects.current_covered })}
                rows={c.aspects.negative_mentions}
                label={(k) => t(`category.${k}` as MessageKey)}
                drill={(k) => drillLink(c.current.week_start, { aspect: [k], aspect_sentiment: ["negative"] })}
              />
              <ShareTable
                title={t("dash.sentiment")}
                rows={c.sentiment}
                label={(k) => t(`sentiment.${k}` as MessageKey)}
                drill={(k) => drillLink(c.current.week_start, { sentiment: [k] })}
              />
              <ShareTable
                title={t("filter.urgency")}
                rows={c.urgency}
                label={(k) => t(`urgency.${k}` as MessageKey)}
                drill={(k) => drillLink(c.current.week_start, { urgency: [k] })}
              />
              <ShareTable title={t("dash.platform")} rows={c.platform} label={(k) => k} drill={(k) => drillLink(c.current.week_start, { platform: [k] })} />
              <ShareTable title={t("dash.language")} rows={c.language} label={(k) => k} drill={(k) => drillLink(c.current.week_start, { language: [k] })} />
            </div>
          </section>
        </FadeIn>
      )}
    </>
  );
}
