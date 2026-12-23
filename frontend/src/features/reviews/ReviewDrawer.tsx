import { CheckCircle2, Copy, RotateCcw, ShieldAlert, Star } from "lucide-react";
import { useReview, useSetReviewStatus } from "@/api/hooks";
import { CategoryLabel, ModeBadge, SentimentBadge, TriageBadge, UrgencyBadge } from "@/components/StatusBadges";
import { ErrorState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { textLang } from "@/lib/utils";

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
  const { notify } = useToast();
  const review = useReview(reviewId);
  const setStatus = useSetReviewStatus(analysisId);
  const r = review.data;

  const copy = async () => {
    if (!r?.suggested_reply) return;
    try {
      await navigator.clipboard.writeText(r.suggested_reply);
      notify(t("drawer.copied"));
    } catch {
      /* clipboard unavailable: the text remains selectable */
    }
  };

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

          {r.suggested_reply ? (
            <section aria-labelledby="drawer-reply" className="rounded-[var(--radius-md)] border border-primary-soft bg-primary-soft/40 p-4">
              <h3 id="drawer-reply" className="text-xs font-semibold text-primary">
                {t("drawer.reply")}
              </h3>
              <p className="mt-2 whitespace-pre-line text-sm leading-relaxed">{r.suggested_reply}</p>
              <p className="mt-2 text-xs text-muted">{t("drawer.replyNote")}</p>
              <Button variant="secondary" size="sm" className="mt-3" onClick={() => void copy()}>
                <Copy aria-hidden="true" />
                {t("drawer.copy")}
              </Button>
            </section>
          ) : null}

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
