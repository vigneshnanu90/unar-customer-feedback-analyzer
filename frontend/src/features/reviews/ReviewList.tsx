import { createColumnHelper, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { ChevronLeft, ChevronRight, Star } from "lucide-react";
import { useMemo, useRef } from "react";
import type { Review, ReviewPage } from "@/api/client";
import { CategoryLabel, SentimentBadge, TriageBadge, UrgencyBadge } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/i18n/i18n";
import { cn, textLang } from "@/lib/utils";

const col = createColumnHelper<Review>();
// Module-level so the table sees the same references on every render.
const NO_REVIEWS: Review[] = [];
const coreRowModel = getCoreRowModel<Review>();
const getRowId = (r: Review) => r.id;

interface ReviewListProps {
  page: ReviewPage | undefined;
  loading: boolean;
  onOpen: (id: string) => void;
  onPage: (page: number) => void;
  activeId?: string;
}

export function ReviewList({ page, loading, onOpen, onPage, activeId }: ReviewListProps) {
  const { t, formatDate, formatNumber } = useI18n();
  // Keep column definitions stable across URL changes: new cell functions would remount the rows and
  // destroy the button that opened the drawer, so focus could not return to it.
  const onOpenRef = useRef(onOpen);
  onOpenRef.current = onOpen;

  const columns = useMemo(
    () => [
      col.display({
        id: "review",
        header: () => t("reviews.col.review"),
        cell: ({ row }) => {
          const r = row.original;
          return (
            <button
              type="button"
              data-focus-key={r.id}
              onClick={() => onOpenRef.current(r.id)}
              className="block w-full max-w-[34rem] text-left focus-visible:outline-2"
            >
              <span className="line-clamp-2 text-sm text-ink" lang={textLang(r.review_text)}>
                {r.review_text}
              </span>
              {r.summary ? <span className="mt-0.5 line-clamp-1 block text-xs text-muted">{r.summary}</span> : null}
            </button>
          );
        },
      }),
      col.accessor("urgency", { header: () => t("reviews.col.urgency"), cell: (c) => <UrgencyBadge value={c.getValue()} /> }),
      col.accessor("sentiment", { header: () => t("reviews.col.sentiment"), cell: (c) => <SentimentBadge value={c.getValue()} /> }),
      col.accessor("category", { header: () => t("reviews.col.category"), cell: (c) => <CategoryLabel value={c.getValue()} /> }),
      col.accessor("platform", {
        header: () => t("reviews.col.platform"),
        cell: (c) => (
          <span className="whitespace-nowrap text-sm">
            {c.getValue()} · <span className="tabular">{c.row.original.rating}★</span>
          </span>
        ),
      }),
      col.accessor("date", {
        header: () => t("reviews.col.date"),
        cell: (c) => <span className="tabular whitespace-nowrap text-sm text-muted">{formatDate(c.getValue(), { day: "numeric", month: "short" })}</span>,
      }),
      col.accessor("status", { header: () => t("reviews.col.status"), cell: (c) => <TriageBadge value={c.getValue()} /> }),
    ],
    [t, formatDate],
  );

  // TanStack Table v8 returns functions the React Compiler cannot memoize, so the plugin flags every useReactTable()
  // call by name. Unar does not run the compiler (plain @vitejs/plugin-react); columns are memoized by hand above,
  // rows keep their DOM nodes via getRowId, and filtering, sorting and paging happen on the server.
  // eslint-disable-next-line react-hooks/incompatible-library -- known TanStack Table v8 limitation, see above
  const table = useReactTable({ data: page?.items ?? NO_REVIEWS, columns, getCoreRowModel: coreRowModel, getRowId });

  if (loading && !page) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true" aria-label={t("common.loading")}>
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-16" />
        ))}
      </div>
    );
  }
  if (!page) return null;

  const pages = Math.max(1, Math.ceil(page.total / page.page_size));
  return (
    <div className={cn("flex flex-col gap-3", loading && "opacity-70 transition-opacity")} aria-busy={loading} data-review-list>
      <p className="text-xs text-muted" role="status">
        {t("reviews.count", { total: formatNumber(page.total) })}
      </p>

      {/* Desktop table */}
      <Card className="relative hidden overflow-x-auto md:block" tabIndex={0} role="region" aria-label={t("reviews.title")}>
        <table className="w-full text-left">
          <thead className="border-b border-border bg-slate-50/70 text-xs text-muted">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => (
                  <th key={h.id} scope="col" className="px-4 py-2.5 font-medium">
                    {flexRender(h.column.columnDef.header, h.getContext())}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr
                key={row.id}
                onClick={() => onOpen(row.original.id)}
                className={cn(
                  "cursor-pointer border-b border-border last:border-0 hover:bg-slate-50",
                  activeId === row.original.id && "bg-primary-soft/50",
                )}
              >
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="px-4 py-3 align-top">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {/* Mobile cards */}
      <ul aria-label={t("reviews.title")} className="flex flex-col gap-2 md:hidden">
        {page.items.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              data-focus-key={r.id}
              onClick={() => onOpen(r.id)}
              className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3.5 text-left shadow-[var(--shadow-card)]"
            >
              <span className="mb-2 flex flex-wrap items-center gap-1.5">
                <UrgencyBadge value={r.urgency} />
                <SentimentBadge value={r.sentiment} />
                <TriageBadge value={r.status} />
              </span>
              <span className="line-clamp-3 block text-sm" lang={textLang(r.review_text)}>
                {r.review_text}
              </span>
              {r.summary ? <span className="mt-1 line-clamp-2 block text-xs text-muted">{r.summary}</span> : null}
              <span className="mt-2 flex items-center gap-2 text-xs text-muted">
                {r.platform}
                <span className="flex items-center gap-0.5 tabular">
                  {r.rating}
                  <Star className="size-3" aria-hidden="true" />
                </span>
                · {formatDate(r.date, { day: "numeric", month: "short" })}
              </span>
            </button>
          </li>
        ))}
      </ul>

      {pages > 1 && (
        <nav className="flex items-center justify-end gap-2" aria-label="Pagination">
          <Button variant="secondary" size="sm" disabled={page.page <= 1} onClick={() => onPage(page.page - 1)}>
            <ChevronLeft aria-hidden="true" />
            {t("common.previous")}
          </Button>
          <span className="tabular text-xs text-muted">
            {t("common.page")} {page.page} / {pages}
          </span>
          <Button variant="secondary" size="sm" disabled={page.page >= pages} onClick={() => onPage(page.page + 1)}>
            {t("common.next")}
            <ChevronRight aria-hidden="true" />
          </Button>
        </nav>
      )}
    </div>
  );
}
