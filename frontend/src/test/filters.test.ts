import { describe, expect, it } from "vitest";
import { activeFilterCount, parseFilters, toSearch } from "@/features/reviews/filters";

describe("review filter URL state", () => {
  it("round-trips multi-value filters, dates, search and page", () => {
    const f = {
      q: "biryani",
      date_from: "2026-12-07",
      date_to: "2026-12-13",
      urgency: ["high"],
      language: ["Tamil", "Tanglish"],
      rating: [1, 2],
      page: 3,
    };
    expect(parseFilters(toSearch(f))).toEqual(f);
  });

  it("drops invalid ratings and page numbers", () => {
    const parsed = parseFilters(new URLSearchParams("rating=9&rating=abc&rating=4&page=-2"));
    expect(parsed).toEqual({ rating: [4] });
  });

  it("counts active filter groups, not values", () => {
    expect(activeFilterCount({ sentiment: ["negative", "neutral"], q: "x" })).toBe(2);
    expect(activeFilterCount({})).toBe(0);
  });
});
