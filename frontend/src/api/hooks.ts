import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  ensureSession,
  newIdempotencyKey,
  unwrap,
  uploadCsv,
  type Analysis,
  type AskAnswer,
  type AspectSummary,
  type Comparison,
  type ComparisonNarrative,
  type DemoDataset,
  type EmailPreview,
  type ReplyDraft,
  type ReplyLanguage,
  type Schedule,
  type AnalysisPage,
  type AnalysisStatus,
  type Dashboard,
  type Report,
  type Review,
  type ReviewPage,
  type Session,
  type Upload,
  type Week,
} from "./client";

export interface ReviewFilters {
  q?: string;
  date_from?: string;
  date_to?: string;
  platform?: string[];
  language?: string[];
  rating?: number[];
  category?: string[];
  urgency?: string[];
  sentiment?: string[];
  status?: string[];
  aspect?: string[];
  aspect_sentiment?: string[];
  page?: number;
  page_size?: number;
}

export const keys = {
  session: ["session"] as const,
  analyses: ["analyses"] as const,
  analysis: (id: string) => ["analysis", id] as const,
  status: (id: string) => ["analysis", id, "status"] as const,
  reviews: (id: string, f: ReviewFilters) => ["analysis", id, "reviews", f] as const,
  review: (id: string) => ["review", id] as const,
  dashboard: (id: string, from?: string, to?: string) => ["analysis", id, "dashboard", from, to] as const,
  weeks: (id: string) => ["analysis", id, "weeks"] as const,
  report: (id: string, week?: string) => ["analysis", id, "report", week] as const,
  compare: (p: CompareParams) => ["compare", p] as const,
  compareWeeks: (analysisId?: string) => ["compare", "weeks", analysisId] as const,
  feedback: (p: PoolReviewParams) => ["feedback", p] as const,
  replies: (reviewId: string) => ["review", reviewId, "replies"] as const,
  aspects: (id: string, from?: string, to?: string) => ["analysis", id, "aspects", from, to] as const,
  schedule: ["schedule"] as const,
  emailPreview: (week?: string) => ["schedule", "preview", week] as const,
};

export interface CompareParams {
  mode: "latest" | "this_week" | "custom";
  week?: string;
  against?: string;
  analysis_id?: string;
}

/** Reviews across the workspace's deduplicated pool (comparison drill-down), optionally one Mon–Sun week. */
export interface PoolReviewParams extends ReviewFilters {
  week_start?: string;
  analysis_id?: string;
}

const ACTIVE = new Set(["queued", "running"]);
export const isActive = (status: string | undefined): boolean => !!status && ACTIVE.has(status);

export function useSession() {
  return useQuery<Session>({ queryKey: keys.session, queryFn: ensureSession, staleTime: Infinity, retry: 1 });
}

export function useAnalyses(enabled = true) {
  return useQuery<AnalysisPage>({
    queryKey: keys.analyses,
    enabled,
    queryFn: async () => unwrap(await api.GET("/api/v1/analyses", { params: { query: { page_size: 50 } } })),
    refetchInterval: (q) => (q.state.data?.items.some((a) => isActive(a.status)) ? 2000 : false),
  });
}

export function useAnalysis(id: string | undefined) {
  return useQuery<Analysis>({
    queryKey: keys.analysis(id ?? ""),
    enabled: !!id,
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/analyses/{analysis_id}", { params: { path: { analysis_id: id ?? "" } } })),
    retry: (count, err) => (err as { status?: number }).status !== 404 && count < 2,
  });
}

/** Polls progress every second while the job is queued or running; stops when it finishes. */
export function useAnalysisStatus(id: string | undefined) {
  const qc = useQueryClient();
  return useQuery<AnalysisStatus>({
    queryKey: keys.status(id ?? ""),
    enabled: !!id,
    queryFn: async () => {
      const status = unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/status", { params: { path: { analysis_id: id ?? "" } } }),
      );
      const previous = qc.getQueryData<AnalysisStatus>(keys.status(id ?? ""));
      if (!isActive(status.status) && (!previous || isActive(previous.status))) {
        // Progress just finished: refresh everything derived from this batch once. The status query itself
        // must be excluded: invalidating it here would cancel and restart this very fetch in a loop.
        void qc.invalidateQueries({
          queryKey: ["analysis", id],
          refetchType: "active",
          predicate: (q) => q.queryKey[2] !== "status",
        });
        void qc.invalidateQueries({ queryKey: keys.analyses });
      }
      return status;
    },
    refetchInterval: (q) => (q.state.data && !isActive(q.state.data.status) ? false : 1000),
    retry: (count, err) => (err as { status?: number }).status !== 404 && count < 2,
  });
}

export function useReviews(id: string | undefined, filters: ReviewFilters, poll = false) {
  return useQuery<ReviewPage>({
    queryKey: keys.reviews(id ?? "", filters),
    enabled: !!id,
    placeholderData: keepPreviousData,
    refetchInterval: poll ? 2500 : false,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/reviews", {
          params: { path: { analysis_id: id ?? "" }, query: { page_size: 25, ...filters } },
        }),
      ),
  });
}

export function useReview(reviewId: string | undefined) {
  return useQuery<Review>({
    queryKey: keys.review(reviewId ?? ""),
    enabled: !!reviewId,
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/reviews/{review_id}", { params: { path: { review_id: reviewId ?? "" } } })),
  });
}

/** Key and fetcher shared by useDashboard and the startup prefetch, so both always address the same cache entry. */
export function dashboardQuery(id: string, from = "", to = "") {
  return {
    queryKey: keys.dashboard(id, from, to),
    queryFn: async (): Promise<Dashboard> =>
      unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/dashboard", {
          params: { path: { analysis_id: id }, query: { date_from: from || undefined, date_to: to || undefined } },
        }),
      ),
  };
}

export function useDashboard(id: string | undefined, from = "", to = "", poll = false) {
  return useQuery<Dashboard>({
    ...dashboardQuery(id ?? "", from, to),
    enabled: !!id,
    placeholderData: keepPreviousData,
    refetchInterval: poll ? 2500 : false,
  });
}

export function useWeeks(id: string | undefined) {
  return useQuery<Week[]>({
    queryKey: keys.weeks(id ?? ""),
    enabled: !!id,
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/analyses/{analysis_id}/weeks", { params: { path: { analysis_id: id ?? "" } } })),
  });
}

/** Insights still being produced: poll the report until it reaches a terminal state. */
export const insightsInFlight = (status: Report["status"] | undefined) => status === "pending" || status === "processing";

/**
 * Report polling interval while insights are queued or running: 2 s for the first few checks, then backing off to
 * 10 s. Returns false (stop) once the report is terminal; React Query also stops when the page unmounts and pauses
 * while the tab is hidden.
 */
export function reportPollInterval(status: Report["status"] | undefined, polls: number): number | false {
  if (!insightsInFlight(status)) return false;
  return Math.min(10_000, 2_000 * 1.5 ** Math.max(0, polls - 3));
}

export function useReport(id: string | undefined, weekStart: string | undefined) {
  return useQuery<Report>({
    // The week is part of the key, so a late response for a previously selected week can never replace this one.
    queryKey: keys.report(id ?? "", weekStart),
    enabled: !!id && !!weekStart,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/report", {
          params: { path: { analysis_id: id ?? "" }, query: { week_start: weekStart } },
        }),
      ),
    refetchInterval: (q) => reportPollInterval(q.state.data?.status, q.state.dataUpdateCount),
    retry: (count, err) => ![401, 404].includes((err as { status?: number }).status ?? 0) && count < 2,
  });
}

/** Queue AI insights for a week (idempotent on the server); the response replaces the cached report. */
export function useRequestInsights(id: string | undefined) {
  const qc = useQueryClient();
  return useMutation<Report, Error, string>({
    mutationFn: async (weekStart) =>
      unwrap(
        await api.POST("/api/v1/analyses/{analysis_id}/report/insights", {
          params: { path: { analysis_id: id ?? "" }, query: { week_start: weekStart } },
        }),
      ),
    onSuccess: (report, weekStart) => qc.setQueryData(keys.report(id ?? "", weekStart), report),
  });
}

export function useUpload() {
  return useMutation<Upload, Error, File>({ mutationFn: uploadCsv });
}

export function useStartAnalysis() {
  const qc = useQueryClient();
  return useMutation<Analysis, Error, { uploadId: string; key: string }>({
    mutationFn: async ({ uploadId, key }) =>
      unwrap(
        await api.POST("/api/v1/analyses", {
          body: { upload_id: uploadId },
          params: { header: { "Idempotency-Key": key } },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.analyses }),
  });
}

export function useStartDemo() {
  const qc = useQueryClient();
  return useMutation<Analysis, Error, DemoDataset | void>({
    mutationFn: async (dataset) =>
      unwrap(
        await api.POST("/api/v1/demo", {
          params: { header: { "Idempotency-Key": newIdempotencyKey() }, query: { dataset: dataset || "standard" } },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.analyses }),
  });
}

export function useSetReviewStatus() {
  const qc = useQueryClient();
  return useMutation<Review, Error, { reviewId: string; status: "open" | "resolved" }>({
    mutationFn: async ({ reviewId, status }) =>
      unwrap(
        await api.PATCH("/api/v1/reviews/{review_id}", {
          params: { path: { review_id: reviewId } },
          body: { status },
        }),
      ),
    onSuccess: (review) => {
      qc.setQueryData(keys.review(review.id), review);
      // A pooled row may belong to a different batch from the one in the header.
      const batch = keys.analysis(review.analysis_id);
      const updatePage = (page: ReviewPage | undefined) => {
        if (!page?.items.some((row) => row.id === review.id)) return page;
        return { ...page, items: page.items.map((row) => row.id === review.id ? { ...row, status: review.status } : row) };
      };
      qc.setQueriesData<ReviewPage>({ queryKey: [...batch, "reviews"] }, updatePage);
      qc.setQueriesData<ReviewPage>({ queryKey: ["feedback"] }, updatePage);
      // Reconcile status filters, pagination and aggregate counts with the server.
      void qc.invalidateQueries({ queryKey: batch });
      void qc.invalidateQueries({ queryKey: ["feedback"] });
      void qc.invalidateQueries({ queryKey: ["compare"] });
      void qc.invalidateQueries({ queryKey: ["schedule", "preview"] });
    },
  });
}

export function useRetryFailed() {
  const qc = useQueryClient();
  return useMutation<Analysis, Error, string>({
    mutationFn: async (id) =>
      unwrap(await api.POST("/api/v1/analyses/{analysis_id}/retry", { params: { path: { analysis_id: id } } })),
    onSuccess: (a) => {
      void qc.invalidateQueries({ queryKey: ["analysis", a.id] });
      void qc.invalidateQueries({ queryKey: keys.analyses });
    },
  });
}

export function useDeleteAnalysis() {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: async (id) => {
      unwrap(await api.DELETE("/api/v1/analyses/{analysis_id}", { params: { path: { analysis_id: id } } }));
    },
    onSuccess: (_, id) => {
      qc.removeQueries({ queryKey: ["analysis", id] });
      void qc.invalidateQueries({ queryKey: keys.analyses });
    },
  });
}

// ---- Week-over-week comparison ---------------------------------------------------------------------------------

export function useCompare(p: CompareParams, enabled = true) {
  return useQuery<Comparison>({
    queryKey: keys.compare(p),
    enabled: enabled && (p.mode !== "custom" || (!!p.week && !!p.against)),
    placeholderData: keepPreviousData,
    queryFn: async () => unwrap(await api.GET("/api/v1/compare", { params: { query: p } })),
  });
}

export function useCompareWeeks(analysisId?: string) {
  return useQuery<Week[]>({
    queryKey: keys.compareWeeks(analysisId),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/compare/weeks", { params: { query: { analysis_id: analysisId } } })),
  });
}

/** AI wording for a comparison (cached on the server per comparison fingerprint). Numbers never come from it. */
export function useCompareNarrative() {
  return useMutation<ComparisonNarrative, Error, CompareParams>({
    mutationFn: async (p) => unwrap(await api.POST("/api/v1/compare/narrative", { params: { query: p } })),
  });
}

export function usePoolReviews(p: PoolReviewParams, enabled = true) {
  return useQuery<ReviewPage>({
    queryKey: keys.feedback(p),
    enabled,
    placeholderData: keepPreviousData,
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/feedback/reviews", { params: { query: { page_size: 25, ...p } } })),
  });
}

// ---- Suggested replies -----------------------------------------------------------------------------------------

export function useReplyDrafts(reviewId: string | undefined, enabled = true) {
  return useQuery<ReplyDraft[]>({
    queryKey: keys.replies(reviewId ?? ""),
    enabled: enabled && !!reviewId,
    // Another tab or request may be writing a draft: check back until it settles.
    refetchInterval: (q) => (q.state.data?.some((d) => d.status === "processing") ? 2000 : false),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/reviews/{review_id}/replies", { params: { path: { review_id: reviewId ?? "" } } }))
        .items,
  });
}

function mergeDraft(list: ReplyDraft[] | undefined, draft: ReplyDraft): ReplyDraft[] {
  const rest = (list ?? []).filter((d) => d.language !== draft.language);
  return [...rest, draft];
}

export function useGenerateReply(reviewId: string | undefined) {
  const qc = useQueryClient();
  return useMutation<ReplyDraft, Error, { language: ReplyLanguage; regenerate?: boolean }>({
    mutationFn: async (body) =>
      unwrap(
        await api.POST("/api/v1/reviews/{review_id}/replies", {
          params: { path: { review_id: reviewId ?? "" } },
          body: { language: body.language, regenerate: body.regenerate ?? false },
        }),
      ),
    onSuccess: (draft) =>
      qc.setQueryData<ReplyDraft[]>(keys.replies(reviewId ?? ""), (list) => mergeDraft(list, draft)),
  });
}

export function useSaveReplyEdit(reviewId: string | undefined) {
  const qc = useQueryClient();
  return useMutation<ReplyDraft, Error, { language: string; text: string | null }>({
    mutationFn: async ({ language, text }) =>
      unwrap(
        await api.PUT("/api/v1/reviews/{review_id}/replies/{language}", {
          params: { path: { review_id: reviewId ?? "", language: language as ReplyDraft["language"] } },
          body: { text },
        }),
      ),
    onSuccess: (draft) =>
      qc.setQueryData<ReplyDraft[]>(keys.replies(reviewId ?? ""), (list) => mergeDraft(list, draft)),
  });
}

// ---- Aspects ---------------------------------------------------------------------------------------------------

export function useAspectSummary(id: string | undefined, from = "", to = "") {
  return useQuery<AspectSummary>({
    queryKey: keys.aspects(id ?? "", from, to),
    enabled: !!id,
    placeholderData: keepPreviousData,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/aspects", {
          params: { path: { analysis_id: id ?? "" }, query: { date_from: from || undefined, date_to: to || undefined } },
        }),
      ),
  });
}

// ---- Scheduled weekly email ------------------------------------------------------------------------------------

export function useSchedule() {
  return useQuery<Schedule>({
    queryKey: keys.schedule,
    queryFn: async () => unwrap(await api.GET("/api/v1/schedule")),
    refetchInterval: (q) => (q.state.data?.history.some((h) => h.status === "pending" || h.status === "processing") ? 4000 : false),
  });
}

function useScheduleMutation<V>(fn: (v: V) => Promise<Schedule>) {
  const qc = useQueryClient();
  return useMutation<Schedule, Error, V>({
    mutationFn: fn,
    onSuccess: (s) => qc.setQueryData(keys.schedule, s),
  });
}

export function useUpdateSchedule() {
  return useScheduleMutation(async (body: { enabled?: boolean; weekday?: number; send_time?: string; include_pdf?: boolean }) =>
    unwrap(await api.PUT("/api/v1/schedule", { body })),
  );
}

export function useRequestVerification() {
  return useScheduleMutation(async (email: string) =>
    unwrap(await api.POST("/api/v1/schedule/recipient", { body: { email } })),
  );
}

export function useVerifyRecipient() {
  return useScheduleMutation(async (code: string) =>
    unwrap(await api.POST("/api/v1/schedule/recipient/verify", { body: { code } })),
  );
}

export function useRemoveRecipient() {
  return useScheduleMutation(async () => unwrap(await api.DELETE("/api/v1/schedule/recipient")));
}

export function useSendReportNow() {
  return useScheduleMutation(async (weekStart: string | undefined) =>
    unwrap(
      await api.POST("/api/v1/schedule/send", {
        body: { week_start: weekStart ?? null },
        params: { header: { "Idempotency-Key": newIdempotencyKey() } },
      }),
    ),
  );
}

export function useEmailPreview(weekStart: string | undefined, enabled: boolean) {
  return useQuery<EmailPreview>({
    queryKey: keys.emailPreview(weekStart),
    enabled,
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/schedule/preview", { params: { query: { week_start: weekStart } } })),
  });
}

// ---- Ask Unar --------------------------------------------------------------------------------------------------

/** One question, one answer. Nothing is stored on the server; the conversation lives in the page only. */
export function useAsk() {
  return useMutation<AskAnswer, Error, { question: string; analysis_id?: string }>({
    mutationFn: async (body) => unwrap(await api.POST("/api/v1/ask", { body })),
  });
}
