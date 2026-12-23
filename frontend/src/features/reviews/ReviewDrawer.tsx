import { CheckCircle2, Quote, RotateCcw, ShieldAlert, Star } from "lucide-react";
import { useReview, useSetReviewStatus } from "@/api/hooks";
import { CategoryLabel, ModeBadge, SentimentBadge, TriageBadge, UrgencyBadge } from "@/components/StatusBadges";
import { ErrorState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import type { Review } from "@/api/client";
import { cn, textLang } from "@/lib/utils";
import { ReplyPanel } from "./ReplyPanel";

const ASPECT_TONE: Record<string, string> = {
  positive: "border-positive-fg/30 bg-positive-bg text-positive-fg",
  negative: "border-negative-fg/30 bg-negative-bg text-negative-fg",
  neutral: "border-border bg-slate-100 text-muted",
};

/** Aspects the review mentions, each with the sentiment toward it and the quoted words it is based on. */
function AspectList({ review }: { review: Review }) {
  const { t } = useI18n();
  if (review.state !== "done") return null;
  const aspects = review.aspects ?? [];
  return (
    <section aria-labelledby="drawer-aspects">
      <h3 id="drawer-aspects" className="mb-1.5 text-xs font-medium text-muted">
        {t("drawer.aspects")}
      </h3>
      {!review.aspects_analysed ? (
        <p className="text-xs text-muted">{t("drawer.aspectsLegacy")}</p>
      ) : aspects.length === 0 ? (
        <p className="text-xs text-muted">{t("drawer.aspectsNone")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {aspects.map((a) => (
            <li key={a.category} className="flex flex-col gap-1">
              <span className={cn("inline-flex w-fit items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium", ASPECT_TONE[a.sentiment])}>
                {t(`category.${a.category}` as MessageKey)} · {t(`sentiment.${a.sentiment}` as MessageKey)}
              </span>
              <span className="flex gap-1.5 pl-1 text-xs text-muted" lang={textLang(a.evidence)}>
                <Quote className="mt-0.5 size-3 shrink-0" aria-hidden="true" />
                <span>
                  <span className="sr-only">{t("drawer.evidence")}: </span>
                  {a.evidence}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

interface ReviewDrawerProps {
  reviewId: string | undefined;
  analysisId: string | undefined;
  onClose: () => void;
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-xs font-medium text-muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** If the opened review left the list (e.g. resolved in the open-only inbox), continue with the first review shown. */
function nextReviewControl(): HTMLElement | null {
  for (const el of document.querySelectorAll<HTMLElement>("[data-review-list] [data-focus-key]")) {
    if (el.checkVisibility?.() ?? true) return el;
  }
  return null;
}

export function ReviewDrawer({ reviewId, analysisId, onClose }: ReviewDrawerProps) {
  const { t, formatDate } = useI18n();
  const review = useReview(reviewId);
  const setStatus = useSetReviewStatus(analysisId);
  const r = review.data;

  return (
    <Sheet
      open={!!reviewId}
      onOpenChange={(open) => !open && onClose()}
      title={r ? `${r.platform} · ${r.review_id}` : t("common.loading")}
      description={r ? formatDate(r.date, { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : undefined}
      closeLabel={t("common.close")}
      returnFocusKey={reviewId}
      fallbackFocus={nextReviewControl}
    >
      {review.isPending ? (
        <div className="flex flex-col gap-3 p-5">
          <Skeleton className="h-24" />
          <Skeleton className="h-10" />
          <Skeleton className="h-32" />
        </div>
      ) : review.isError ? (
        <div className="p-5">
          <ErrorState error={review.error} onRetry={() => void review.refetch()} />
        </div>
      ) : r ? (
        <div className="flex flex-col gap-6 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <UrgencyBadge value={r.urgency} />
            <SentimentBadge value={r.sentiment} />
            <TriageBadge value={r.status} />
            <ModeBadge mode={r.mode} short />
          </div>

          <section aria-labelledby="drawer-original">
            <h3 id="drawer-original" className="mb-1.5 text-xs font-medium text-muted">
              {t("drawer.original")}
            </h3>
            <blockquote
              className="whitespace-pre-line rounded-[var(--radius-md)] border border-border bg-slate-50 p-3.5 text-[15px] leading-relaxed"
              lang={textLang(r.review_text)}
            >
              {r.review_text}
            </blockquote>
          </section>

          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Field label={t("drawer.source")}>{r.platform}</Field>
            <Field label={t("drawer.rating")}>
              <span className="flex items-center gap-1 tabular">
                {r.rating}
                <Star className="size-3.5 text-amber-500" aria-hidden="true" />
                <span className="sr-only">/ 5</span>
              </span>
            </Field>
            <Field label={t("drawer.reviewId")}>
              <span className="font-mono text-xs">{r.review_id}</span>
            </Field>
            <Field label={t("reviews.col.category")}>
              <CategoryLabel value={r.category} />
            </Field>
            <Field label={t("filter.language")}>{r.language ?? "—"}</Field>
            <Field label={t("reviews.col.date")}>{formatDate(r.date)}</Field>
          </dl>

          {r.state === "failed" ? (
            <p role="status" className="flex gap-2 rounded-[var(--radius-md)] bg-medium-bg p-3 text-sm text-medium-fg">
              <ShieldAlert className="size-4 shrink-0" aria-hidden="true" />
              {t("drawer.needsReview", { error: t(`error.${r.last_error ?? "provider_error"}` as MessageKey) })}
            </p>
          ) : null}

          {r.summary ? (
            <section aria-labelledby="drawer-summary">
              <h3 id="drawer-summary" className="mb-1.5 text-xs font-medium text-muted">
                {t("drawer.summary")}
              </h3>
              <p className="text-sm">{r.summary}</p>
            </section>
          ) : null}

          <AspectList review={r} />

          <ReplyPanel review={r} />

          {r.state === "done" ? (
            <div className="flex gap-2 border-t border-border pt-4">
              {/* One persistent button that toggles, so keyboard focus stays on it after resolving or reopening. */}
              <Button
                variant={r.status === "resolved" ? "secondary" : "primary"}
                // aria-disabled rather than disabled: disabling the focused button would drop focus to <body>.
                aria-disabled={setStatus.isPending}
                onClick={() => {
                  if (setStatus.isPending) return;
                  setStatus.mutate({ reviewId: r.id, status: r.status === "resolved" ? "open" : "resolved" });
                }}
              >
                {r.status === "resolved" ? <RotateCcw aria-hidden="true" /> : <CheckCircle2 aria-hidden="true" />}
                {r.status === "resolved" ? t("drawer.reopen") : t("drawer.resolve")}
              </Button>
            </div>
          ) : null}
          {setStatus.isError ? <ErrorState error={setStatus.error} /> : null}
        </div>
      ) : null}
    </Sheet>
  );
}
