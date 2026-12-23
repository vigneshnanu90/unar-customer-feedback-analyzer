import { describe, expect, it } from "vitest";
import { interpolate } from "@/i18n/i18n";
import { en, ta, type MessageKey } from "@/i18n/strings";

describe("i18n catalogue", () => {
  it("has a non-empty Tamil string for every English key", () => {
    for (const key of Object.keys(en) as MessageKey[]) {
      expect(ta[key], key).toBeTruthy();
    }
    expect(Object.keys(ta).sort()).toEqual(Object.keys(en).sort());
  });

  it("keeps the same placeholders in both languages", () => {
    const vars = (s: string) => (s.match(/\{(\w+)\}/g) ?? []).sort();
    for (const key of Object.keys(en) as MessageKey[]) {
      expect(vars(ta[key]), key).toEqual(vars(en[key]));
    }
  });

  it("covers every dynamic label key the UI builds", () => {
    const dynamic = [
      ...["positive", "neutral", "negative"].map((v) => `sentiment.${v}`),
      ...["high", "medium", "low"].map((v) => `urgency.${v}`),
      ...["food_quality", "delivery", "price", "staff", "packaging", "app"].map((v) => `category.${v}`),
      ...["open", "resolved", "needs_review", "pending"].map((v) => `triage.${v}`),
      ...["queued", "running", "completed", "partial", "failed"].map((v) => `status.${v}`),
      ...["platform", "language", "category", "urgency", "sentiment", "status", "rating"].map((v) => `filter.${v}`),
      ...["rate_limited", "timeout", "malformed_output", "guardrail", "provider_error", "cost_ceiling"].map((v) => `error.${v}`),
    ];
    for (const key of dynamic) expect(en, key).toHaveProperty([key]);
  });

  it("interpolates named values and leaves unknown placeholders visible", () => {
    expect(interpolate("{a} of {b}", { a: 3, b: "5" })).toBe("3 of 5");
    expect(interpolate("{missing} left", {})).toBe("{missing} left");
  });
});
