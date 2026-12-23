import { Download } from "lucide-react";
import { useCallback } from "react";
import { Link } from "react-router-dom";
import { exportUrl } from "@/api/client";
import { isActive, useAnalysisStatus, useReviews, type ReviewFilters } from "@/api/hooks";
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
  const { t } = useI18n();
  const { analysisId, loading } = useActiveAnalysis();
  const { filters, update, clear, openReview, setOpenReview } = useReviewFilters();
  const status = useAnalysisStatus(analysisId);
  const query = { ...filters, ...fixed };
  const reviews = useReviews(analysisId, query, isActive(status.data?.status));
  const onPage = useCallback((page: number) => update({ page }), [update]);

  if (!loading && !analysisId) {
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
          analysisId ? (
            <Button variant="secondary" asChild>
              <a href={exportUrl(analysisId)} download>
                <Download aria-hidden="true" />
                {t("common.export")}
              </a>
            </Button>
          ) : null
        }
      />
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
