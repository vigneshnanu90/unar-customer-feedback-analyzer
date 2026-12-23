import { Copy, LoaderCircle, PenLine, RotateCcw, Save, Sparkles, TriangleAlert, Undo2 } from "lucide-react";
import { useState } from "react";
import { ApiError, type ReplyDraft, type Review } from "@/api/client";
import { useGenerateReply, useReplyDrafts, useSaveReplyEdit } from "@/api/hooks";
import { ModeBadge } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { useI18n } from "@/i18n/i18n";
import type { MessageKey } from "@/i18n/strings";
import { cn, textLang } from "@/lib/utils";

type Lang = ReplyDraft["language"];
const LANGS: Lang[] = ["English", "Tamil", "Tanglish"];
const LANG_KEY: Record<Lang, MessageKey> = { English: "reply.lang.english", Tamil: "reply.lang.tamil", Tanglish: "reply.lang.tanglish" };
const MAX = 2000;

function errorText(t: (k: MessageKey) => string, err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "ai_unavailable") return t("reply.unavailable");
    if (err.status === 429 || err.status === 409) return err.message;
  }
  return t("reply.failed");
}

/**
 * Suggested replies in English, Tamil or Tanglish. Written on request and cached; the person's edits are stored
 * separately from the generated text. Unar never posts a reply: the only way out is copying it.
 */
export function ReplyPanel({ review }: { review: Review }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const own = (LANGS.includes(review.language as Lang) ? review.language : "English") as Lang;
  const [lang, setLang] = useState<Lang>(own);
  const [editing, setEditing] = useState<string | null>(null);
  const ready = review.state === "done";
  const drafts = useReplyDrafts(review.id, ready);
  const generate = useGenerateReply(review.id);
  const save = useSaveReplyEdit(review.id);

  const draft = drafts.data?.find((d) => d.language === lang);
  // The reply written during analysis is in the review's own language: show it until a draft replaces it.
  const fallback = lang === own && review.suggested_reply && (!draft || draft.status === "not_generated") ? review.suggested_reply : null;
  const text = draft?.status === "ready" ? draft.text : fallback;
  const busy = generate.isPending || draft?.status === "processing";

  const copy = async () => {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      notify(t("drawer.copied"));
    } catch {
      /* clipboard unavailable: the text stays selectable */
    }
  };

  const switchLang = (l: Lang) => {
    setLang(l);
    setEditing(null);
    generate.reset();
  };

  return (
    <section aria-labelledby="drawer-reply" className="rounded-[var(--radius-md)] border border-primary-soft bg-primary-soft/40 p-4">
      <h3 id="drawer-reply" className="text-xs font-semibold text-primary">
        {t("reply.title")}
      </h3>

      {!ready ? (
        <p className="mt-2 text-sm text-muted">{t("reply.notReady")}</p>
      ) : (
        <>
          <div role="tablist" aria-label={t("reply.language")} className="mt-3 flex flex-wrap gap-1">
            {LANGS.map((l) => (
              <button
                key={l}
                type="button"
                role="tab"
                aria-selected={lang === l}
                lang={l === "Tamil" ? "ta" : undefined}
                onClick={() => switchLang(l)}
                className={cn(
                  "rounded-full border px-2.5 py-1 text-xs font-medium",
                  lang === l ? "border-primary bg-primary text-white" : "border-border bg-surface text-muted hover:text-ink",
                )}
              >
                {t(LANG_KEY[l])}
                {l === own ? <span className="font-normal"> · {t("reply.lang.original")}</span> : null}
              </button>
            ))}
          </div>

          <div role="tabpanel" aria-live="polite" className="mt-3">
            {editing !== null ? (
              <div className="flex flex-col gap-2">
                <label className="sr-only" htmlFor="reply-edit">
                  {t("reply.editLabel")}
                </label>
                <textarea
                  id="reply-edit"
                  value={editing}
                  maxLength={MAX}
                  onChange={(e) => setEditing(e.target.value)}
                  lang={lang === "Tamil" ? "ta" : undefined}
                  rows={6}
                  className="w-full rounded-[var(--radius-sm)] border border-border bg-surface p-2.5 text-sm leading-relaxed focus-visible:outline-2"
                />
                <span className="tabular self-end text-[11px] text-muted">
                  {editing.length}/{MAX}
                </span>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    disabled={save.isPending || !editing.trim()}
                    onClick={() =>
                      save.mutate(
                        { language: lang, text: editing },
                        { onSuccess: () => (setEditing(null), notify(t("reply.saved"))) },
                      )
                    }
                  >
                    <Save aria-hidden="true" />
                    {t("reply.save")}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                    {t("reply.cancelEdit")}
                  </Button>
                </div>
              </div>
            ) : busy ? (
              <p className="flex items-center gap-2 text-sm text-muted" aria-busy="true">
                <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                {t("reply.generating")}
              </p>
            ) : text ? (
              <p className="whitespace-pre-line text-sm leading-relaxed" lang={textLang(text)}>
                {text}
              </p>
            ) : null}

            {draft?.stale && editing === null ? (
              <p className="mt-2 flex gap-1.5 text-xs text-medium-fg">
                <TriangleAlert className="size-3.5 shrink-0" aria-hidden="true" />
                {t("reply.stale")}
              </p>
            ) : null}
            {draft?.status === "failed" && !busy ? <p className="mt-2 text-xs text-negative-fg">{t("reply.failed")}</p> : null}
            {generate.isError ? <p className="mt-2 text-xs text-negative-fg">{errorText(t, generate.error)}</p> : null}
            {save.isError ? <p className="mt-2 text-xs text-negative-fg">{save.error.message}</p> : null}
          </div>

          {editing === null ? (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {draft?.status !== "ready" ? (
                <Button size="sm" disabled={busy} onClick={() => generate.mutate({ language: lang })}>
                  <Sparkles aria-hidden="true" />
                  {t("reply.generate")}
                </Button>
              ) : (
                <Button size="sm" variant="secondary" disabled={busy} onClick={() => generate.mutate({ language: lang, regenerate: true })}>
                  <RotateCcw aria-hidden="true" />
                  {t("reply.regenerate")}
                </Button>
              )}
              {text ? (
                <Button size="sm" variant="secondary" onClick={() => void copy()}>
                  <Copy aria-hidden="true" />
                  {t("drawer.copy")}
                </Button>
              ) : null}
              {draft?.status === "ready" ? (
                <Button size="sm" variant="ghost" onClick={() => setEditing(draft.text ?? "")}>
                  <PenLine aria-hidden="true" />
                  {t("reply.edit")}
                </Button>
              ) : null}
              {draft?.is_edited ? (
                <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => save.mutate({ language: lang, text: null })}>
                  <Undo2 aria-hidden="true" />
                  {t("reply.restore")}
                </Button>
              ) : null}
            </div>
          ) : null}

          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted">
            {draft?.is_edited ? <span className="font-medium text-ink">{t("reply.edited")}</span> : null}
            {draft?.mode ? <ModeBadge mode={draft.mode} short /> : null}
            {draft?.mode === "demo" ? <span>{t("reply.demoNote")}</span> : null}
            {draft?.mode === "live" && draft.provider ? <span>{t("reply.liveNote", { provider: draft.provider })}</span> : null}
          </div>
          <p className="mt-1 text-xs text-muted">{t("drawer.replyNote")}</p>
        </>
      )}
    </section>
  );
}
