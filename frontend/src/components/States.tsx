import { AlertCircle, Inbox, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/i18n/i18n";

export function EmptyState({ title, children, icon: Icon = Inbox }: { title: string; children?: ReactNode; icon?: LucideIcon }) {
  return (
    <Card className="flex flex-col items-center gap-3 px-6 py-12 text-center">
      <span className="flex size-11 items-center justify-center rounded-full bg-primary-soft text-primary">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <p className="max-w-md text-sm text-muted">{title}</p>
      {children}
    </Card>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n();
  const notFound = error instanceof ApiError && error.status === 404;
  const message = notFound ? t("common.notFound") : error instanceof Error ? error.message : t("common.error");
  return (
    <Card role="alert" className="flex flex-col items-center gap-3 border-negative-bg px-6 py-10 text-center">
      <AlertCircle className="size-6 text-negative-fg" aria-hidden="true" />
      <p className="max-w-md text-sm text-ink">{message}</p>
      {error instanceof ApiError && error.requestId ? (
        <p className="text-xs text-slate-500">Request ID {error.requestId}</p>
      ) : null}
      {onRetry && !notFound ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          {t("common.retry")}
        </Button>
      ) : null}
    </Card>
  );
}

/** A loading placeholder screen readers announce: role="status" with a text label; the skeletons inside are
 *  decorative (aria-hidden). Never put aria-label on a plain div: it has no role to name. */
export function Loading({ className, label, children }: { className?: string; label?: string; children?: ReactNode }) {
  const { t } = useI18n();
  return (
    <div role="status" className={className}>
      <span className="sr-only">{label ?? t("common.loading")}</span>
      {children}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle ? <p className="mt-1 text-sm text-muted">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
