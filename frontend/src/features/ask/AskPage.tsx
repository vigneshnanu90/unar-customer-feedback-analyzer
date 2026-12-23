import { ArrowRight, LoaderCircle, MessagesSquare, SendHorizontal, ShieldCheck, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type { AskAnswer } from "@/api/client";
import { useAsk, type ReviewFilters } from "@/api/hooks";
import { CategoryLabel, ModeBadge, SentimentBadge, UrgencyBadge } from "@/components/StatusBadges";
import { ErrorState, PageHeader } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { toSearch } from "@/features/reviews/filters";
import { useI18n } from "@/i18n/i18n";
import { textLang } from "@/lib/utils";

const EXAMPLES = [
  "What are the top complaints this week?",
  "How did this week compare with last week?",
  "Which reviews are urgent?",
  "Compare Swiggy and Zomato",
  "Show reviews mentioning packaging",
  "இந்த வாரம் புகார்கள் என்ன?",
];

const SHOWN_FACTS = 4;
const SHOWN_REVIEWS = 3;

interface Turn {
  id: number;
  question: string;
  answer?: AskAnswer;
  error?: Error;
}

/** Turn the answer's drill-down filters (never review text) into a review-list link. */
function drilldownHref(d: AskAnswer["drilldown"]): string | null {
  if (!d) return null;
  const { week_start, ...rest } = d as Record<string, unknown>;
  const filters: ReviewFilters = {};
  for (const [k, v] of Object.entries(rest)) {
    if (Array.isArray(v) && v.every((x) => typeof x === "string")) (filters as Record<string, string[]>)[k] = v as string[];
  }
  const week = typeof week_start === "string" ? week_start : undefined;
  return `/reviews?${toSearch(filters, { kind: "all", week_start: week }).toString()}`;
}

function AnswerCard({ answer }: { answer: AskAnswer }) {
  const { t, formatDate } = useI18n();
  const href = drilldownHref(answer.drilldown);
  if (answer.status === "unsupported") {
    return (
      <div className="flex flex-col gap-2">
        <p className="text-sm font-medium">{t("ask.unsupportedTitle")}</p>
        <p className="text-sm text-muted">{answer.answer}</p>
      </div>
    );
  }
  // One plain-language headline first; the verified figures under it; the full computed sentence, any further
  // figures and the wording note fold away under "How this was worked out".
  const headline = answer.wording?.text ?? (answer.status === "no_data" ? t("ask.noData") : answer.answer);
  const shown = answer.facts.slice(0, SHOWN_FACTS);
  const more = answer.facts.slice(SHOWN_FACTS);
  const factList = (facts: AskAnswer["facts"]) => (
    <dl className="grid gap-2 sm:grid-cols-2">
      {facts.map((f) => (
        <div key={f.id} className="rounded-[var(--radius-sm)] border border-border bg-slate-50 px-3 py-2">
          <dt className="text-xs text-muted">{f.label}</dt>
          <dd className="tabular text-sm font-semibold">{f.display}</dd>
        </div>
      ))}
    </dl>
  );
  return (
    <div className="flex flex-col gap-3">
      <p className="text-[15px] leading-relaxed">{headline}</p>
      {answer.period ? <p className="text-xs text-muted">{t("ask.period", { period: answer.period })}</p> : null}
      {shown.length > 0 ? (
        <section aria-label={t("ask.facts")}>
          <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-muted">
            <ShieldCheck className="size-3.5 text-positive-fg" aria-hidden="true" />
            {t("ask.facts")}
          </p>
          {factList(shown)}
        </section>
      ) : null}
      {answer.reviews.length > 0 ? (
        <section aria-label={t("ask.reviews")}>
          <p className="mb-1.5 text-xs font-medium text-muted">{t("ask.reviews")}</p>
          <ul className="flex flex-col gap-2">
            {answer.reviews.slice(0, SHOWN_REVIEWS).map((r) => (
              <li key={r.id} className="rounded-[var(--radius-sm)] border border-border px-3 py-2">
                <p className="line-clamp-2 text-sm" lang={textLang(r.excerpt)}>
                  {r.excerpt}
                </p>
                <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                  <UrgencyBadge value={r.urgency} />
                  <SentimentBadge value={r.sentiment} />
                  <CategoryLabel value={r.category} />
                  <span>
                    · {r.platform} · {formatDate(r.date)} · {r.rating}★
                  </span>
                </p>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {href ? (
        <div>
          <Button size="sm" variant="secondary" asChild>
            <Link to={href}>
              {t("ask.openReviews")}
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        </div>
      ) : null}
      {answer.wording || more.length > 0 ? (
        <details className="text-sm text-muted">
          <summary className="cursor-pointer select-none text-xs font-medium hover:text-ink">{t("ask.details")}</summary>
          <div className="mt-2 flex flex-col gap-2">
            {answer.wording ? <p>{answer.status === "no_data" ? t("ask.noData") : answer.answer}</p> : null}
            {more.length > 0 ? factList(more) : null}
            {answer.wording ? (
              <p className="flex items-center gap-1.5 text-xs">
                <ModeBadge mode={answer.wording.mode} short />
                {answer.wording.mode === "demo"
                  ? t("ask.wordingDemo")
                  : t("ask.wordingNote", { provider: answer.wording.provider, mode: answer.wording.mode })}
              </p>
            ) : null}
          </div>
        </details>
      ) : null}
    </div>
  );
}

export function AskPage() {
  const { t } = useI18n();
  const ask = useAsk();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const nextId = useRef(1);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [turns]);

  const send = (text: string) => {
    const q = text.trim();
    if (q.length < 3 || ask.isPending) return;
    const id = nextId.current++;
    setTurns((all) => [...all, { id, question: q }]);
    setQuestion("");
    ask.mutate(
      { question: q },
      {
        onSuccess: (answer) => setTurns((all) => all.map((x) => (x.id === id ? { ...x, answer } : x))),
        onError: (error) => setTurns((all) => all.map((x) => (x.id === id ? { ...x, error } : x))),
      },
    );
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(question);
  };

  return (
    <div className="mx-auto flex max-w-3xl flex-col">
      <PageHeader
        title={t("ask.title")}
        subtitle={t("ask.subtitle")}
        actions={
          turns.length ? (
            <Button variant="ghost" size="sm" onClick={() => setTurns([])}>
              <Trash2 aria-hidden="true" />
              {t("ask.clear")}
            </Button>
          ) : null
        }
      />

      <p className="mb-4 flex items-center gap-2 text-xs text-muted">
        <ShieldCheck className="size-4 shrink-0 text-positive-fg" aria-hidden="true" />
        {t("ask.privacy")}
      </p>

      <ol aria-live="polite" className="flex flex-col gap-4">
        {turns.map((turn) => (
          <li key={turn.id} className="flex flex-col gap-2">
            <div className="self-end rounded-[var(--radius-md)] bg-primary px-3.5 py-2 text-sm text-white" lang={textLang(turn.question)}>
              <span className="sr-only">{t("ask.you")}: </span>
              {turn.question}
            </div>
            <Card className="p-4">
              <span className="sr-only">{t("ask.unar")}: </span>
              {turn.answer ? (
                <AnswerCard answer={turn.answer} />
              ) : turn.error ? (
                <ErrorState error={turn.error} onRetry={() => send(turn.question)} />
              ) : (
                <p role="status" className="flex items-center gap-2 text-sm text-muted">
                  <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                  {t("ask.thinking")}
                </p>
              )}
            </Card>
          </li>
        ))}
      </ol>
      <div ref={endRef} />

      {turns.length === 0 ? (
        <section aria-labelledby="ask-examples" className="mb-4">
          <h2 id="ask-examples" className="mb-2 flex items-center gap-2 text-sm font-medium">
            <MessagesSquare className="size-4 text-primary" aria-hidden="true" />
            {t("ask.examples")}
          </h2>
          <ul className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <li key={ex}>
                <button
                  type="button"
                  onClick={() => send(ex)}
                  lang={textLang(ex)}
                  className="rounded-full border border-border bg-surface px-3 py-1.5 text-left text-sm text-ink hover:border-primary hover:text-primary"
                >
                  {ex}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <form onSubmit={onSubmit} className="sticky bottom-0 mt-4 flex gap-2 border-t border-border bg-bg py-3">
        <label className="min-w-0 flex-1">
          <span className="sr-only">{t("ask.label")}</span>
          <Input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={300}
            placeholder={t("ask.placeholder")}
            className="w-full"
            autoComplete="off"
          />
        </label>
        <Button type="submit" disabled={question.trim().length < 3 || ask.isPending}>
          <SendHorizontal aria-hidden="true" />
          {t("ask.send")}
        </Button>
      </form>
    </div>
  );
}
