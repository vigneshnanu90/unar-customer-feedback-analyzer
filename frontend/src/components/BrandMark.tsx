/* Original Unar mark: a feedback bubble whose dot rises into insight bars (voices → understanding). */
export function BrandMark({ size = 28, title }: { size?: number; title?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" role={title ? "img" : undefined} aria-hidden={title ? undefined : true}>
      {title ? <title>{title}</title> : null}
      <rect x="2" y="2" width="28" height="23" rx="7" fill="#4F46E5" />
      <path d="M9 24.5 L9 30 L15.5 24.5 Z" fill="#4F46E5" />
      <circle cx="9.5" cy="17.5" r="2" fill="#FFFFFF" />
      <rect x="14" y="11.5" width="4" height="8" rx="2" fill="#FFFFFF" opacity="0.92" />
      <rect x="20.5" y="7" width="4" height="12.5" rx="2" fill="#C7D2FE" />
    </svg>
  );
}

export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <BrandMark size={compact ? 26 : 30} />
      {!compact && (
        <span className="flex items-baseline gap-1.5 leading-none">
          <span className="text-[17px] font-semibold tracking-tight text-ink">Unar</span>
          <span lang="ta" className="tamil text-[15px] font-medium text-primary">
            உணர்
          </span>
        </span>
      )}
    </span>
  );
}
