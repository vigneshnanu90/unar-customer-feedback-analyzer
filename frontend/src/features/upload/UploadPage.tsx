import { AlertCircle, CheckCircle2, FileUp, Play } from "lucide-react";
import { useMemo, useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, newIdempotencyKey, type Upload } from "@/api/client";
import { useStartAnalysis, useUpload } from "@/api/hooks";
import { useActiveAnalysis } from "@/components/ActiveAnalysis";
import { ErrorState, PageHeader } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FadeIn } from "@/creative/motion";
import { useI18n } from "@/i18n/i18n";
import { cn, textLang } from "@/lib/utils";

const SAMPLE = `review_id,date,platform,rating,review_text
R-001,2026-12-14,Zomato,5,"சாப்பாடு மிகவும் சுவையாக இருந்தது"
R-002,2026-12-14,Swiggy,2,Bill la extra charge pottanga
R-003,2026-12-15,Google,1,"Wrong order delivered, and the rider was rude"
`;

function downloadSample() {
  const blob = new Blob(["\ufeff" + SAMPLE], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "unar-sample.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export function UploadPage() {
  const { t, formatNumber } = useI18n();
  const navigate = useNavigate();
  const { select } = useActiveAnalysis();
  const upload = useUpload();
  const start = useStartAnalysis();
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  // One idempotency key per validated upload: double-clicks and retries replay the same job.
  const [startKey, setStartKey] = useState(newIdempotencyKey);

  const onFile = (file: File | undefined) => {
    if (!file) return;
    setStartKey(newIdempotencyKey());
    upload.mutate(file);
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    onFile(e.dataTransfer.files[0]);
  };

  const result: Upload | undefined = upload.data;
  const fileError = upload.error instanceof ApiError ? upload.error : undefined;

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader title={t("upload.title")} subtitle={t("upload.requirements")} />

      <Card
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn("border-2 border-dashed transition-colors", dragging ? "border-primary bg-primary-soft/40" : "border-border")}
      >
        <div className="flex flex-col items-center gap-3 px-6 py-10 text-center">
          <span className="flex size-12 items-center justify-center rounded-full bg-primary-soft text-primary">
            <FileUp className="size-6" aria-hidden="true" />
          </span>
          <p className="text-sm font-medium">{t("upload.drop")}</p>
          <div className="flex flex-wrap justify-center gap-2">
            <Button onClick={() => inputRef.current?.click()} disabled={upload.isPending}>
              {upload.isPending ? t("upload.validating") : t("upload.choose")}
            </Button>
            <Button variant="ghost" onClick={downloadSample}>
              {t("upload.template")}
            </Button>
          </div>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            aria-label={t("upload.choose")}
            onChange={(e) => {
              onFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </div>
      </Card>

      {fileError ? (
        <Card role="alert" className="mt-5 border-negative-bg">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-negative-fg">
              <AlertCircle className="size-4" aria-hidden="true" />
              {t("upload.rejected")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm">{fileError.message}</p>
            {(fileError.details ?? []).length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-sm text-muted">
                {(fileError.details ?? []).map((d, i) => (
                  <li key={i}>
                    {d.row ? `${t("upload.row")} ${d.row}: ` : ""}
                    {d.message}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      ) : upload.isError ? (
        <div className="mt-5">
          <ErrorState error={upload.error} />
        </div>
      ) : null}

      {result ? (
        <FadeIn className="mt-5 flex flex-col gap-5">
          <Card>
            <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-5">
              <div className="flex items-center gap-3">
                {result.valid_rows > 0 ? (
                  <CheckCircle2 className="size-6 text-positive-fg" aria-hidden="true" />
                ) : (
                  <AlertCircle className="size-6 text-negative-fg" aria-hidden="true" />
                )}
                <div>
                  <p className="font-medium" role="status">
                    {t("upload.summary", { valid: formatNumber(result.valid_rows), total: formatNumber(result.total_rows) })}
                  </p>
                  <p className="text-xs text-muted">{result.filename}</p>
                  {result.extra_columns.length > 0 && (
                    <p className="text-xs text-muted">{t("upload.extra", { cols: result.extra_columns.join(", ") })}</p>
                  )}
                </div>
              </div>
              {result.valid_rows > 0 ? (
                <Button
                  size="lg"
                  disabled={start.isPending}
                  onClick={() =>
                    start.mutate(
                      { uploadId: result.id, key: startKey },
                      {
                        onSuccess: (a) => {
                          select(a.id);
                          navigate("/dashboard");
                        },
                      },
                    )
                  }
                >
                  <Play aria-hidden="true" />
                  {start.isPending ? t("upload.starting") : t("upload.start")}
                </Button>
              ) : (
                <p className="text-sm font-medium text-negative-fg">{t("upload.noValid")}</p>
              )}
            </CardContent>
          </Card>
          {start.isError ? <ErrorState error={start.error} /> : null}

          {result.exclusions.length > 0 && (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>
                    {t("upload.excluded")} <Badge tone="negative">{result.excluded_rows}</Badge>
                  </CardTitle>
                  <CardDescription>{t("upload.excludedHelp")}</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="relative overflow-x-auto" tabIndex={0} role="region" aria-label={t("upload.excluded")}>
                <table className="w-full text-left text-sm">
                  <thead className="text-xs text-muted">
                    <tr>
                      <th scope="col" className="py-2 pr-4 font-medium">{t("upload.row")}</th>
                      <th scope="col" className="py-2 pr-4 font-medium">review_id</th>
                      <th scope="col" className="py-2 font-medium">{t("upload.reason")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.exclusions.map((e) => (
                      <tr key={e.row} className="border-t border-border align-top">
                        <td className="tabular py-2 pr-4">{e.row}</td>
                        <td className="py-2 pr-4 font-mono text-xs">{e.review_id ?? "—"}</td>
                        <td className="py-2">
                          <ul>
                            {e.reasons.map((r) => (
                              <li key={r.code}>
                                <code className="mr-2 rounded bg-slate-100 px-1 text-xs">{r.code}</code>
                                {r.message}
                              </li>
                            ))}
                          </ul>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}

          {result.preview.length > 0 && <PreviewTable upload={result} />}
        </FadeIn>
      ) : null}
    </div>
  );
}

function PreviewTable({ upload }: { upload: Upload }) {
  const { t } = useI18n();
  const rows = useMemo(() => upload.preview, [upload]);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("upload.preview")}</CardTitle>
      </CardHeader>
      <CardContent className="relative overflow-x-auto" tabIndex={0} role="region" aria-label={t("upload.preview")}>
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              {["upload.row", "drawer.reviewId", "reviews.col.date", "reviews.col.platform", "drawer.rating", "reviews.col.review"].map((k) => (
                <th key={k} scope="col" className="py-2 pr-4 font-medium">
                  {t(k as Parameters<typeof t>[0])}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.review_id} className="border-t border-border align-top">
                <td className="tabular py-2 pr-4 text-muted">{r.row}</td>
                <td className="py-2 pr-4 font-mono text-xs">{r.review_id}</td>
                <td className="tabular py-2 pr-4 whitespace-nowrap">{r.date}</td>
                <td className="py-2 pr-4">{r.platform}</td>
                <td className="tabular py-2 pr-4">{r.rating}★</td>
                <td className="max-w-md py-2 whitespace-pre-line" lang={textLang(r.review_text)}>
                  {r.review_text}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}
