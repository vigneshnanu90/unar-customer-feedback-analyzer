import { AlertTriangle, CheckCircle2, CircleDashed, FlaskConical, Minus, Sparkles, ThumbsDown, ThumbsUp, TriangleAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";

/* Every status = icon + word + colour, so meaning never depends on colour alone. */

export function SentimentBadge({ value }: { value: string | null | undefined }) {
  const { t } = useI18n();
  if (!value) return <span className="text-xs text-slate-500">—</span>;
  const tone = value === "positive" ? "positive" : value === "negative" ? "negative" : "neutral";
  const Icon = value === "positive" ? ThumbsUp : value === "negative" ? ThumbsDown : Minus;
  return (
    <Badge tone={tone}>
      <Icon aria-hidden="true" />
      {t(`sentiment.${value}` as MessageKey)}
    </Badge>
  );
}

export function UrgencyBadge({ value }: { value: string | null | undefined }) {
  const { t } = useI18n();
  if (!value) return <span className="text-xs text-slate-500">—</span>;
  const tone = value === "high" ? "high" : value === "medium" ? "medium" : "low";
  return (
    <Badge tone={tone}>
      {value === "high" ? <AlertTriangle aria-hidden="true" /> : null}
      {t(`urgency.${value}` as MessageKey)}
    </Badge>
  );
}

export function CategoryLabel({ value }: { value: string | null | undefined }) {
  const { t } = useI18n();
  return value ? <span className="text-sm">{t(`category.${value}` as MessageKey)}</span> : <span className="text-slate-500">—</span>;
}

export function TriageBadge({ value }: { value: string }) {
  const { t } = useI18n();
  const map: Record<string, { tone: "positive" | "outline" | "medium" | "low"; icon: typeof CheckCircle2 }> = {
    resolved: { tone: "positive", icon: CheckCircle2 },
    open: { tone: "outline", icon: CircleDashed },
    needs_review: { tone: "medium", icon: TriangleAlert },
    pending: { tone: "low", icon: CircleDashed },
  };
  const { tone, icon: Icon } = map[value] ?? map.open;
  return (
    <Badge tone={tone}>
      <Icon aria-hidden="true" />
      {t(`triage.${value}` as MessageKey)}
    </Badge>
  );
}

export function AnalysisStatusBadge({ value }: { value: string }) {
  const { t } = useI18n();
  const tone = value === "completed" ? "positive" : value === "partial" ? "medium" : value === "failed" ? "negative" : "primary";
  return <Badge tone={tone}>{t(`status.${value}` as MessageKey)}</Badge>;
}

export function ModeBadge({ mode, short = false }: { mode: string | undefined; short?: boolean }) {
  const { t } = useI18n();
  if (!mode) return null;
  return mode === "demo" ? (
    <Badge tone="demo" title={t("demo.badge")}>
      <FlaskConical aria-hidden="true" />
      {short ? t("demo.short") : t("demo.badge")}
    </Badge>
  ) : (
    <Badge tone="primary">
      <Sparkles aria-hidden="true" />
      {t("live.badge")}
    </Badge>
  );
}
