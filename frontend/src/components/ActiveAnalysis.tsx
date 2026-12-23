import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Analysis } from "@/api/client";
import { dashboardQuery, useAnalyses, useSession } from "@/api/hooks";

const STORAGE_KEY = "unar.analysis";

interface ActiveAnalysisValue {
  analysisId: string | undefined;
  analysis: Analysis | undefined;
  analyses: Analysis[];
  loading: boolean;
  select: (id: string | undefined) => void;
}

const Ctx = createContext<ActiveAnalysisValue | null>(null);

/** The batch every screen works on. Persisted per browser; falls back to the newest batch. */
export function ActiveAnalysisProvider({ children }: { children: ReactNode }) {
  const session = useSession();
  const list = useAnalyses(session.isSuccess);
  const [selected, setSelected] = useState<string | undefined>(() => {
    try {
      return window.localStorage.getItem(STORAGE_KEY) ?? undefined;
    } catch {
      return undefined;
    }
  });

  // Opening /dashboard directly: start its data request as soon as the session is known, in parallel with the
  // route's chart code, instead of after that code has downloaded and run (measured ~0.8 s earlier on a throttled
  // phone profile). The page's first query uses the same key, so it reuses this request rather than repeating it.
  const queryClient = useQueryClient();
  useEffect(() => {
    if (session.isSuccess && selected && window.location.pathname === "/dashboard") {
      void queryClient.prefetchQuery(dashboardQuery(selected));
    }
  }, [session.isSuccess, selected, queryClient]);

  const analyses = useMemo(() => list.data?.items ?? [], [list.data]);
  const analysisId = useMemo(() => {
    if (selected && analyses.some((a) => a.id === selected)) return selected;
    if (selected && !list.isSuccess) return selected;
    return analyses[0]?.id;
  }, [selected, analyses, list.isSuccess]);

  const select = useCallback((id: string | undefined) => {
    setSelected(id);
    try {
      if (id) window.localStorage.setItem(STORAGE_KEY, id);
      else window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
  }, []);

  // A stored batch that no longer exists (deleted, or another workspace) falls back to the newest one via
  // `analysisId` above; only the stale storage entry is cleaned up here (no state update in the effect).
  useEffect(() => {
    if (!list.isSuccess || !selected || analyses.some((a) => a.id === selected)) return;
    try {
      if (analysisId) window.localStorage.setItem(STORAGE_KEY, analysisId);
      else window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
  }, [list.isSuccess, selected, analyses, analysisId]);

  const value = useMemo<ActiveAnalysisValue>(
    () => ({
      analysisId,
      analysis: analyses.find((a) => a.id === analysisId),
      analyses,
      loading: session.isPending || list.isPending,
      select,
    }),
    [analysisId, analyses, session.isPending, list.isPending, select],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useActiveAnalysis(): ActiveAnalysisValue {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useActiveAnalysis must be used inside ActiveAnalysisProvider");
  return ctx;
}
