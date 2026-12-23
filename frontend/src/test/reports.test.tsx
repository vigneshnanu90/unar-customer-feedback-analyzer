import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

const { GET, POST, reportFor } = vi.hoisted(() => {
  const reportFor = (week: string, status: string) => ({
    analysis_id: "a1", week_start: week, week_end: week, timezone: "Asia/Kolkata", status, mode: "demo",
    provider: "fixture", verified: { reviews: 10 }, complaints: [], praises: [], actions: [], message: null,
    generated_at: "2026-12-23T00:00:00Z",
  });
  const sequence = ["pending", "processing", "ready"];
  const GET = vi.fn(async (_path: string, init: { params: { query: { week_start: string } } }) => {
    const week = init.params.query.week_start;
    if (week === "2026-12-07") {
      // The older week answers slowly; it must never overwrite the week the user switched to.
      await new Promise((r) => setTimeout(r, 300));
      return { data: reportFor(week, "ready"), response: new Response() };
    }
    const calls = GET.mock.calls.filter((c) => c[1].params.query.week_start === week).length;
    return { data: reportFor(week, sequence[Math.min(calls - 1, 2)]), response: new Response() };
  });
  const POST = vi.fn(async (_path: string, init: { params: { query: { week_start: string } } }) => ({
    data: reportFor(init.params.query.week_start, "pending"),
    response: new Response(null, { status: 202 }),
  }));
  return { GET, POST, reportFor };
});

vi.mock("@/api/client", async (orig) => {
  const actual = await orig<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, GET, POST } };
});

import { reportPollInterval, useReport, useRequestInsights } from "@/api/hooks";

const wrapperFor = (client: QueryClient) =>
  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };

describe("report polling policy", () => {
  it("polls only while insights are queued or running, and backs off", () => {
    expect(reportPollInterval("pending", 1)).toBe(2000);
    expect(reportPollInterval("processing", 3)).toBe(2000);
    expect(reportPollInterval("processing", 6)).toBeGreaterThan(2000);
    expect(reportPollInterval("processing", 50)).toBe(10_000);
    for (const terminal of ["ready", "ai_unavailable", "insufficient_data", "not_started", undefined] as const) {
      expect(reportPollInterval(terminal, 1)).toBe(false);
    }
  });
});

describe("useReport", () => {
  it("follows pending → processing → ready and then stops polling", { timeout: 15_000 }, async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { result } = renderHook(() => useReport("a1", "2026-12-14"), { wrapper: wrapperFor(client) });
    await waitFor(() => expect(result.current.data?.status).toBe("ready"), { timeout: 10_000 });
    const calls = GET.mock.calls.length;
    await new Promise((r) => setTimeout(r, 2500));
    expect(GET.mock.calls.length).toBe(calls);
  });

  it("never shows a late response for a previously selected week", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { result, rerender } = renderHook(({ week }) => useReport("a1", week), {
      wrapper: wrapperFor(client),
      initialProps: { week: "2026-12-07" },
    });
    rerender({ week: "2026-12-21" }); // switch before the slow week answers
    await waitFor(() => expect(result.current.data?.week_start).toBe("2026-12-21"));
    await new Promise((r) => setTimeout(r, 400)); // the slow answer for 12-07 has arrived by now
    expect(result.current.data?.week_start).toBe("2026-12-21");
  });
});

describe("useRequestInsights", () => {
  it("stores the queued report for its own week so polling starts", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { result } = renderHook(() => useRequestInsights("a1"), { wrapper: wrapperFor(client) });
    await act(async () => {
      await result.current.mutateAsync("2026-12-28");
    });
    expect(POST).toHaveBeenCalledTimes(1);
    expect(client.getQueryData(["analysis", "a1", "report", "2026-12-28"])).toEqual(reportFor("2026-12-28", "pending"));
  });
});
