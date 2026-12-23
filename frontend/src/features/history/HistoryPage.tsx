import { Download, Eye, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { exportUrl, type Analysis } from "@/api/client";
import { useDeleteAnalysis, useRetryFailed } from "@/api/hooks";
import { useActiveAnalysis } from "@/components/ActiveAnalysis";
import { AnalysisStatusBadge, ModeBadge } from "@/components/StatusBadges";
import { EmptyState, ErrorState, PageHeader } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { useI18n } from "@/i18n/i18n";

export function HistoryPage() {
  const { t, formatDate } = useI18n();
  const navigate = useNavigate();
  const { notify } = useToast();
  const { analyses, loading, select } = useActiveAnalysis();
  const retry = useRetryFailed();
  const remove = useDeleteAnalysis();
  const [pending, setPending] = useState<Analysis | null>(null);

  const view = (a: Analysis) => {
    select(a.id);
    navigate("/dashboard");
  };

  // Plain render function (not a component) so re-renders never remount the buttons and drop focus.
  const batchActions = (a: Analysis) => (
    <div className="flex flex-wrap justify-end gap-1">
      <Button variant="ghost" size="sm" onClick={() => view(a)}>
        <Eye aria-hidden="true" />
        {t("common.view")}
      </Button>
      {a.failed > 0 && a.status !== "running" && a.status !== "queued" && (
        <Button variant="ghost" size="sm" disabled={retry.isPending} onClick={() => retry.mutate(a.id)}>
          <RotateCcw aria-hidden="true" />
          {t("history.resume")}
        </Button>
      )}
      <Button variant="ghost" size="sm" asChild>
        <a href={exportUrl(a.id)} download aria-label={`${t("common.export")} ${a.filename}`}>
          <Download aria-hidden="true" />
          CSV
        </a>
      </Button>
      <Button variant="ghost" size="sm" onClick={() => setPending(a)} aria-label={`${t("common.delete")} ${a.filename}`}>
        <Trash2 aria-hidden="true" className="text-negative-fg" />
      </Button>
    </div>
  );

  return (
    <>
      <PageHeader title={t("history.title")} />
      {loading ? (
        <div className="flex flex-col gap-2" aria-busy="true">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
      ) : analyses.length === 0 ? (
        <EmptyState title={t("history.empty")}>
          <Button asChild>
            <Link to="/">{t("entry.tryDemo")}</Link>
          </Button>
        </EmptyState>
      ) : (
        <>
          <ul className="flex flex-col gap-2 md:hidden">
            {analyses.map((a) => (
              <li key={a.id}>
                <Card className="flex flex-col gap-2 p-4">
                  <p className="truncate font-medium">{a.filename}</p>
                  <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
                    {formatDate(a.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                    <ModeBadge mode={a.mode} short />
                    <AnalysisStatusBadge value={a.status} />
                  </p>
                  <p className="tabular text-xs text-muted">
                    {t("history.counts")}: {a.done} / {a.failed} / {a.total}
                  </p>
                  {batchActions(a)}
                </Card>
              </li>
            ))}
          </ul>
          {/* relative: the sr-only header label is absolutely positioned; without a positioned ancestor inside the scroll
              container it escapes the overflow clipping and widens the page (seen at 768 px). */}
          <Card className="relative hidden overflow-x-auto md:block" tabIndex={0} role="region" aria-label={t("history.title")}>
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="border-b border-border bg-slate-50/70 text-xs text-muted">
                <tr>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    {t("history.file")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    {t("history.created")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    {t("history.mode")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    {t("history.status")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">
                    {t("history.counts")}
                  </th>
                  <th scope="col" className="px-4 py-2.5">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {analyses.map((a) => (
                  <tr key={a.id} className="border-b border-border last:border-0">
                    <td className="max-w-[18rem] truncate px-4 py-3 font-medium">{a.filename}</td>
                    <td className="tabular px-4 py-3 text-muted">
                      {formatDate(a.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                    </td>
                    <td className="px-4 py-3">
                      <ModeBadge mode={a.mode} short />
                    </td>
                    <td className="px-4 py-3">
                      <AnalysisStatusBadge value={a.status} />
                    </td>
                    <td className="tabular px-4 py-3 text-right">
                      {a.done} / <span className={a.failed ? "text-medium-fg font-medium" : ""}>{a.failed}</span> / {a.total}
                    </td>
                    <td className="px-4 py-3">{batchActions(a)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
      {remove.isError ? (
        <div className="mt-4">
          <ErrorState error={remove.error} />
        </div>
      ) : null}
      <ConfirmDialog
        open={!!pending}
        onOpenChange={(open) => !open && setPending(null)}
        title={t("history.confirmTitle")}
        body={
          <>
            <span className="font-medium text-ink">{pending?.filename}</span>
            <br />
            {t("history.confirmBody")}
          </>
        }
        confirmLabel={t("common.delete")}
        cancelLabel={t("common.cancel")}
        busy={remove.isPending}
        onConfirm={() =>
          pending &&
          remove.mutate(pending.id, {
            onSuccess: () => {
              notify(t("history.deleted"));
              setPending(null);
            },
          })
        }
      />
    </>
  );
}
