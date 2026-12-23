import {
  AlertTriangle,
  ArrowLeftRight,
  FileBarChart2,
  History,
  LayoutDashboard,
  ListFilter,
  Menu,
  MessagesSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Upload,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { useAnalysisStatus, useRetryFailed } from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Sheet } from "@/components/ui/sheet";
import { PageTransition } from "@/creative/motion";
import { useI18n, type Locale } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { cn } from "@/lib/utils";
import { useActiveAnalysis } from "./ActiveAnalysis";
import { Wordmark } from "./BrandMark";
import { ModeBadge } from "./StatusBadges";

interface NavEntry {
  to: string;
  label: MessageKey;
  icon: LucideIcon;
}

const NAV: { group: MessageKey; items: NavEntry[] }[] = [
  { group: "nav.group.overview", items: [{ to: "/dashboard", label: "nav.dashboard", icon: LayoutDashboard }] },
  {
    group: "nav.group.feedback",
    items: [
      { to: "/urgent", label: "nav.urgent", icon: AlertTriangle },
      { to: "/reviews", label: "nav.reviews", icon: ListFilter },
      { to: "/upload", label: "nav.upload", icon: Upload },
    ],
  },
  {
    group: "nav.group.intelligence",
    items: [
      { to: "/reports", label: "nav.reports", icon: FileBarChart2 },
      { to: "/compare", label: "nav.compare", icon: ArrowLeftRight },
      { to: "/ask", label: "nav.ask", icon: MessagesSquare },
    ],
  },
  {
    group: "nav.group.management",
    items: [
      { to: "/history", label: "nav.history", icon: History },
      { to: "/settings", label: "nav.settings", icon: Settings },
    ],
  },
];

function NavItems({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col gap-4">
      {NAV.map(({ group, items }) => (
        <div key={group} role="group" aria-labelledby={`nav-${group}`}>
          <p
            id={`nav-${group}`}
            className={cn(
              "mb-1 px-2.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500",
              collapsed && "sr-only",
            )}
          >
            {t(group)}
          </p>
          <ul className="flex flex-col gap-0.5">
            {items.map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  onClick={onNavigate}
                  title={collapsed ? t(label) : undefined}
                  className={({ isActive }) =>
                    cn(
                      "flex h-9 items-center gap-3 rounded-[var(--radius-sm)] px-2.5 text-sm font-medium transition-colors duration-150",
                      isActive ? "bg-primary-soft text-primary" : "text-muted hover:bg-slate-100 hover:text-ink",
                      collapsed && "justify-center px-0",
                    )
                  }
                >
                  <Icon className="size-[18px] shrink-0" aria-hidden="true" />
                  <span className={cn(collapsed && "sr-only")}>{t(label)}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function LanguageToggle() {
  const { locale, setLocale, t } = useI18n();
  const options: { value: Locale; label: string; lang: string }[] = [
    { value: "en", label: "EN", lang: "en" },
    { value: "ta", label: "தமிழ்", lang: "ta" },
  ];
  return (
    <div role="group" aria-label={t("header.language")} className="flex rounded-[var(--radius-sm)] border border-border bg-surface p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          lang={o.lang}
          aria-pressed={locale === o.value}
          onClick={() => setLocale(o.value)}
          className={cn(
            "rounded-[4px] px-2 py-1 text-xs font-medium",
            locale === o.value ? "bg-primary text-white" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function BatchPicker() {
  const { t, formatDate } = useI18n();
  const { analyses, analysisId, select } = useActiveAnalysis();
  if (!analyses.length) return <span className="text-xs text-slate-500">{t("header.noBatch")}</span>;
  return (
    <label className="flex min-w-0 items-center gap-2">
      <span className="hidden text-xs font-medium text-muted sm:inline">{t("header.batch")}</span>
      <Select
        value={analysisId}
        onChange={(e) => select(e.target.value)}
        className="h-8 min-w-0 max-w-[16rem] text-xs sm:max-w-[22rem]"
        aria-label={t("header.batch")}
      >
        {analyses.map((a) => (
          <option key={a.id} value={a.id}>
            {a.filename} · {formatDate(a.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
          </option>
        ))}
      </Select>
    </label>
  );
}

/** Progress for the active batch: visible while running, and when rows need review. */
function ProcessingBanner() {
  const { t } = useI18n();
  const { analysisId } = useActiveAnalysis();
  const status = useAnalysisStatus(analysisId);
  const retry = useRetryFailed();
  const s = status.data;
  if (!s) return null;
  const running = s.status === "queued" || s.status === "running";
  if (!running && s.failed === 0) return null;
  return (
    <div
      className={cn(
        "border-b px-4 py-2.5 sm:px-6",
        running ? "border-primary-soft bg-primary-soft/60" : "border-amber-200 bg-medium-bg",
      )}
    >
      {running ? (
        <div className="flex flex-col gap-1.5" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-medium text-primary">{t("progress.title")}</span>
            <span className="tabular text-muted">{t("progress.detail", { done: s.done, total: s.total, failed: s.failed })}</span>
          </div>
          <Progress value={s.progress} label={t("progress.title")} />
        </div>
      ) : (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 text-xs text-medium-fg">
          <span className="flex items-center gap-2">
            <AlertTriangle className="size-4" aria-hidden="true" />
            {t("progress.failedBanner", { failed: s.failed })}
          </span>
          <Button size="sm" variant="secondary" disabled={retry.isPending} onClick={() => analysisId && retry.mutate(analysisId)}>
            {t("progress.retry")}
          </Button>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const location = useLocation();
  const { analysis } = useActiveAnalysis();
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return window.localStorage.getItem("unar.sidebar") === "collapsed";
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    try {
      window.localStorage.setItem("unar.sidebar", collapsed ? "collapsed" : "expanded");
    } catch {
      /* ignore */
    }
  }, [collapsed]);

  return (
    <div className="flex min-h-screen bg-bg">
      <a
        href="#main"
        className="sr-only z-50 rounded bg-primary px-3 py-2 text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
      >
        {t("nav.skip")}
      </a>

      <aside
        aria-label="Primary"
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200 md:flex",
          collapsed ? "w-[68px]" : "w-60",
        )}
      >
        <div className={cn("flex h-14 items-center border-b border-border", collapsed ? "justify-center" : "px-4")}>
          <Link to="/" aria-label={collapsed ? "Unar home" : undefined}>
            <Wordmark compact={collapsed} />
          </Link>
        </div>
        <nav className="flex-1 overflow-y-auto p-3" aria-label="Main">
          <NavItems collapsed={collapsed} />
        </nav>
        <div className={cn("border-t border-border p-3", collapsed && "flex justify-center")}>
          <Button
            variant="ghost"
            size={collapsed ? "icon" : "sm"}
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? t("nav.expand") : t("nav.collapse")}
            aria-expanded={!collapsed}
            className={cn(!collapsed && "w-full justify-start")}
          >
            {collapsed ? <PanelLeftOpen aria-hidden="true" /> : <PanelLeftClose aria-hidden="true" />}
            {!collapsed && <span>{t("nav.collapse")}</span>}
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-surface/95 px-4 backdrop-blur sm:px-6">
          <Button variant="ghost" size="icon" className="md:hidden" aria-label={t("nav.menu")} onClick={() => setMobileOpen(true)}>
            <Menu aria-hidden="true" />
          </Button>
          <Link to="/" className="md:hidden" aria-label="Unar home">
            <Wordmark compact />
          </Link>
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <BatchPicker />
            <span className="hidden lg:inline-flex">
              <ModeBadge mode={analysis?.mode} />
            </span>
            <span className="lg:hidden">
              <ModeBadge mode={analysis?.mode} short />
            </span>
          </div>
          <LanguageToggle />
        </header>
        <ProcessingBanner />
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 focus:outline-none sm:px-6">
          <PageTransition routeKey={location.pathname}>{children}</PageTransition>
        </main>
      </div>

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen} title={<Wordmark />} closeLabel={t("common.close")} side="left" className="max-w-[280px]">
        <nav className="p-3" aria-label="Main">
          <NavItems collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </nav>
      </Sheet>
    </div>
  );
}
