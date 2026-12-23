import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Analysis } from "@/api/client";
import { useAnalyses, useSession } from "@/api/hooks";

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
