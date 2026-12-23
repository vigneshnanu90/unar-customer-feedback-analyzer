import * as Popover from "@radix-ui/react-popover";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface Option {
  value: string;
  label: string;
}

interface MultiSelectProps {
  label: string;
  options: Option[];
  value: string[];
  onChange: (value: string[]) => void;
  allLabel: string;
  clearLabel: string;
}

/** Filter chip with a checkbox list (OR within the filter). Keyboard: Tab to the chip, Enter/Space opens, Esc closes. */
export function MultiSelect({ label, options, value, onChange, allLabel, clearLabel }: MultiSelectProps) {
  const active = value.length > 0;
  const summary = active
    ? value.length === 1
      ? (options.find((o) => o.value === value[0])?.label ?? value[0])
      : `${value.length}`
    : allLabel;
  const toggle = (v: string) => onChange(value.includes(v) ? value.filter((x) => x !== v) : [...value, v]);
  return (
    <Popover.Root>
      <Popover.Trigger
        className={cn(
          "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition-colors",
          active ? "border-primary bg-primary-soft text-primary" : "border-border bg-surface text-muted hover:text-ink",
        )}
      >
        <span>
          {label}
          <span className="sr-only">:</span>
        </span>
        <span className={cn("max-w-[9rem] truncate", active ? "font-semibold" : "text-slate-500")}>{summary}</span>
        <ChevronDown className="size-3.5" aria-hidden="true" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={6}
          className="z-50 w-56 rounded-[var(--radius-md)] border border-border bg-surface p-1.5 shadow-[var(--shadow-drawer)]"
        >
          <fieldset>
            <legend className="sr-only">{label}</legend>
            {options.map((o) => {
              const checked = value.includes(o.value);
              return (
                <label
                  key={o.value}
                  className="flex cursor-pointer items-center gap-2 rounded-[var(--radius-sm)] px-2 py-1.5 text-sm hover:bg-slate-50 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-primary"
                >
                  <input type="checkbox" className="sr-only" checked={checked} onChange={() => toggle(o.value)} />
                  <span
                    aria-hidden="true"
                    className={cn(
                      "flex size-4 items-center justify-center rounded border",
                      checked ? "border-primary bg-primary text-white" : "border-slate-300",
                    )}
                  >
                    {checked && <Check className="size-3" />}
                  </span>
                  <span lang={/[\u0B80-\u0BFF]/.test(o.label) ? "ta" : undefined}>{o.label}</span>
                </label>
              );
            })}
          </fieldset>
          {active && (
            <button
              type="button"
              className="mt-1 w-full rounded-[var(--radius-sm)] px-2 py-1.5 text-left text-xs text-primary hover:bg-primary-soft"
              onClick={() => onChange([])}
            >
              {clearLabel}
            </button>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
