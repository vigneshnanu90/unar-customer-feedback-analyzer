import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useLayoutEffect, useRef, type ReactNode } from "react";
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
  /**
   * Identifies the control that opened the sheet (matched against `data-focus-key` on that control). Used when the
   * original control was re-rendered or removed while the sheet was open, e.g. a resolved review leaving the inbox.
   */
  returnFocusKey?: string;
  /** Where focus goes when the opener no longer exists. Defaults to the page's main landmark. */
  fallbackFocus?: () => HTMLElement | null;
  children: ReactNode;
}

const isUsable = (el: Element | null | undefined): el is HTMLElement =>
  el instanceof HTMLElement && el.isConnected && !el.closest("[inert]") && (el.checkVisibility?.() ?? true);

function findByKey(key: string | undefined): HTMLElement | null {
  if (!key) return null;
  for (const el of document.querySelectorAll<HTMLElement>("[data-focus-key]")) {
    if (el.dataset.focusKey === key && isUsable(el)) return el;
  }
  return null;
}

/** Accessible side panel: focus trap, Esc to close, focus returns to the control that opened it (Radix Dialog). */
export function Sheet({
  open, onOpenChange, title, description, closeLabel, side = "right", className, returnFocusKey, fallbackFocus, children,
}: SheetProps) {
  const { reduced } = useMotionPrefs();
  const offset = side === "right" ? "100%" : "-100%";
  const contentRef = useRef<HTMLDivElement>(null);
  // The sheet is opened from table rows and cards rather than a Radix Trigger, so it records its opener itself.
  // A layout effect runs before Radix's FocusScope moves focus into the sheet (a passive effect), so
  // document.activeElement is still the control the user activated. Re-running under StrictMode is harmless.
  const opener = useRef<HTMLElement | null>(null);
  const openerKey = useRef<string | undefined>(undefined);
  const wasOpen = useRef(false);
  useLayoutEffect(() => {
    if (open && !wasOpen.current) {
      const active = document.activeElement;
      const inside = active instanceof Node && contentRef.current?.contains(active);
      opener.current = active instanceof HTMLElement && active !== document.body && !inside ? active : null;
    }
    if (open && returnFocusKey) openerKey.current = returnFocusKey;
    wasOpen.current = open;
  }, [open, returnFocusKey]);

  // Called by Radix once the sheet has unmounted (onCloseAutoFocus). Prefer the exact opener; if it was replaced or
  // removed while the sheet was open, use the control with the same key, then the caller's fallback, then <main>.
  const restoreFocus = () => {
    const exact = opener.current;
    const keyed = openerKey.current;
    // With a key, the opener must carry that key: a click on a table row's empty cell leaves focus wherever it was
    // before, which is not the control the user meant.
    const exactOk = isUsable(exact) && (!keyed || exact.dataset.focusKey === keyed);
    const target =
      (exactOk ? exact : null) ??
      findByKey(keyed) ??
      fallbackFocus?.() ??
      document.getElementById("main");
    opener.current = null;
    openerKey.current = undefined;
    target?.focus();
  };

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
                restoreFocus();
              }}
            >
              <motion.div
                ref={contentRef}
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
