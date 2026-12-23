import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import { drawerTransition, useMotionPrefs } from "@/creative/motion";
import { cn } from "@/lib/utils";

interface SheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  closeLabel: string;
  side?: "right" | "left";
  className?: string;
  children: ReactNode;
}

/** Accessible side panel: focus trap, Esc to close, focus returns to the trigger (Radix Dialog). */
export function Sheet({ open, onOpenChange, title, description, closeLabel, side = "right", className, children }: SheetProps) {
  const { reduced } = useMotionPrefs();
  const offset = side === "right" ? "100%" : "-100%";
  // Opened from table rows/cards (not a Radix Trigger), so remember the opener ourselves: while the sheet is
  // closed, track the last focused element; on close, return focus to it. Independent of Radix event timing
  // and of StrictMode's double mount.
  const returnTo = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (open) return;
    const track = (event: FocusEvent) => {
      if (event.target instanceof HTMLElement) returnTo.current = event.target;
    };
    document.addEventListener("focusin", track);
    return () => document.removeEventListener("focusin", track);
  }, [open]);
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <AnimatePresence>
        {open && (
          <Dialog.Portal forceMount>
            <Dialog.Overlay asChild forceMount>
              <motion.div
                className="fixed inset-0 z-40 bg-slate-900/30"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={drawerTransition(reduced)}
              />
            </Dialog.Overlay>
            <Dialog.Content
              asChild
              forceMount
              onCloseAutoFocus={(e) => {
                e.preventDefault();
                const opener = returnTo.current;
                if (!opener?.isConnected) return;
                opener.focus();
                // A re-render right after closing (e.g. the list refreshing a resolved review) can drop focus
                // to <body>; restore it once on the next frame.
                requestAnimationFrame(() => {
                  if (document.activeElement === document.body && opener.isConnected) opener.focus();
                });
              }}
            >
              <motion.div
                className={cn(
                  "fixed top-0 z-50 flex h-full w-full max-w-[560px] flex-col bg-surface shadow-[var(--shadow-drawer)] focus:outline-none",
                  side === "right" ? "right-0" : "left-0",
                  className,
                )}
                initial={reduced ? { opacity: 1 } : { x: offset }}
                animate={reduced ? { opacity: 1 } : { x: 0 }}
                exit={reduced ? { opacity: 0 } : { x: offset }}
                transition={drawerTransition(reduced)}
              >
                <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
                  <div className="min-w-0">
                    <Dialog.Title className="text-base font-semibold text-ink">{title}</Dialog.Title>
                    {description ? (
                      <Dialog.Description className="mt-0.5 text-xs text-muted">{description}</Dialog.Description>
                    ) : (
                      <Dialog.Description className="sr-only">{title}</Dialog.Description>
                    )}
                  </div>
                  <Dialog.Close
                    className="rounded-[var(--radius-sm)] p-1.5 text-muted hover:bg-slate-100 hover:text-ink"
                    aria-label={closeLabel}
                  >
                    <X className="size-5" aria-hidden="true" />
                  </Dialog.Close>
                </div>
                <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
              </motion.div>
            </Dialog.Content>
          </Dialog.Portal>
        )}
      </AnimatePresence>
    </Dialog.Root>
  );
}
