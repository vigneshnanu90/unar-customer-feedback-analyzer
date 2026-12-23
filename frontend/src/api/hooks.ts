import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  ensureSession,
  newIdempotencyKey,
  unwrap,
  uploadCsv,
  type Analysis,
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
};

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

export function useDashboard(id: string | undefined, from?: string, to?: string, poll = false) {
  return useQuery<Dashboard>({
    queryKey: keys.dashboard(id ?? "", from, to),
    enabled: !!id,
    placeholderData: keepPreviousData,
    refetchInterval: poll ? 2500 : false,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/dashboard", {
          params: { path: { analysis_id: id ?? "" }, query: { date_from: from || undefined, date_to: to || undefined } },
        }),
      ),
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

export function useReport(id: string | undefined, weekStart: string | undefined) {
  return useQuery<Report>({
    queryKey: keys.report(id ?? "", weekStart),
    enabled: !!id && !!weekStart,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/analyses/{analysis_id}/report", {
          params: { path: { analysis_id: id ?? "" }, query: { week_start: weekStart } },
        }),
      ),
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
  return useMutation<Analysis, Error, void>({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/demo", { params: { header: { "Idempotency-Key": newIdempotencyKey() } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.analyses }),
  });
}

export function useSetReviewStatus(analysisId: string | undefined) {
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
      void qc.invalidateQueries({ queryKey: ["analysis", analysisId ?? review.analysis_id] });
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
