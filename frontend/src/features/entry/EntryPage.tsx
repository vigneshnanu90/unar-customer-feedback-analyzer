import { ArrowRight, FlaskConical, Languages, ShieldCheck, Upload } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { DemoDataset } from "@/api/client";
import { useStartDemo } from "@/api/hooks";
import { useActiveAnalysis } from "@/components/ActiveAnalysis";
import { BrandMark } from "@/components/BrandMark";
import { AnalysisStatusBadge, ModeBadge } from "@/components/StatusBadges";
import { ErrorState, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { FadeIn } from "@/creative/motion";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";

const DATASETS: DemoDataset[] = ["standard", "two_weeks", "previous_week", "current_week", "quick", "multi_aspect", "tamil_tanglish", "urgent"];

export function EntryPage() {
  const { t, formatDate } = useI18n();
  const navigate = useNavigate();
  const { analyses, loading, select } = useActiveAnalysis();
  const demo = useStartDemo();

  const [dataset, setDataset] = useState<DemoDataset>("standard");
  const startScenario = () =>
    demo.mutate(dataset, {
      onSuccess: (a) => {
        select(a.id);
        navigate(dataset === "two_weeks" ? "/compare" : "/dashboard");
      },
    });
  // The two-week story is the main demo: it shows a week-over-week change, then Ask Unar explains it.
  const startDemo = () =>
    demo.mutate("two_weeks", {
      onSuccess: (a) => {
        select(a.id);
        navigate("/compare");
      },
    });

  return (
    <div className="mx-auto max-w-4xl">
      <FadeIn>
        <section className="flex flex-col items-start gap-5 pb-8 pt-4 sm:pt-10">
          <div className="flex items-center gap-3">
            <BrandMark size={44} title="Unar" />
            <div className="leading-tight">
              <p className="flex items-baseline gap-2">
                <span className="text-2xl font-semibold tracking-tight">Unar</span>
                <span lang="ta" className="tamil text-xl font-medium text-primary">
                  உணர்
                </span>
              </p>
              <p lang="ta" className="tamil text-sm text-muted">
                ஆயிரம் கருத்துகள். ஆழமான புரிதல்.
              </p>
              <p className="text-xs text-slate-500">A thousand opinions. A deeper understanding.</p>
            </div>
          </div>
          <h1 className="max-w-2xl text-3xl font-semibold leading-tight tracking-tight text-ink sm:text-[34px]">{t("entry.title")}</h1>
          <p className="max-w-2xl text-[15px] leading-relaxed text-muted">{t("entry.subtitle")}</p>
          <div className="flex w-full flex-col gap-3 sm:flex-row">
            <Button size="lg" onClick={startDemo} disabled={demo.isPending} className="sm:w-auto">
              <FlaskConical aria-hidden="true" />
              {demo.isPending ? t("entry.startingDemo") : t("entry.tryDemo")}
            </Button>
            <Button size="lg" variant="secondary" asChild>
              <Link to="/upload">
                <Upload aria-hidden="true" />
                {t("entry.upload")}
              </Link>
            </Button>
          </div>
          <p className="text-xs text-muted">
            <span className="font-medium text-demo-fg">{t("demo.badge")}.</span> {t("entry.tryDemoHint")}
          </p>
          {demo.isError ? <ErrorState error={demo.error} onRetry={startDemo} /> : null}
        </section>
      </FadeIn>

      <div className="grid gap-3 pb-8 sm:grid-cols-3">
        {[
          { icon: Languages, text: "English · தமிழ் · Tanglish" },
          { icon: ShieldCheck, text: "Numbers computed from your data, never invented" },
          { icon: Upload, text: t("entry.uploadHint") },
        ].map(({ icon: Icon, text }) => (
          <div key={text} className="flex items-center gap-2.5 rounded-[var(--radius-md)] border border-border bg-surface px-3.5 py-3 text-xs text-muted">
            <Icon className="size-4 shrink-0 text-primary" aria-hidden="true" />
            <span>{text}</span>
          </div>
        ))}
      </div>

      <section aria-labelledby="scenarios-heading" className="mb-8">
        <h2 id="scenarios-heading" className="text-sm font-semibold text-ink">
          {t("entry.scenarios")}
        </h2>
        <p className="mb-3 text-xs text-muted">{t("entry.scenariosHint")}</p>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <label className="min-w-0 flex-1">
            <span className="sr-only">{t("entry.scenarios")}</span>
            <Select value={dataset} onChange={(e) => setDataset(e.target.value as DemoDataset)} className="w-full">
              {DATASETS.map((d) => (
                <option key={d} value={d}>
                  {t(`dataset.${d}` as MessageKey)}
                </option>
              ))}
            </Select>
          </label>
          <Button variant="secondary" onClick={startScenario} disabled={demo.isPending}>
            <FlaskConical aria-hidden="true" />
            {t("dataset.load")}
          </Button>
        </div>
      </section>

      <section aria-labelledby="recent-heading">
        <h2 id="recent-heading" className="mb-3 text-sm font-semibold text-ink">
          {t("entry.recent")}
        </h2>
        {loading ? (
          <Loading className="flex flex-col gap-2">
            <Skeleton className="h-14" />
            <Skeleton className="h-14" />
          </Loading>
        ) : analyses.length === 0 ? (
          <p className="text-sm text-muted">{t("history.empty")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {analyses.slice(0, 5).map((a) => (
              <li key={a.id}>
                <Card className="flex flex-wrap items-center gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{a.filename}</p>
                    <p className="text-xs text-muted">
                      {formatDate(a.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} ·{" "}
                      <span className="tabular">
                        {a.done}/{a.total}
                      </span>
                    </p>
                  </div>
                  <ModeBadge mode={a.mode} short />
                  <AnalysisStatusBadge value={a.status} />
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      select(a.id);
                      navigate("/dashboard");
                    }}
                  >
                    {t("common.view")}
                    <ArrowRight aria-hidden="true" />
                  </Button>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
