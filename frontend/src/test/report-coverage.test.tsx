import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Report } from "@/api/client";
import { CoverageSection } from "@/features/reports/ReportsPage";
import { I18nProvider } from "@/i18n/i18n";

type Coverage = NonNullable<Report["coverage"]>;

const coverage = (over: Partial<Coverage> = {}): Coverage => ({
  high_total: 4, high_in_themes: 1, high_uncited_open: 2, high_uncited_resolved: 1,
  critical: [{ category: "price", urgency: "high", count: 3, open: 2, resolved: 1, open_review_ids: ["R-01", "R-02"] }],
  other: [{ category: "packaging", urgency: "other", count: 1, open: 1, resolved: 0, open_review_ids: ["R-09"] }],
  ...over,
});

const report = (over: Partial<Report> = {}): Report => ({
  analysis_id: "a1", week_start: "2026-12-14", week_end: "2026-12-20", timezone: "Asia/Kolkata", status: "ready",
  mode: "demo", provider: "fixture",
  verified: { reviews: 10, analysed: 10, failed: 0, pending: 0, mean_rating: 3, positive: 4, neutral: 2, negative: 4,
    positive_pct: 40, negative_pct: 40, high_urgency: 4, high_open: 3, by_category_negative: [], by_platform: [] },
  complaints: [{ title: "Hygiene", explanation: "Hair in food.", review_ids: ["R-03"], count: 1, share_pct: 16.7 }],
  praises: [], actions: [], coverage: coverage(), message: null, generated_at: "2026-12-23T00:00:00Z",
  ...over,
});

const show = (r: Report, locale: "en" | "ta" = "en") =>
  render(
    <MemoryRouter>
      <I18nProvider locale={locale}>
        <CoverageSection report={r} />
      </I18nProvider>
    </MemoryRouter>,
  );

describe("report coverage section", () => {
  it("lists open critical complaints the themes leave out, with a filtered drill-down", () => {
    show(report());
    const section = screen.getByTestId("report-coverage");
    expect(within(section).getByRole("heading", { name: "Additional critical complaints requiring attention" })).toBeTruthy();
    expect(within(section).getByText("R-01")).toBeTruthy();
    expect(within(section).getByText("R-02")).toBeTruthy();
    expect(within(section).queryByText("R-03")).toBeNull(); // already in a theme
    expect(within(section).getByText(/1 resolved/)).toBeTruthy();
    const link = within(section).getByRole("link", { name: "View open high-urgency reviews about this topic" });
    const href = new URL(link.getAttribute("href") ?? "", "http://x");
    expect(href.pathname).toBe("/reviews");
    expect(href.searchParams.getAll("urgency")).toEqual(["high"]);
    expect(href.searchParams.get("category")).toBe("price");
    expect(href.searchParams.get("status")).toBe("open");
    expect(href.searchParams.get("date_from")).toBe("2026-12-14");
    expect(href.searchParams.get("date_to")).toBe("2026-12-20");
    expect(screen.getByTestId("report-coverage-other").textContent).toContain("Packaging 1");
  });

  it("renders in Tamil", () => {
    show(report(), "ta");
    expect(screen.getByRole("heading", { name: "கவனிக்க வேண்டிய கூடுதல் முக்கிய புகார்கள்" })).toBeTruthy();
    expect(screen.getByText(/தீர்க்கப்பட்டவை/)).toBeTruthy();
  });

  it("is hidden when there is nothing to list, and names no themes before insights exist", () => {
    const { container } = show(report({ coverage: coverage({ critical: [], other: [] }) }));
    expect(container.textContent).toBe("");
    const older = show(report({ coverage: undefined }));
    expect(older.container.textContent).toBe("");
    show(report({ status: "not_started", complaints: [] }));
    expect(screen.getByRole("heading", { name: "Critical complaints requiring attention" })).toBeTruthy();
    expect(screen.queryByTestId("report-coverage-other")).toBeNull();
  });
});
