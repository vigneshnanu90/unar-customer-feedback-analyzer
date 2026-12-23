import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

const { GET } = vi.hoisted(() => {
  const responses = [
    { status: "running", done: 50, failed: 0, total: 200, progress: 0.25 },
    { status: "completed", done: 200, failed: 0, total: 200, progress: 1 },
  ];
  const GET = vi.fn(async () => ({ data: responses[Math.min(GET.mock.calls.length - 1, 1)], response: new Response() }));
  return { GET };
});

vi.mock("@/api/client", async (orig) => {
  const actual = await orig<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, GET } };
});

import { useAnalysisStatus } from "@/api/hooks";

describe("useAnalysisStatus", () => {
  it("settles on the finished status instead of re-fetching itself in a loop", { timeout: 8000 }, async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    const { result } = renderHook(() => useAnalysisStatus("a1"), { wrapper });
    await waitFor(() => expect(result.current.data?.status).toBe("completed"), { timeout: 4000 });
    const calls = GET.mock.calls.length;
    await new Promise((r) => setTimeout(r, 1500));
    expect(GET.mock.calls.length).toBe(calls); // polling stopped, no self-invalidation loop
  });
});
