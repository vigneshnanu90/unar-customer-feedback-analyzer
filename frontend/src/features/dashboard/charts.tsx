import { BarChart3, Table2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Bucket, Dashboard } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useI18n } from "@/i18n/i18n";
import { pctLabel } from "@/lib/utils";

export const SENTIMENT_COLORS: Record<string, string> = { positive: "#059669", neutral: "#94A3B8", negative: "#E11D48" };
const SERIES = ["#4F46E5", "#0284C7", "#0D9488", "#D97706", "#7C3AED", "#DB2777"];

interface ChartCardProps {
  title: string;
  denominator: string;
  buckets: Bucket[];
  label: (key: string) => string;
  onSelect: (key: string) => void;
  colors?: Record<string, string>;
  kind: "donut" | "bars";
}

/** Chart + accessible alternative: legend buttons drill into reviews, and a table view lists every value. */
export function ChartCard({ title, denominator, buckets, label, onSelect, colors, kind }: ChartCardProps) {
  const { t, formatNumber } = useI18n();
  const [asTable, setAsTable] = useState(false);
  const data = buckets.map((b, i) => ({ ...b, name: label(b.key), fill: colors?.[b.key] ?? SERIES[i % SERIES.length] }));
  const empty = buckets.every((b) => b.count === 0);
  const summary = buckets.map((b) => `${label(b.key)} ${b.count}`).join(", ");

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{denominator}</CardDescription>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
          aria-label={asTable ? t("common.showChart") : t("common.showTable")}
          title={asTable ? t("common.showChart") : t("common.showTable")}
        >
          {asTable ? <BarChart3 aria-hidden="true" /> : <Table2 aria-hidden="true" />}
        </Button>
      </CardHeader>
      <CardContent>
        {asTable ? (
          <table className="w-full text-sm">
            <caption className="sr-only">{title}</caption>
            <thead className="text-xs text-muted">
              <tr>
                <th scope="col" className="py-1.5 text-left font-medium">{title}</th>
                <th scope="col" className="py-1.5 text-right font-medium">#</th>
                <th scope="col" className="py-1.5 text-right font-medium">%</th>
              </tr>
            </thead>
            <tbody>
              {data.map((d) => (
                <tr key={d.key} className="border-t border-border">
                  <td className="py-1.5">
                    <button type="button" className="text-left text-primary hover:underline" onClick={() => onSelect(d.key)}>
                      {d.name}
                    </button>
                  </td>
                  <td className="tabular py-1.5 text-right">{formatNumber(d.count)}</td>
                  <td className="tabular py-1.5 text-right text-muted">{pctLabel(d.pct, (n) => formatNumber(n))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <>
            <div className="h-[200px]" role="img" aria-label={`${title}: ${summary}`}>
              {empty ? (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">—</div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  {kind === "donut" ? (
                    <PieChart>
                      <Pie
                        data={data}
                        dataKey="count"
                        nameKey="name"
                        innerRadius={52}
                        outerRadius={82}
                        paddingAngle={2}
                        isAnimationActive={false}
                        onClick={(_entry: unknown, index: number) => data[index] && onSelect(data[index].key)}
                        className="cursor-pointer"
                      >
                        {data.map((d) => (
                          <Cell key={d.key} fill={d.fill} stroke="#fff" />
                        ))}
                      </Pie>
                      <Tooltip formatter={(v) => formatNumber(Number(v))} />
                    </PieChart>
                  ) : (
                    <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 4 }}>
                      <CartesianGrid horizontal={false} stroke="#E2E8F0" />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                      <YAxis type="category" dataKey="name" width={96} tick={{ fontSize: 12, fill: "#0F172A" }} />
                      <Tooltip cursor={{ fill: "#EEF2FF" }} formatter={(v) => formatNumber(Number(v))} />
                      <Bar
                        dataKey="count"
                        radius={[0, 4, 4, 0]}
                        isAnimationActive={false}
                        onClick={(_entry: unknown, index: number) => data[index] && onSelect(data[index].key)}
                        className="cursor-pointer"
                      >
                        {data.map((d) => (
                          <Cell key={d.key} fill={d.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  )}
                </ResponsiveContainer>
              )}
            </div>
            <ul className="mt-3 flex flex-wrap gap-x-3 gap-y-1.5">
              {data.map((d) => (
                <li key={d.key}>
                  <button
                    type="button"
                    onClick={() => onSelect(d.key)}
                    className="flex min-h-6 items-center gap-1.5 rounded px-1.5 py-1 text-xs text-muted hover:text-ink"
                  >
                    <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: d.fill }} />
                    <span className="text-ink">{d.name}</span>
                    <span className="tabular">
                      {formatNumber(d.count)} · {pctLabel(d.pct, (n) => formatNumber(n))}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function TrendCard({ dashboard, title, onSelectDay }: { dashboard: Dashboard; title: string; onSelectDay: (d: string) => void }) {
  const { t, formatNumber, formatDate } = useI18n();
  const [asTable, setAsTable] = useState(false);
  const data = dashboard.daily.map((d) => ({ ...d, label: formatDate(d.date, { day: "numeric", month: "short" }) }));
  const pending = (d: (typeof data)[number]) => d.total - d.positive - d.neutral - d.negative;
  const legend = (value: string): ReactNode => t(`sentiment.${value}` as Parameters<typeof t>[0]);
  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{dashboard.denominators.platform}</CardDescription>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
          aria-label={asTable ? t("common.showChart") : t("common.showTable")}
        >
          {asTable ? <BarChart3 aria-hidden="true" /> : <Table2 aria-hidden="true" />}
        </Button>
      </CardHeader>
      <CardContent>
        {asTable ? (
          <div className="max-h-[260px] overflow-y-auto" tabIndex={0} role="region" aria-label={title}>
            <table className="w-full text-sm">
              <caption className="sr-only">{title}</caption>
              <thead className="sticky top-0 bg-surface text-xs text-muted">
                <tr>
                  <th scope="col" className="py-1.5 text-left font-medium">{t("reviews.col.date")}</th>
                  <th scope="col" className="py-1.5 text-right font-medium">{t("sentiment.positive")}</th>
                  <th scope="col" className="py-1.5 text-right font-medium">{t("sentiment.neutral")}</th>
                  <th scope="col" className="py-1.5 text-right font-medium">{t("sentiment.negative")}</th>
                  <th scope="col" className="py-1.5 text-right font-medium">{t("urgency.high")}</th>
                  <th scope="col" className="py-1.5 text-right font-medium">Σ</th>
                </tr>
              </thead>
              <tbody>
                {data.map((d) => (
                  <tr key={d.date} className="border-t border-border tabular">
                    <td className="py-1.5">
                      <button type="button" className="text-primary hover:underline" onClick={() => onSelectDay(d.date)}>
                        {d.label}
                      </button>
                    </td>
                    <td className="py-1.5 text-right">{d.positive}</td>
                    <td className="py-1.5 text-right">{d.neutral}</td>
                    <td className="py-1.5 text-right">{d.negative}</td>
                    <td className="py-1.5 text-right">{d.high}</td>
                    <td className="py-1.5 text-right font-medium">{d.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div
            className="h-[260px]"
            role="img"
            aria-label={`${title}: ${data.map((d) => `${d.label} ${d.total}`).join(", ")}`}
          >
            {data.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-500">—</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.map((d) => ({ ...d, pending: pending(d) }))} margin={{ left: -16, right: 8, top: 8 }}>
                  <CartesianGrid vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#475569" }} interval="preserveStartEnd" />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                  <Tooltip cursor={{ fill: "#EEF2FF" }} formatter={(v, name) => [formatNumber(Number(v)), legend(String(name))]} />
                  <Legend formatter={(v) => <span className="text-xs text-muted">{legend(String(v))}</span>} />
                  {(["positive", "neutral", "negative"] as const).map((k) => (
                    <Bar
                      key={k}
                      dataKey={k}
                      stackId="s"
                      fill={SENTIMENT_COLORS[k]}
                      isAnimationActive={false}
                      onClick={(_entry: unknown, index: number) => data[index] && onSelectDay(data[index].date)}
                      className="cursor-pointer"
                    />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
