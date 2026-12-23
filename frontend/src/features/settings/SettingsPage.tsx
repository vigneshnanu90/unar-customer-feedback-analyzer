import { CheckCircle2, Eye, EyeOff, Info, Mail, MailX, Send, ShieldCheck, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import type { Schedule } from "@/api/client";
import {
  useEmailPreview,
  useRemoveRecipient,
  useRequestVerification,
  useSchedule,
  useSendReportNow,
  useUpdateSchedule,
  useVerifyRecipient,
} from "@/api/hooks";
import { ErrorState, PageHeader } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";

const TIMES = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, "0")}:00`);
const DELIVERY_TONE: Record<string, "positive" | "negative" | "medium" | "low" | "outline"> = {
  delivered: "positive",
  failed: "negative",
  unknown: "medium",
  pending: "outline",
  processing: "outline",
  no_data: "low",
  skipped: "low",
  cancelled: "low",
};

function Recipient({ schedule }: { schedule: Schedule }) {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const request = useRequestVerification();
  const verify = useVerifyRecipient();
  const remove = useRemoveRecipient();
  const emailOff = schedule.email_provider === "disabled";

  const submitEmail = (e: FormEvent) => {
    e.preventDefault();
    if (email.trim()) request.mutate(email.trim(), { onSuccess: () => setCode("") });
  };
  const submitCode = (e: FormEvent) => {
    e.preventDefault();
    if (/^\d{6}$/.test(code.trim())) verify.mutate(code.trim(), { onSuccess: () => setCode("") });
  };

  return (
    <section aria-labelledby="recipient-heading" className="flex flex-col gap-3">
      <div>
        <h3 id="recipient-heading" className="text-sm font-semibold">
          {t("settings.recipient")}
        </h3>
        <p className="text-xs text-muted">{t("settings.recipientHint")}</p>
      </div>

      {schedule.recipient && schedule.recipient_verified ? (
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="positive">
            <CheckCircle2 aria-hidden="true" />
            {t("settings.verified")}
          </Badge>
          <span className="text-sm font-medium">{schedule.recipient}</span>
          <Button variant="ghost" size="sm" disabled={remove.isPending} onClick={() => remove.mutate(undefined)}>
            <Trash2 aria-hidden="true" />
            {t("settings.remove")}
          </Button>
        </div>
      ) : (
        <form onSubmit={submitEmail} className="flex flex-wrap items-end gap-2">
          <label className="flex min-w-[16rem] flex-1 flex-col gap-1 text-xs text-muted">
            {t("settings.email")}
            <Input
              type="email"
              inputMode="email"
              autoComplete="email"
              value={email}
              maxLength={254}
              onChange={(e) => setEmail(e.target.value)}
              disabled={emailOff}
            />
          </label>
          <Button type="submit" variant="secondary" disabled={emailOff || request.isPending || !email.trim()}>
            <Mail aria-hidden="true" />
            {t("settings.sendCode")}
          </Button>
        </form>
      )}
      {request.isError ? <ErrorState error={request.error} /> : null}

      {schedule.verification_pending && !schedule.recipient_verified ? (
        <form onSubmit={submitCode} className="flex flex-wrap items-end gap-2">
          <p role="status" className="w-full text-xs text-muted">
            {t("settings.codeSent", { email: schedule.recipient_masked ?? "" })}
          </p>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("settings.code")}
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\d{6}"
              className="w-32 tabular tracking-widest"
            />
          </label>
          <Button type="submit" disabled={verify.isPending || code.length !== 6}>
            <ShieldCheck aria-hidden="true" />
            {t("settings.verify")}
          </Button>
        </form>
      ) : null}
      {verify.isError ? <ErrorState error={verify.error} /> : null}
    </section>
  );
}

function Preview() {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const preview = useEmailPreview(undefined, open);
  return (
    <section aria-labelledby="preview-heading" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="preview-heading" className="text-sm font-semibold">
          {t("settings.previewTitle")}
        </h3>
        <Button variant="secondary" size="sm" className="h-auto min-h-8 whitespace-normal py-1.5 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          {open ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
          {open ? t("settings.hidePreview") : t("settings.preview")}
        </Button>
      </div>
      {open ? (
        preview.isError ? (
          <ErrorState error={preview.error} onRetry={() => void preview.refetch()} />
        ) : !preview.data ? (
          <Skeleton className="h-96" />
        ) : (
          <div className="flex flex-col gap-1.5">
            <p className="text-sm">
              <span className="text-muted">{t("settings.subject")}: </span>
              <span className="font-medium">{preview.data.subject}</span>
            </p>
            {/* The server-rendered email, isolated: no scripts, no same-origin access. */}
            <iframe
              title={t("settings.previewTitle")}
              srcDoc={preview.data.html}
              sandbox=""
              className="h-[32rem] w-full rounded-[var(--radius-md)] border border-border bg-white"
            />
          </div>
        )
      ) : null}
    </section>
  );
}

function History({ schedule }: { schedule: Schedule }) {
  const { t, formatDate } = useI18n();
  return (
    <section aria-labelledby="history-heading" className="flex flex-col gap-2">
      <h3 id="history-heading" className="text-sm font-semibold">
        {t("settings.history")}
      </h3>
      {schedule.history.length === 0 ? (
        <p className="text-sm text-muted">{t("settings.historyEmpty")}</p>
      ) : (
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-labelledby="history-heading">
          <table className="w-full min-w-[32rem] text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted">
                <th scope="col" className="py-2 pr-3 font-medium">{t("history.created")}</th>
                <th scope="col" className="py-2 pr-3 font-medium">{t("report.week")}</th>
                <th scope="col" className="py-2 pr-3 font-medium">{t("settings.recipient")}</th>
                <th scope="col" className="py-2 pr-3 font-medium">{t("history.status")}</th>
              </tr>
            </thead>
            <tbody>
              {schedule.history.map((d) => (
                <tr key={d.id} className="border-b border-border/70 last:border-0">
                  <td className="py-2 pr-3 text-xs text-muted">
                    {formatDate(d.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" })}
                    <span className="block">{t(`delivery.kind.${d.kind}` as MessageKey)}</span>
                  </td>
                  <td className="py-2 pr-3 text-xs">{d.kind === "verification" ? "—" : formatDate(d.week_start)}</td>
                  <td className="py-2 pr-3 text-xs">{d.recipient_masked ?? "—"}</td>
                  <td className="py-2 pr-3">
                    <Badge tone={DELIVERY_TONE[d.status] ?? "outline"}>{t(`delivery.${d.status}` as MessageKey)}</Badge>
                    {d.last_error && d.status !== "skipped" ? (
                      <span className="ml-1.5 font-mono text-[11px] text-muted">{d.last_error}</span>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function WeeklyEmail({ schedule }: { schedule: Schedule }) {
  const { t, formatDate } = useI18n();
  const { notify } = useToast();
  const update = useUpdateSchedule();
  const send = useSendReportNow();
  const emailOff = schedule.email_provider === "disabled";
  const verified = schedule.recipient_verified;
  const reasons = schedule.blocking_reasons.filter((r) => r !== "schedule_disabled" || schedule.enabled);

  return (
    <Card className="flex flex-col gap-6 p-5">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Mail className="size-4 text-primary" aria-hidden="true" />
          {t("settings.email.title")}
        </h2>
        <p className="mt-1 text-sm text-muted">{t("settings.email.subtitle")}</p>
      </div>

      {emailOff ? (
        <p role="status" className="flex gap-2 rounded-[var(--radius-md)] bg-slate-100 p-3 text-sm text-muted">
          <MailX className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {t("settings.email.disabled")}
        </p>
      ) : !schedule.scheduled_delivery_allowed ? (
        <p role="status" className="flex gap-2 rounded-[var(--radius-md)] bg-slate-100 p-3 text-sm text-muted">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {t("settings.email.scheduleOff")}
        </p>
      ) : null}

      <Recipient schedule={schedule} />

      <section aria-labelledby="when-heading" className="flex flex-col gap-3">
        <h3 id="when-heading" className="sr-only">
          {t("settings.enable")}
        </h3>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-[var(--color-primary)]"
            checked={schedule.enabled}
            disabled={!verified || update.isPending}
            onChange={(e) => update.mutate({ enabled: e.target.checked })}
          />
          {t("settings.enable")}
        </label>
        <div className="flex flex-wrap gap-3">
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("settings.day")}
            <Select
              value={schedule.weekday}
              onChange={(e) => update.mutate({ weekday: Number(e.target.value) })}
              className="h-8 text-xs"
              disabled={update.isPending}
            >
              {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                <option key={d} value={d}>
                  {t(`weekday.${d}` as MessageKey)}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("settings.time")}
            <Select
              value={schedule.send_time}
              onChange={(e) => update.mutate({ send_time: e.target.value })}
              className="h-8 text-xs"
              disabled={update.isPending}
            >
              {(TIMES.includes(schedule.send_time) ? TIMES : [schedule.send_time, ...TIMES]).map((time) => (
                <option key={time} value={time}>
                  {time}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex items-center gap-2 self-end pb-1.5 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-[var(--color-primary)]"
              checked={schedule.include_pdf}
              disabled={update.isPending}
              onChange={(e) => update.mutate({ include_pdf: e.target.checked })}
            />
            {t("settings.includePdf")}
          </label>
        </div>
        {update.isError ? <ErrorState error={update.error} /> : null}
        <div role="status" className="flex flex-col gap-1 text-xs">
          {schedule.active ? (
            <span className="flex items-center gap-1.5 text-positive-fg">
              <CheckCircle2 className="size-3.5" aria-hidden="true" />
              {t("settings.active")}
            </span>
          ) : (
            reasons.map((r) => (
              <span key={r} className="text-muted">
                · {t(`settings.blocking.${r}` as MessageKey)}
              </span>
            ))
          )}
          {schedule.active && schedule.next_run_at ? (
            <span className="text-muted">
              {t("settings.nextRun", {
                when: formatDate(schedule.next_run_at, {
                  weekday: "long",
                  day: "numeric",
                  month: "short",
                  hour: "2-digit",
                  minute: "2-digit",
                  timeZone: "Asia/Kolkata",
                }),
              })}
            </span>
          ) : null}
          <span className="text-muted">{t("settings.demoNote")}</span>
        </div>
      </section>

      <div className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          className="h-auto min-h-9 whitespace-normal py-2 text-left"
          disabled={emailOff || !verified || send.isPending}
          onClick={() => send.mutate(undefined, { onSuccess: () => notify(t("settings.sent")) })}
        >
          <Send aria-hidden="true" />
          {t("settings.sendNow")}
        </Button>
      </div>
      {send.isError ? <ErrorState error={send.error} /> : null}

      <Preview />
      <History schedule={schedule} />
    </Card>
  );
}

export function SettingsPage() {
  const { t } = useI18n();
  const schedule = useSchedule();
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("settings.title")} />
      {schedule.isError ? (
        <ErrorState error={schedule.error} onRetry={() => void schedule.refetch()} />
      ) : !schedule.data ? (
        <Skeleton className="h-96" />
      ) : (
        <WeeklyEmail schedule={schedule.data} />
      )}
    </div>
  );
}
