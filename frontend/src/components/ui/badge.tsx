import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap [&_svg]:size-3.5",
  {
    variants: {
      tone: {
        positive: "bg-positive-bg text-positive-fg",
        neutral: "bg-neutral-bg text-neutral-fg",
        negative: "bg-negative-bg text-negative-fg",
        high: "bg-high-bg text-high-fg ring-1 ring-inset ring-red-200",
        medium: "bg-medium-bg text-medium-fg",
        low: "bg-slate-100 text-slate-600",
        demo: "bg-demo-bg text-demo-fg ring-1 ring-inset ring-violet-200",
        primary: "bg-primary-soft text-primary",
        outline: "border border-border text-muted",
      },
    },
    defaultVariants: { tone: "outline" },
  },
);

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
