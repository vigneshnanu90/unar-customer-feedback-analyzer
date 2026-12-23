import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ActiveAnalysisProvider } from "@/components/ActiveAnalysis";
import { AppShell } from "@/components/AppShell";
import { useSession } from "@/api/hooks";
import { ErrorState } from "@/components/States";
import { ToastProvider } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/skeleton";
import { I18nProvider } from "@/i18n/i18n";

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: false, retry: 1 } },
  });
}

// Route-level code splitting: charts (Recharts) and tables download only on the pages that use them.
const EntryPage = lazy(() => import("@/features/entry/EntryPage").then((m) => ({ default: m.EntryPage })));
const DashboardPage = lazy(() => import("@/features/dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const UploadPage = lazy(() => import("@/features/upload/UploadPage").then((m) => ({ default: m.UploadPage })));
const ReviewsPage = lazy(() => import("@/features/reviews/ReviewsPage").then((m) => ({ default: m.ReviewsPage })));
const UrgentPage = lazy(() => import("@/features/urgent/UrgentPage").then((m) => ({ default: m.UrgentPage })));
const ReportsPage = lazy(() => import("@/features/reports/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const ComparePage = lazy(() => import("@/features/compare/ComparePage").then((m) => ({ default: m.ComparePage })));
const AskPage = lazy(() => import("@/features/ask/AskPage").then((m) => ({ default: m.AskPage })));
const SettingsPage = lazy(() => import("@/features/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const HistoryPage = lazy(() => import("@/features/history/HistoryPage").then((m) => ({ default: m.HistoryPage })));

function RouteFallback() {
  return (
    <div className="space-y-4" aria-busy="true">
      <Skeleton className="h-8 w-48" />
      <Skeleton className="h-28 w-full" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

function SessionGate() {
  const session = useSession();
  if (session.isError) {
    return (
      <div className="mx-auto max-w-lg p-8">
        <ErrorState error={session.error} onRetry={() => void session.refetch()} />
      </div>
    );
  }
  return (
    <ActiveAnalysisProvider>
      <AppShell>
        <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<EntryPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/reviews" element={<ReviewsPage />} />
          <Route path="/urgent" element={<UrgentPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/ask" element={<AskPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </AppShell>
    </ActiveAnalysisProvider>
  );
}

export default function App({ client = createQueryClient() }: { client?: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <I18nProvider>
        <ToastProvider>
          <BrowserRouter>
            <SessionGate />
          </BrowserRouter>
        </ToastProvider>
      </I18nProvider>
    </QueryClientProvider>
  );
}
