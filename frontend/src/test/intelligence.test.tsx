import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

const { GET, POST, PUT, state } = vi.hoisted(() => {
  const state: { schedule: Record<string, unknown>; drafts: Record<string, unknown>[] } = { schedule: {}, drafts: [] };
  const ok = (data: unknown, status = 200) => ({ data, response: new Response(null, { status }) });
  const GET = vi.fn(async (path: string) => {
    if (path === "/api/v1/reviews/{review_id}/replies") return ok({ items: state.drafts });
    if (path === "/api/v1/schedule") return ok(state.schedule);
    if (path === "/api/v1/schedule/preview")
      return ok({ week_start: "2026-12-14", subject: "Unar weekly report", text: "t", html: "<p>Report</p>", statistics_only: true, is_demo: false, has_data: true });
    return ok({});
  });
  const POST = vi.fn(async (path: string, init: { body?: Record<string, unknown> }) => {
    if (path === "/api/v1/reviews/{review_id}/replies") {
      const draft = {
        language: init.body?.language === "original" ? "Tamil" : init.body?.language, status: "ready",
        text: "உங்கள் கருத்துக்கு நன்றி. பேக்கிங்கை சரிசெய்கிறோம்.", generated_text: "உங்கள் கருத்துக்கு நன்றி. பேக்கிங்கை சரிசெய்கிறோம்.",
        edited_text: null, is_edited: false, stale: false, mode: "demo", provider: "fixture", last_error: null,
        generated_at: "2026-12-23T00:00:00Z", edited_at: null,
      };
      return ok(draft);
    }
    if (path === "/api/v1/ask")
      return ok({
        question: init.body?.question, intent: "top_complaints", status: "answered", period: "week of 14 Dec 2026",
        slots: { week: "latest", week_date: null, platforms: [], categories: [], languages: [], sentiment: null, search: "packaging" },
        answer: "Top complaints: Packaging 23 (18.4%).", facts: [{ id: "complaints:packaging", label: "Packaging complaints", value: 23, display: "23 reviews (18.4% of analysed)" }],
        wording: { text: "Packaging is the top theme of complaints.", fact_ids: ["complaints:packaging"], mode: "demo", provider: "fixture" },
        reviews: [], drilldown: { sentiment: ["negative"], category: ["packaging"], week_start: "2026-12-14" }, suggestions: [],
      });
    return ok({});
  });
  const PUT = vi.fn(async (_path: string, init: { body?: { text: string | null } }) =>
    ok({ ...(state.drafts[0] ?? {}), language: "Tamil", status: "ready", text: init.body?.text, edited_text: init.body?.text, is_edited: true }),
  );
  return { GET, POST, PUT, state };
});

vi.mock("@/api/client", async (orig) => {
  const actual = await orig<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, GET, POST, PUT } };
});

import type { MetricDelta, Review } from "@/api/client";
import { ToastProvider } from "@/components/ui/toast";
import { AskPage } from "@/features/ask/AskPage";
import { drillLink } from "@/features/compare/ComparePage";
import { DeltaBadge, formatMetricChange, formatMetricValue, formatPp } from "@/features/compare/delta";
import { parseFilters, parseScope, toSearch } from "@/features/reviews/filters";
import { ReplyPanel } from "@/features/reviews/ReplyPanel";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { I18nProvider } from "@/i18n/i18n";
import { en } from "@/i18n/strings";

function Providers({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <I18nProvider locale="en">
        <ToastProvider>
          <MemoryRouter>{children}</MemoryRouter>
        </ToastProvider>
      </I18nProvider>
    </QueryClientProvider>
  );
}

const fmt = (n: number, o?: Intl.NumberFormatOptions) => new Intl.NumberFormat("en-IN", o).format(n);
const metric = (over: Partial<MetricDelta>): MetricDelta => ({
  id: "negative_rate", label: "Negative reviews", kind: "rate", unit: "pp", polarity: "lower_better", current: 30.4,
  previous: 35.5, change: -5.1, relative_change_pct: -14.4, direction: "down", assessment: "improved",
  current_count: 38, previous_count: 39, current_denominator: 125, previous_denominator: 110, low_sample: false,
  ...over,
});

describe("week-over-week deltas", () => {
  it("shows shares in percentage points and other measures in their own units", () => {
    expect(formatMetricChange(metric({}), fmt)).toBe("−5.1 pp");
    expect(formatMetricValue(metric({}), "current", fmt)).toBe("30.4%");
    expect(formatMetricChange(metric({ kind: "mean", unit: "stars", change: 0.25 }), fmt)).toBe("+0.25★");
    expect(formatMetricChange(metric({ kind: "count", unit: "reviews", change: 4 }), fmt)).toBe("+4");
    expect(formatMetricChange(metric({ change: null, assessment: "no_previous_data" }), fmt)).toBe("—");
    expect(formatPp(0, fmt)).toBe("±0 pp");
  });

  it("states the verdict in words, so meaning never rests on colour or arrow direction", () => {
    render(
      <Providers>
        <DeltaBadge metric={metric({ id: "high_count", kind: "count", unit: "reviews", change: 6, direction: "up", assessment: "deteriorated" })} />
        <DeltaBadge metric={metric({})} />
      </Providers>,
    );
    expect(screen.getByText(/Worse/)).toBeInTheDocument();
    expect(screen.getByText(/Improved/)).toBeInTheDocument();
  });
});

describe("drill-down URL state", () => {
  it("round-trips aspect filters and the workspace week scope", () => {
    const filters = { category: ["packaging"], sentiment: ["negative"], aspect: ["delivery"], aspect_sentiment: ["positive"] };
    const search = toSearch(filters, { kind: "all", week_start: "2026-12-14" });
    expect(parseFilters(search)).toEqual(filters);
    expect(parseScope(search)).toEqual({ kind: "all", week_start: "2026-12-14" });
    expect(parseScope(new URLSearchParams("category=x"))).toEqual({ kind: "batch" });
  });

  it("ignores malformed dates and never puts anything but filter values in the link", () => {
    expect(parseScope(new URLSearchParams("scope=all&week_start=<script>"))).toEqual({ kind: "all", week_start: undefined });
    expect(parseFilters(new URLSearchParams("date_from=yesterday"))).toEqual({});
    const href = drillLink("2026-12-14", { category: ["packaging"], sentiment: ["negative"] });
    expect(href).toBe("/reviews?scope=all&week_start=2026-12-14&category=packaging&sentiment=negative");
  });
});

const review = (over: Partial<Review> = {}): Review =>
  ({
    id: "r1", analysis_id: "a1", review_id: "SCN-W2-0001", date: "2026-12-14", platform: "Swiggy", rating: 2,
    review_text: "பேக்கிங் சரியில்லை, குழம்பு கசிந்தது.", state: "done", language: "Tamil", sentiment: "negative",
    category: "packaging", urgency: "medium", summary: "Leaking curry container", suggested_reply: null, status: "open",
    mode: "demo", last_error: null, aspects: [], aspects_analysed: true,
    ...over,
  }) as Review;

describe("suggested replies", () => {
  it("defaults to the review's language, writes on request and labels demo output", async () => {
    state.drafts = [];
    const user = userEvent.setup();
    render(
      <Providers>
        <ReplyPanel review={review()} />
      </Providers>,
    );
    const tamilTab = screen.getByRole("tab", { name: /தமிழ்/ });
    expect(tamilTab).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("button", { name: "Write a reply" }));
    await waitFor(() => expect(screen.getByText(/உங்கள் கருத்துக்கு நன்றி/)).toBeInTheDocument());
    expect(POST).toHaveBeenCalledWith("/api/v1/reviews/{review_id}/replies", expect.objectContaining({ body: { language: "Tamil", regenerate: false } }));
    expect(screen.getByText("Demo reply from a template, not live AI.")).toBeInTheDocument();
    // There is no way to publish: only copy, edit and write again.
    expect(screen.queryByRole("button", { name: /post|publish|send/i })).not.toBeInTheDocument();
  });

  it("saves the person's edit separately from the generated text", async () => {
    state.drafts = [];
    const user = userEvent.setup();
    render(
      <Providers>
        <ReplyPanel review={review()} />
      </Providers>,
    );
    await user.click(screen.getByRole("button", { name: "Write a reply" }));
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    const box = screen.getByLabelText("Edit reply");
    await user.clear(box);
    await user.type(box, "Sorry about the leak. We have changed containers.");
    await user.click(screen.getByRole("button", { name: "Save edit" }));
    await waitFor(() => expect(PUT).toHaveBeenCalled());
    expect(PUT.mock.calls.at(-1)?.[1]).toMatchObject({ body: { text: "Sorry about the leak. We have changed containers." } });
    expect(await screen.findByText("Edited by you")).toBeInTheDocument();
  });

  it("is unavailable until the review is analysed", () => {
    render(
      <Providers>
        <ReplyPanel review={review({ state: "failed" })} />
      </Providers>,
    );
    expect(screen.getByText("Replies are available once this review is analysed.")).toBeInTheDocument();
  });
});

describe("Ask Unar", () => {
  it("shows verified figures beside the wording and links to the reviews by filter only", async () => {
    const user = userEvent.setup();
    render(
      <Providers>
        <AskPage />
      </Providers>,
    );
    await user.type(screen.getByLabelText("Your question"), "Show reviews mentioning packaging");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("23 reviews (18.4% of analysed)")).toBeInTheDocument();
    expect(screen.getByText("Packaging is the top theme of complaints.")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Open matching reviews/ });
    expect(link.getAttribute("href")).toBe("/reviews?scope=all&week_start=2026-12-14&category=packaging&sentiment=negative");
    expect(link.getAttribute("href")).not.toContain("q=");
  });
});

const schedule = (over: Record<string, unknown> = {}) => ({
  enabled: false, active: false, blocking_reasons: ["email_not_configured", "scheduled_delivery_off", "recipient_not_verified", "schedule_disabled"],
  recipient: null, recipient_masked: null, recipient_verified: false, verification_pending: false, weekday: 0, send_time: "09:00",
  timezone: "Asia/Kolkata", include_pdf: true, next_run_at: null, email_provider: "disabled", scheduled_delivery_allowed: false, history: [],
  ...over,
});

describe("weekly email settings", () => {
  it("cannot send anything while email is disabled, and says so", async () => {
    state.schedule = schedule();
    render(
      <Providers>
        <SettingsPage />
      </Providers>,
    );
    expect(await screen.findByText(en["settings.email.disabled"])).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send code" })).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: "Send automatically every week" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send last week's report now" })).toBeDisabled();
  });

  it("previews the email in a sandboxed frame", async () => {
    state.schedule = schedule();
    const user = userEvent.setup();
    render(
      <Providers>
        <SettingsPage />
      </Providers>,
    );
    await user.click(await screen.findByRole("button", { name: "Preview email" }));
    const frame = await screen.findByTitle("Email preview");
    expect(frame).toHaveAttribute("sandbox", "");
    expect(frame.getAttribute("srcdoc")).toBe("<p>Report</p>");
  });

  it("lists deliveries with short status words and codes, never server text", async () => {
    state.schedule = schedule({
      email_provider: "capture", recipient: "m@r.test", recipient_masked: "m•@r.test", recipient_verified: true,
      blocking_reasons: ["scheduled_delivery_off", "schedule_disabled"],
      history: [{ id: "d1", kind: "manual", week_start: "2026-12-14", status: "failed", recipient_masked: "m•@r.test", attempts: 4, last_error: "connection_failed", created_at: "2026-12-21T04:00:00Z", delivered_at: null }],
    });
    render(
      <Providers>
        <SettingsPage />
      </Providers>,
    );
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Failed")).toBeInTheDocument();
    expect(within(table).getByText("connection_failed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send last week's report now" })).toBeEnabled();
  });
});

describe("i18n coverage for new dynamic labels", () => {
  it("has every key the intelligence screens build at runtime", () => {
    const dynamic = [
      ...["improved", "deteriorated", "unchanged", "changed", "new", "no_previous_data", "no_current_data"].map((v) => `compare.assessment.${v}`),
      ...["no_current_data", "no_previous_data", "incomplete_analysis", "mixed_modes", "low_sample"].map((v) => `compare.warning.${v}`),
      ...["insufficient_data", "no_change"].map((v) => `compare.noVerdict.${v}`),
      ...["latest", "this_week", "custom"].map((v) => `compare.mode.${v}`),
      ...["pending", "processing", "delivered", "failed", "no_data", "skipped", "cancelled", "unknown"].map((v) => `delivery.${v}`),
      ...["scheduled", "manual", "verification"].map((v) => `delivery.kind.${v}`),
      ...["email_not_configured", "scheduled_delivery_off", "recipient_not_verified", "schedule_disabled"].map((v) => `settings.blocking.${v}`),
      ...[0, 1, 2, 3, 4, 5, 6].map((v) => `weekday.${v}`),
      ...["standard", "two_weeks", "previous_week", "current_week", "quick", "multi_aspect", "tamil_tanglish", "urgent"].map((v) => `dataset.${v}`),
      ...["reviews", "analysed", "mean_rating", "positive_rate", "neutral_rate", "negative_rate", "high_count", "high_rate", "high_open", "resolved_count", "resolved_rate"].map((v) => `metric.${v}`),
      "filter.aspect",
      "filter.aspect_sentiment",
    ];
    for (const key of dynamic) expect(en, key).toHaveProperty([key]);
  });
});
