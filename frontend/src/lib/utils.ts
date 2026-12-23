import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

const TAMIL = /[\u0B80-\u0BFF]/;

/** BCP-47 tag for user-supplied text so screen readers and fonts treat Tamil correctly. */
export function textLang(text: string | null | undefined): "ta" | undefined {
  return text && TAMIL.test(text) ? "ta" : undefined;
}

export function pctLabel(pct: number | null | undefined, format: (n: number) => string): string {
  return pct === null || pct === undefined ? "—" : `${format(pct)}%`;
}
