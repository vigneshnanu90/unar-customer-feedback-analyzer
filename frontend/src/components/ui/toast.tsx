import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

interface ToastValue {
  notify: (message: string) => void;
}
const ToastContext = createContext<ToastValue>({ notify: () => undefined });

/** Minimal polite toast: announced through an aria-live region, auto-dismissed after 3 s. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<{ id: number; text: string }[]>([]);
  const notify = useCallback((text: string) => {
    const id = Date.now() + Math.random();
    setMessages((m) => [...m, { id, text }]);
    window.setTimeout(() => setMessages((m) => m.filter((x) => x.id !== id)), 3000);
  }, []);
  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div aria-live="polite" role="status" className="pointer-events-none fixed bottom-4 left-1/2 z-[60] flex -translate-x-1/2 flex-col gap-2">
        {messages.map((m) => (
          <div key={m.id} className="rounded-[var(--radius-md)] bg-ink px-4 py-2.5 text-sm text-white shadow-[var(--shadow-drawer)]">
            {m.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastValue {
  return useContext(ToastContext);
}
