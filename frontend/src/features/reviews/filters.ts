import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import type { ReviewFilters } from "@/api/hooks";

export const MULTI_KEYS = ["platform", "language", "category", "urgency", "sentiment", "status"] as const;
export type MultiKey = (typeof MULTI_KEYS)[number] | "rating";

/** Parse review filters from the URL so every filtered view (including chart drill-downs) is linkable. */
export function parseFilters(params: URLSearchParams): ReviewFilters {
  const f: ReviewFilters = {};
  const q = params.get("q");
  if (q) f.q = q;
  const from = params.get("date_from");
  if (from) f.date_from = from;
  const to = params.get("date_to");
  if (to) f.date_to = to;
  for (const key of MULTI_KEYS) {
    const values = params.getAll(key).filter(Boolean);
    if (values.length) f[key] = values;
  }
  const ratings = params
    .getAll("rating")
    .map(Number)
    .filter((n) => Number.isInteger(n) && n >= 1 && n <= 5);
  if (ratings.length) f.rating = ratings;
  const page = Number(params.get("page"));
  if (Number.isInteger(page) && page > 1) f.page = page;
  return f;
}

export function toSearch(f: ReviewFilters): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.date_from) p.set("date_from", f.date_from);
  if (f.date_to) p.set("date_to", f.date_to);
  for (const key of MULTI_KEYS) for (const v of f[key] ?? []) p.append(key, v);
  for (const r of f.rating ?? []) p.append("rating", String(r));
  if (f.page && f.page > 1) p.set("page", String(f.page));
  return p;
}

export function activeFilterCount(f: ReviewFilters): number {
  return (
    (f.q ? 1 : 0) +
    (f.date_from ? 1 : 0) +
    (f.date_to ? 1 : 0) +
    MULTI_KEYS.reduce((n, k) => n + (f[k]?.length ? 1 : 0), 0) +
    (f.rating?.length ? 1 : 0)
  );
}

export function useReviewFilters() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => parseFilters(params), [params]);
  const openReview = params.get("review") ?? undefined;

  const update = useCallback(
    (patch: Partial<ReviewFilters>) => {
      const next = { ...parseFilters(params), ...patch };
      if (!("page" in patch)) delete next.page; // any filter change returns to page 1
      const search = toSearch(next);
      const review = params.get("review");
      if (review) search.set("review", review);
      setParams(search, { replace: true });
    },
    [params, setParams],
  );

  const setOpenReview = useCallback(
    (id: string | undefined) => {
      const next = new URLSearchParams(params);
      if (id) next.set("review", id);
      else next.delete("review");
      setParams(next, { replace: false });
    },
    [params, setParams],
  );

  const clear = useCallback(() => setParams(new URLSearchParams(), { replace: true }), [setParams]);

  return { filters, update, clear, openReview, setOpenReview };
}
