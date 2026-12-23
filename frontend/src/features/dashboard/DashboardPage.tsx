import { AlertTriangle, ArrowLeftRight, MessageSquareText, Star, ThumbsDown, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { isActive, useAnalysisStatus, useDashboard } from "@/api/hooks";
import { useActiveAnalysis } from "@/components/ActiveAnalysis";
import { ModeBadge } from "@/components/StatusBadges";
import { EmptyState, ErrorState, PageHeader } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { FadeIn } from "@/creative/motion";
import { toSearch } from "@/features/reviews/filters";
import type { ReviewFilters } from "@/api/hooks";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { cn, pctLabel } from "@/lib/utils";
import { ChartCard, SENTIMENT_COLORS, TrendCard } from "./charts";
import { AspectCard, CompareStrip } from "./CompareStrip";

function Kpi({ icon: Icon, label, value, hint, tone, to }: { icon: LucideIcon; label: string; value: string; hint: string; tone?: "high"; to?: string }) {
  const body = (
    <Card className={cn("flex h-full flex-col gap-2 p-4 transition-colors", to && "hover:border-primary/40")}>
      <span className="flex items-center gap-2 text-xs font-medium text-muted">
        <Icon className={cn("size-4", tone === "high" ? "text-high-fg" : "text-primary")} aria-hidden="true" />
        {label}
      </span>
      <span className={cn("tabular text-2xl font-semibold tracking-tight", tone === "high" && "text-high-fg")}>{value}</span>
      <span className="text-xs text-muted">{hint}</span>
    </Card>
  );
  return to ? (
    <Link to={to} className="block rounded-[var(--radius-md)]">
      {body}
    </Link>
  ) : (
    body
  );
}

export function DashboardPage() {
  const { t, formatNumber } = useI18n();
  const navigate = useNavigate();
  const { analysisId, analysis, loading } = useActiveAnalysis();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const status = useAnalysisStatus(analysisId);
  const running = isActive(status.data?.status);
  const dash = useDashboard(analysisId, from, to, running);
  const [params, setParams] = useSearchParams();
  const comparing = params.get("compare") === "1";
  const toggleCompare = () => {
    const next = new URLSearchParams(params);
    if (comparing) next.delete("compare");
    else next.set("compare", "1");
    setParams(next, { replace: true });
  };

  const drill = (patch: ReviewFilters) => {
    const f: ReviewFilters = { ...patch };
    if (from && !f.date_from) f.date_from = from;
    if (to && !f.date_to) f.date_to = to;
    navigate(`/reviews?${toSearch(f).toString()}`);
  };

  if (!loading && !analysisId) {
    return (
      <>
        <PageHeader title={t("dash.title")} />
        <EmptyState title={t("dash.empty")}>
          <div className="flex gap-2">
            <Button asChild>
              <Link to="/">{t("entry.tryDemo")}</Link>
            </Button>
            <Button variant="secondary" asChild>
              <Link to="/upload">{t("entry.upload")}</Link>
            </Button>
          </div>
        </EmptyState>
      </>
    );
  }

  const d = dash.data;
  return (
    <>
      <PageHeader
        title={t("dash.title")}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {analysis?.filename}
            <ModeBadge mode={analysis?.mode} short />
          </span>
        }
        actions={
          <fieldset className="flex flex-wrap items-center gap-2">
            <legend className="sr-only">{t("dash.dateRange")}</legend>
            <label className="flex items-center gap-1.5 text-xs text-muted">
              {t("common.from")}
              <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="h-8 w-[9.5rem] text-xs" />
            </label>
            <label className="flex items-center gap-1.5 text-xs text-muted">
              {t("common.to")}
              <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="h-8 w-[9.5rem] text-xs" />
            </label>
            {(from || to) && (
              <Button variant="ghost" size="sm" onClick={() => (setFrom(""), setTo(""))}>
                {t("common.clear")}
              </Button>
            )}
            <Button variant={comparing ? "primary" : "secondary"} size="sm" aria-pressed={comparing} onClick={toggleCompare}>
              <ArrowLeftRight aria-hidden="true" />
              {t("dash.compareToggle")}
            </Button>
          </fieldset>
        }
      />

      {dash.isError ? (
        <ErrorState error={dash.error} onRetry={() => void dash.refetch()} />
      ) : !d ? (
        <div className="flex flex-col gap-4" aria-busy="true" aria-label={t("common.loading")}>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-[108px]" />
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-[300px]" />
            ))}
          </div>
        </div>
      ) : (
        <FadeIn className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi
              icon={MessageSquareText}
              label={t("dash.kpi.analysed")}
              value={formatNumber(d.totals.analysed)}
              hint={`${t("common.of")} ${formatNumber(d.totals.uploaded)} · ${d.totals.failed} ${t("triage.needs_review").toLowerCase()}`}
            />
            <Kpi
              icon={Star}
              label={t("dash.kpi.rating")}
              value={d.mean_rating.value === null ? "—" : `${formatNumber(d.mean_rating.value, { maximumFractionDigits: 2 })}★`}
              hint={d.denominators.mean_rating}
            />
            <Kpi
              icon={ThumbsDown}
              label={t("dash.kpi.negative")}
              value={pctLabel(d.negative_share.pct, (n) => formatNumber(n))}
              hint={`${formatNumber(d.negative_share.count)} / ${d.denominators.sentiment}`}
              to={`/reviews?sentiment=negative`}
            />
            <Kpi
              icon={AlertTriangle}
              tone="high"
              label={t("dash.kpi.high")}
              value={formatNumber(d.urgent.high_open)}
              hint={t("dash.kpi.highHint", { resolved: d.urgent.high_resolved, total: d.urgent.high_total })}
              to="/urgent"
            />
          </div>

          {comparing && analysisId ? <CompareStrip analysisId={analysisId} /> : null}

          <p className="text-xs text-muted">{t("dash.chartHint")}</p>

          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard
              kind="donut"
              title={t("dash.sentiment")}
              denominator={d.denominators.sentiment}
              buckets={d.sentiment}
              colors={SENTIMENT_COLORS}
              label={(k) => t(`sentiment.${k}` as MessageKey)}
              onSelect={(k) => drill({ sentiment: [k] })}
            />
            <ChartCard
              kind="bars"
              title={t("dash.category")}
              denominator={d.denominators.category}
              buckets={d.category}
              label={(k) => t(`category.${k}` as MessageKey)}
              onSelect={(k) => drill({ category: [k] })}
            />
            <TrendCard dashboard={d} title={t("dash.trend")} onSelectDay={(day) => drill({ date_from: day, date_to: day })} />
            <ChartCard
              kind="bars"
              title={t("dash.platform")}
              denominator={d.denominators.platform}
              buckets={d.platform}
              label={(k) => k}
              onSelect={(k) => drill({ platform: [k] })}
            />
            <ChartCard
              kind="bars"
              title={t("dash.language")}
              denominator={d.denominators.language}
              buckets={d.language}
              label={(k) => (k === "Tamil" ? "Tamil · தமிழ்" : k)}
              onSelect={(k) => drill({ language: [k] })}
            />
            {analysisId ? (
              <AspectCard analysisId={analysisId} from={from} to={to} onSelect={(k) => drill({ aspect: [k] })} />
            ) : null}
          </div>
        </FadeIn>
      )}
    </>
  );
}
