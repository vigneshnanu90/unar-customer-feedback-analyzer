import { AlertTriangle, ArrowLeftRight, CheckCircle2, Download, LoaderCircle, RotateCcw, ShieldCheck, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { reportPdfUrl, type Report } from "@/api/client";
import { useReport, useRequestInsights, useWeeks } from "@/api/hooks";
import { useActiveAnalysis } from "@/components/ActiveAnalysis";
import { toSearch } from "@/features/reviews/filters";
import { ModeBadge } from "@/components/StatusBadges";
import { EmptyState, ErrorState, PageHeader, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { FadeIn } from "@/creative/motion";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { pctLabel } from "@/lib/utils";

/** Monday a week earlier, as YYYY-MM-DD (dates are calendar days; computed in UTC to avoid DST drift). */
function previousWeek(weekStart: string): string {
  const d = new Date(`${weekStart}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 7);
  return d.toISOString().slice(0, 10);
}

function ReviewChips({ ids, total }: { ids: string[]; total: number }) {
  const { t } = useI18n();
  const shown = ids.slice(0, 8);
  return (
    <div className="mt-2">
      <p className="text-xs font-medium text-muted">{t("report.supporting")}</p>
      <ul className="mt-1 flex flex-wrap gap-1.5">
        {shown.map((id) => (
          <li key={id}>
            <Link
              to={`/reviews?q=${encodeURIComponent(id)}`}
              className="rounded-full border border-border bg-surface px-2 py-0.5 font-mono text-[11px] text-muted hover:border-primary hover:text-primary"
            >
              {id}
            </Link>
          </li>
        ))}
        {total > shown.length && <li className="px-1 text-xs text-muted">+{total - shown.length}</li>}
      </ul>
    </div>
  );
}

/**
 * Every HIGH complaint is accounted for: the AI themes cite some, and this section lists the open ones they leave
 * out, grouped by topic, with a link to the full filtered list. Counts come from stored reviews (no AI). A resolved
 * complaint is counted, never shown as a current incident. Hidden when there is nothing to list.
 */
export function CoverageSection({ report }: { report: Report }) {
  const { t, formatNumber } = useI18n();
  const cov = report.coverage;
  if (!cov || (cov.critical.length === 0 && (report.status !== "ready" || cov.other.length === 0))) return null;
  const themed = report.status === "ready" && report.complaints.length > 0;
  const drill = (category: string, urgency: string[]) =>
    `/reviews?${toSearch({ urgency, category: [category], status: ["open"], date_from: report.week_start, date_to: report.week_end }).toString()}`;
  return (
    <section aria-labelledby="coverage-heading" className="flex flex-col gap-4" data-testid="report-coverage">
      {cov.critical.length > 0 && (
        <div className="rounded-[var(--radius-lg)] border border-negative-fg/30 bg-negative-bg/40 p-5">
          <h3 id="coverage-heading" className="flex items-center gap-2 text-lg font-semibold">
            <AlertTriangle className="size-5 text-negative-fg" aria-hidden="true" />
            {t(themed ? "report.coverageTitle" : "report.coverageTitleNoThemes")}
          </h3>
          <p className="mt-1 text-sm text-muted">
            {t(themed ? "report.coverageHint" : "report.coverageHintNoThemes", { count: formatNumber(cov.high_uncited_open) })}
          </p>
          <ul className="mt-4 flex flex-col gap-4">
            {cov.critical.map((g) => (
              <li key={g.category} className="min-w-0">
                <p className="font-semibold">
                  {t(`category.${g.category}` as MessageKey)}
                  <span className="tabular ml-2 text-sm font-medium text-ink">
                    {t(g.open === 1 ? "report.coverageOpenOne" : "report.coverageOpen", { count: formatNumber(g.open) })}
                    {g.resolved > 0 && ` · ${t("report.coverageResolved", { count: formatNumber(g.resolved) })}`}
                  </span>
                </p>
                <ReviewChips ids={g.open_review_ids} total={g.open} />
                <Link to={drill(g.category, ["high"])} className="mt-2 inline-flex min-h-6 items-center text-xs font-medium text-primary hover:underline">
                  {t("report.coverageViewAll")}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      {report.status === "ready" && cov.other.length > 0 && (
        <p className="text-sm text-muted" data-testid="report-coverage-other">
          {t("report.coverageOther")}{" "}
          {cov.other.map((g, i) => (
            <span key={g.category}>
              {i > 0 && ", "}
              <Link to={drill(g.category, ["medium", "low"])} className="font-medium text-ink hover:text-primary hover:underline">
                {t(`category.${g.category}` as MessageKey)} {formatNumber(g.open)}
              </Link>
            </span>
          ))}
        </p>
      )}
    </section>
  );
}

function Verified({ report }: { report: Report }) {
  const { t, formatNumber } = useI18n();
  const v = report.verified;
  const items: [string, string][] = [
    [t("report.reviewsInWeek"), formatNumber(v.reviews)],
    [t("report.analysed"), formatNumber(v.analysed)],
    [t("report.meanRating"), v.mean_rating === null ? "—" : `${formatNumber(v.mean_rating, { maximumFractionDigits: 2 })}★`],
    [t("report.positive"), `${formatNumber(v.positive)} · ${pctLabel(v.positive_pct, (n) => formatNumber(n))}`],
    [t("report.negative"), `${formatNumber(v.negative)} · ${pctLabel(v.negative_pct, (n) => formatNumber(n))}`],
    [t("report.high"), formatNumber(v.high_urgency)],
    [t("report.highOpen"), formatNumber(v.high_open)],
  ];
  return (
    <aside aria-labelledby="verified-heading" className="rounded-[var(--radius-lg)] border border-border bg-surface p-5 shadow-[var(--shadow-card)]">
      <h2 id="verified-heading" className="flex items-center gap-2 text-sm font-semibold">
        <ShieldCheck className="size-4 text-positive-fg" aria-hidden="true" />
        {t("report.verified")}
      </h2>
      <p className="mt-1 text-xs text-muted">{t("report.verifiedHint")}</p>
      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4 lg:grid-cols-2">
        {items.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="tabular text-lg font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      {v.by_category_negative.length > 0 && (
        <div className="mt-4 border-t border-border pt-3">
          <p className="text-xs font-medium text-muted">{t("report.negByTopic")}</p>
          <ul className="mt-2 flex flex-col gap-1.5">
            {v.by_category_negative.map((b) => (
              <li key={b.key} className="flex items-center gap-2 text-sm">
                <span className="w-28 shrink-0">{t(`category.${b.key}` as MessageKey)}</span>
                <span className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
                  <span className="block h-full rounded-full bg-negative-chart" style={{ width: `${b.pct ?? 0}%` }} />
                </span>
                <span className="tabular w-16 text-right text-xs text-muted">
                  {b.count} · {pctLabel(b.pct, (n) => formatNumber(n))}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </aside>
  );
}

const STATE_TEXT: Record<Exclude<Report["status"], "ready">, MessageKey> = {
  not_started: "report.notStarted",
  pending: "report.pending",
  processing: "report.processing",
  ai_unavailable: "report.unavailable",
  insufficient_data: "report.insufficient",
};

/** Insight generation state, announced politely to screen readers. The verified numbers are shown regardless. */
function InsightsState({ status, requestFailed, busy, onRetry }: {
  status: Exclude<Report["status"], "ready">;
  requestFailed: boolean;
  busy: boolean;
  onRetry: () => void;
}) {
  const { t } = useI18n();
  const working = status === "not_started" || status === "pending" || status === "processing";
  const canRetry = status === "ai_unavailable" || requestFailed;
  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy={working && !requestFailed}
      className="mt-6 flex flex-wrap items-center gap-3 rounded-[var(--radius-md)] bg-slate-100 p-4 text-sm text-muted"
    >
      {working && !requestFailed ? (
        <LoaderCircle className="size-4 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      ) : null}
      <p className="min-w-0 flex-1">{requestFailed ? t("report.requestFailed") : t(STATE_TEXT[status])}</p>
      {canRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry} disabled={busy}>
          <RotateCcw aria-hidden="true" />
          {t("common.retry")}
        </Button>
      ) : null}
    </div>
  );
}

export function ReportsPage() {
  const { t, formatDate, formatNumber } = useI18n();
  const { analysisId, analysis, loading } = useActiveAnalysis();
  const weeks = useWeeks(analysisId);
  const [chosenWeek, setWeek] = useState<string | undefined>();
  // Latest week by default, and whenever the chosen week is not in this batch.
  const week = weeks.data?.some((w) => w.week_start === chosenWeek) ? chosenWeek : weeks.data?.[0]?.week_start;

  const report = useReport(analysisId, week);
  const requestInsights = useRequestInsights(analysisId);
  const status = report.data?.status;
  // Opening a week with no insights for its current data asks for them once (the server de-duplicates; this ref
  // only avoids re-sending on every render). Failed generation is never retried automatically: the user decides.
  const requested = useRef(new Set<string>());
  useEffect(() => {
    if (!analysisId || !week || status !== "not_started") return;
    const key = `${analysisId}|${week}`;
    if (requested.current.has(key)) return;
    requested.current.add(key);
    requestInsights.mutate(week);
  }, [analysisId, week, status, requestInsights]);

  if (!loading && !analysisId) {
    return (
      <>
        <PageHeader title={t("report.title")} />
        <EmptyState title={t("dash.empty")}>
          <Button asChild>
            <Link to="/">{t("entry.tryDemo")}</Link>
          </Button>
        </EmptyState>
      </>
    );
  }

  const r = report.data;
  return (
    <>
      <PageHeader
        title={t("report.title")}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {analysis?.filename} <ModeBadge mode={analysis?.mode} short />
          </span>
        }
        actions={
          weeks.data && weeks.data.length > 0 ? (
            <label className="flex items-center gap-2 text-xs text-muted">
              {t("report.week")}
              <Select value={week} onChange={(e) => setWeek(e.target.value)} className="h-8 text-xs">
                {weeks.data.map((w) => (
                  <option key={w.week_start} value={w.week_start}>
                    {formatDate(w.week_start, { day: "numeric", month: "short" })} – {formatDate(w.week_end, { day: "numeric", month: "short", year: "numeric" })} ·{" "}
                    {w.reviews}
                  </option>
                ))}
              </Select>
            </label>
          ) : null
        }
      />

      {weeks.isError || report.isError ? (
        <ErrorState error={weeks.error ?? report.error} onRetry={() => void (weeks.refetch(), report.refetch())} />
      ) : weeks.data && weeks.data.length === 0 ? (
        <EmptyState title={t("report.insufficient")} />
      ) : !r ? (
        <Loading className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="flex flex-col gap-4">
            <Skeleton className="h-10 w-2/3" />
            <Skeleton className="h-40" />
            <Skeleton className="h-40" />
          </div>
          <Skeleton className="h-80" />
        </Loading>
      ) : (
        <FadeIn className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
          <article className="max-w-[720px]">
            <header className="border-b border-border pb-5">
              <p className="text-xs font-medium uppercase tracking-wider text-primary">{t("report.title")}</p>
              <h2 className="mt-1 text-2xl font-semibold tracking-tight">
                {t("report.weekRange", {
                  start: formatDate(r.week_start, { day: "numeric", month: "long" }),
                  end: formatDate(r.week_end, { day: "numeric", month: "long", year: "numeric" }),
                })}
              </h2>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <ModeBadge mode={r.mode} />
              </div>
              {/* PDF works with or without insights: without them it is a statistics-only report. */}
              <div className="mt-4 flex flex-wrap gap-2">
                <Button variant="secondary" size="sm" asChild>
                  <a href={reportPdfUrl(r.week_start, analysisId)} download>
                    <Download aria-hidden="true" />
                    {t("report.pdf")}
                  </a>
                </Button>
                <Button variant="ghost" size="sm" asChild>
                  <Link to={`/compare?mode=custom&week=${r.week_start}&against=${previousWeek(r.week_start)}`}>
                    <ArrowLeftRight aria-hidden="true" />
                    {t("report.compareLink")}
                  </Link>
                </Button>
              </div>
            </header>

            {r.status !== "ready" ? (
              <InsightsState
                status={r.status}
                requestFailed={requestInsights.isError && requestInsights.variables === week}
                busy={requestInsights.isPending && requestInsights.variables === week}
                onRetry={() => week && requestInsights.mutate(week)}
              />
            ) : (
              <div className="flex flex-col gap-10 pt-6 text-[15px] leading-relaxed">
                <section aria-labelledby="complaints-heading">
                  <h3 id="complaints-heading" className="flex items-center gap-2 text-lg font-semibold">
                    <ThumbsDown className="size-5 text-negative-fg" aria-hidden="true" />
                    {t("report.complaints")}
                  </h3>
                  <ol className="mt-4 flex flex-col gap-5">
                    {r.complaints.map((c, i) => (
                      <li key={c.title} className="flex gap-4">
                        <span className="tabular flex size-7 shrink-0 items-center justify-center rounded-full bg-negative-bg text-sm font-semibold text-negative-fg">
                          {i + 1}
                        </span>
                        <div className="min-w-0">
                          <p className="font-semibold">{c.title}</p>
                          <p className="text-muted">{c.explanation}</p>
                          <p className="tabular mt-1 text-xs font-medium text-ink">
                            {t(c.count === 1 ? "report.shareOne" : "report.share", { count: formatNumber(c.count), pct: pctLabel(c.share_pct, (n) => formatNumber(n)) })}
                          </p>
                          <ReviewChips ids={c.review_ids} total={c.count} />
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>

                {r.praises.length > 0 && (
                  <section aria-labelledby="praises-heading">
                    <h3 id="praises-heading" className="flex items-center gap-2 text-lg font-semibold">
                      <ThumbsUp className="size-5 text-positive-fg" aria-hidden="true" />
                      {t("report.praises")}
                    </h3>
                    <ul className="mt-4 flex flex-col gap-5">
                      {r.praises.map((p) => (
                        <li key={p.title}>
                          <p className="font-semibold">{p.title}</p>
                          <p className="text-muted">{p.explanation}</p>
                          <p className="tabular mt-1 text-xs font-medium">
                            {t(p.count === 1 ? "report.sharePraiseOne" : "report.sharePraise", { count: formatNumber(p.count), pct: pctLabel(p.share_pct, (n) => formatNumber(n)) })}
                          </p>
                          <ReviewChips ids={p.review_ids} total={p.count} />
                        </li>
                      ))}
                    </ul>
                  </section>
                )}

                <section aria-labelledby="actions-heading" className="rounded-[var(--radius-lg)] border border-primary-soft bg-primary-soft/40 p-5">
                  <h3 id="actions-heading" className="flex items-center gap-2 text-lg font-semibold">
                    <CheckCircle2 className="size-5 text-primary" aria-hidden="true" />
                    {t("report.actions")}
                  </h3>
                  <ol className="mt-4 flex flex-col gap-4">
                    {r.actions.map((a, i) => (
                      <li key={a.action} className="flex gap-3">
                        <span className="tabular flex size-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-white">
                          {i + 1}
                        </span>
                        <div className="min-w-0">
                          <p className="font-medium">{a.action}</p>
                          <p className="text-sm text-muted">{a.rationale}</p>
                          <ReviewChips ids={a.review_ids} total={a.review_ids.length} />
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>
              </div>
            )}
            <div className="pt-8">
              <CoverageSection report={r} />
            </div>
          </article>
          <div className="lg:sticky lg:top-20 lg:self-start">
            <Verified report={r} />
          </div>
        </FadeIn>
      )}
    </>
  );
}
