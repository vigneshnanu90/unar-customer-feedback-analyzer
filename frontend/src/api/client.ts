/* Typed client over the generated OpenAPI schema (src/api/schema.ts from contracts/openapi.json). */
import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type Session = Schemas["SessionOut"];
export type Upload = Schemas["UploadOut"];
export type Analysis = Schemas["AnalysisOut"];
export type AnalysisStatus = Schemas["AnalysisStatusOut"];
export type Review = Schemas["ReviewOut"];
export type Dashboard = Schemas["DashboardOut"];
export type Report = Schemas["ReportOut"];
export type Week = Schemas["WeekOut"];
export type Bucket = Schemas["Bucket"];
export type ErrorBody = Schemas["ErrorBody"];
export type ReviewPage = Schemas["Page_ReviewOut_"];
export type AnalysisPage = Schemas["Page_AnalysisOut_"];
export type Comparison = Schemas["ComparisonOut"];
export type MetricDelta = Schemas["MetricDelta"];
export type DistributionDelta = Schemas["DistributionDelta"];
export type ComparisonNarrative = Schemas["ComparisonNarrativeOut"];
export type ReplyDraft = Schemas["ReplyDraftOut"];
export type ReplyLanguage = Schemas["ReplyGenerate"]["language"];
export type Aspect = Schemas["AspectOut"];
export type AspectSummary = Schemas["AspectSummaryOut"];
export type Schedule = Schemas["ScheduleOut"];
export type EmailPreview = Schemas["EmailPreviewOut"];
export type AskAnswer = Schemas["AskOut"];
export type DemoDataset = NonNullable<NonNullable<paths["/api/v1/demo"]["post"]["parameters"]["query"]>["dataset"]>;

export const api = createClient<paths>({ baseUrl: "", credentials: "include" });

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ErrorBody["details"];
  readonly requestId: string | null;

  constructor(status: number, body: Partial<ErrorBody> | undefined) {
    super(body?.message ?? `Request failed (${status})`);
    this.status = status;
    this.code = body?.code ?? "http_error";
    this.details = body?.details ?? [];
    this.requestId = body?.request_id ?? null;
  }
}

interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Unwrap an openapi-fetch result, throwing a typed ApiError for any non-2xx response. */
export function unwrap<T>(result: Result<T>): T {
  if (result.error !== undefined || !result.response.ok) {
    const body = (result.error as { error?: ErrorBody } | undefined)?.error;
    throw new ApiError(result.response.status, body);
  }
  return result.data as T;
}

let sessionPromise: Promise<Session> | null = null;

/** Resume the browser's workspace session, or start a new anonymous demo workspace. */
export function ensureSession(): Promise<Session> {
  sessionPromise ??= (async () => {
    const me = await api.GET("/api/v1/sessions/me");
    if (me.response.ok && me.data) return me.data;
    return unwrap(await api.POST("/api/v1/sessions"));
  })().catch((err: unknown) => {
    sessionPromise = null;
    throw err;
  });
  return sessionPromise;
}

export function resetSession(): void {
  sessionPromise = null;
}

// Every workspace call waits for the anonymous session cookie first, so a fast first action
// (an upload or "Try demo" right after the page loads) never races ahead of it and gets a 401.
api.use({
  async onRequest({ request }) {
    if (!new URL(request.url, window.location.origin).pathname.startsWith("/api/v1/sessions")) await ensureSession();
    return request;
  },
});

export async function uploadCsv(file: File): Promise<Upload> {
  await ensureSession();
  const form = new FormData();
  form.append("file", file);
  const response = await fetch("/api/v1/uploads", { method: "POST", body: form, credentials: "include" });
  const body: unknown = await response.json().catch(() => undefined);
  if (!response.ok) throw new ApiError(response.status, (body as { error?: ErrorBody } | undefined)?.error);
  return body as Upload;
}

export function exportUrl(analysisId: string): string {
  return `/api/v1/analyses/${encodeURIComponent(analysisId)}/export`;
}

/** Weekly report PDF: one batch, or the whole workspace (deduplicated) when no batch is given. */
export function reportPdfUrl(weekStart: string | undefined, analysisId?: string): string {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return analysisId
    ? `/api/v1/analyses/${encodeURIComponent(analysisId)}/report/pdf${query}`
    : `/api/v1/reports/pdf${query}`;
}

export function newIdempotencyKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
