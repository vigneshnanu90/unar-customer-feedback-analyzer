import { Download, Layers, X } from "lucide-react";
import { useCallback } from "react";
import { Link } from "react-router-dom";
import { exportUrl } from "@/api/client";
import { isActive, useAnalysisStatus, usePoolReviews, useReviews, type ReviewFilters } from "@/api/hooks";
import { useActiveAnalysis } from "@/components/ActiveAnalysis";
import { EmptyState, ErrorState, PageHeader } from "@/components/States";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/i18n/i18n";
import { FilterBar } from "./FilterBar";
import { useReviewFilters, type MultiKey } from "./filters";
import { ReviewDrawer } from "./ReviewDrawer";
import { ReviewList } from "./ReviewList";

interface ReviewWorkspaceProps {
  title: string;
  subtitle?: string;
  fixed?: Partial<ReviewFilters>;
  hide?: MultiKey[];
  emptyText?: string;
}

/** Shared triage workspace: filters + list + drawer. /reviews and /urgent are configurations of it. */
export function ReviewWorkspace({ title, subtitle, fixed, hide, emptyText }: ReviewWorkspaceProps) {
  const { t, formatDate } = useI18n();
  const { analysisId, loading } = useActiveAnalysis();
  const { filters, scope, update, clear, leaveScope, openReview, setOpenReview } = useReviewFilters();
  const status = useAnalysisStatus(analysisId);
  const query = { ...filters, ...fixed };
  const pooled = scope.kind === "all";
  const batchReviews = useReviews(pooled ? undefined : analysisId, query, isActive(status.data?.status));
  const poolReviews = usePoolReviews({ ...query, week_start: scope.week_start }, pooled);
  const reviews = pooled ? poolReviews : batchReviews;
  const onPage = useCallback((page: number) => update({ page }), [update]);

  if (!loading && !analysisId && !pooled) {
    return (
      <>
        <PageHeader title={title} subtitle={subtitle} />
        <EmptyState title={t("dash.empty")}>
          <Button asChild>
            <Link to="/">{t("entry.tryDemo")}</Link>
          </Button>
        </EmptyState>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title={title}
        subtitle={subtitle}
        actions={
          analysisId && !pooled ? (
            <Button variant="secondary" asChild>
              <a href={exportUrl(analysisId)} download>
                <Download aria-hidden="true" />
                {t("common.export")}
              </a>
            </Button>
          ) : null
        }
      />
      {pooled ? (
        <div role="status" className="mb-3 flex flex-wrap items-center gap-2 rounded-[var(--radius-md)] border border-primary-soft bg-primary-soft/40 px-3 py-2 text-xs text-primary">
          <Layers className="size-4" aria-hidden="true" />
          <span className="font-medium">{t("reviews.scopeWorkspace")}</span>
          {scope.week_start ? <span>· {t("reviews.scopeWeek", { week: formatDate(scope.week_start) })}</span> : null}
          <Button variant="ghost" size="sm" className="ml-auto h-7" onClick={leaveScope}>
            <X aria-hidden="true" />
            {t("reviews.scopeClear")}
          </Button>
        </div>
      ) : null}
      <div className="mb-4">
        <FilterBar filters={filters} onChange={update} onClear={clear} hide={hide} />
      </div>
      {reviews.isError ? (
        <ErrorState error={reviews.error} onRetry={() => void reviews.refetch()} />
      ) : reviews.data && reviews.data.total === 0 ? (
        <EmptyState title={emptyText ?? t("reviews.empty")} />
      ) : (
        <ReviewList page={reviews.data} loading={reviews.isFetching || loading} onOpen={setOpenReview} onPage={onPage} activeId={openReview} />
      )}
      <ReviewDrawer reviewId={openReview} analysisId={analysisId} onClose={() => setOpenReview(undefined)} />
    </>
  );
}

export function ReviewsPage() {
  const { t } = useI18n();
  return <ReviewWorkspace title={t("reviews.title")} />;
}
