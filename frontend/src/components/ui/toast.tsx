"use client";

import { createContext, useCallback, useContext, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, CheckCircle2, Info, Loader2, X } from "lucide-react";
import { cn } from "@/lib/utils";

export type ToastVariant = "success" | "error" | "info" | "loading";

export interface Toast {
  id: string;
  message: string;
  description?: string;
  variant: ToastVariant;
  duration?: number;
  action?: { label: string; onClick: () => void };
}

interface ToastContextValue {
  toasts: Toast[];
  toast: (opts: Omit<Toast, "id">) => string;
  success: (message: string, opts?: Partial<Toast>) => string;
  error: (message: string, opts?: Partial<Toast>) => string;
  info: (message: string, opts?: Partial<Toast>) => string;
  loading: (message: string, opts?: Partial<Toast>) => string;
  dismiss: (id: string) => void;
  update: (id: string, opts: Partial<Omit<Toast, "id">>) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

let _counter = 0;
function nextId() {
  return `toast-${++_counter}`;
}

const ICONS: Record<ToastVariant, React.FC<{ className?: string }>> = {
  success: CheckCircle2,
  error: AlertCircle,
  info: Info,
  loading: Loader2,
};

const COLORS: Record<ToastVariant, string> = {
  success: "text-emerald-400",
  error: "text-red-400",
  info: "text-indigo-400",
  loading: "text-zinc-400",
};

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: string) => void }) {
  const Icon = ICONS[toast.variant];
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 16, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 8, scale: 0.96 }}
      transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
      className="flex w-[360px] items-start gap-3 rounded-xl border border-zinc-800 bg-zinc-900/95 px-4 py-3 shadow-2xl shadow-black/40 backdrop-blur-sm"
    >
      <Icon
        className={cn(
          "mt-0.5 h-4 w-4 shrink-0",
          COLORS[toast.variant],
          toast.variant === "loading" && "animate-spin",
        )}
      />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-zinc-100">{toast.message}</p>
        {toast.description && (
          <p className="mt-0.5 text-xs text-zinc-500">{toast.description}</p>
        )}
        {toast.action && (
          <button
            onClick={() => {
              toast.action!.onClick();
              onDismiss(toast.id);
            }}
            className="mt-1.5 text-xs font-medium text-indigo-400 hover:text-indigo-300"
          >
            {toast.action.label}
          </button>
        )}
      </div>
      <button
        onClick={() => onDismiss(toast.id)}
        className="shrink-0 rounded p-0.5 text-zinc-600 transition-colors hover:text-zinc-400"
        aria-label="Dismiss"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </motion.div>
  );
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
    const timer = timers.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timers.current.delete(id);
    }
  }, []);

  const toast = useCallback(
    (opts: Omit<Toast, "id">): string => {
      const id = nextId();
      const duration = opts.duration ?? (opts.variant === "loading" ? Infinity : 4000);
      setToasts((prev) => [...prev.slice(-4), { ...opts, id }]);
      if (duration !== Infinity) {
        const timer = setTimeout(() => dismiss(id), duration);
        timers.current.set(id, timer);
      }
      return id;
    },
    [dismiss],
  );

  const update = useCallback((id: string, opts: Partial<Omit<Toast, "id">>) => {
    setToasts((prev) => prev.map((t) => (t.id === id ? { ...t, ...opts } : t)));
    // Reset timer if duration changes
    if (opts.duration !== undefined && opts.duration !== Infinity) {
      const existing = timers.current.get(id);
      if (existing) clearTimeout(existing);
      const timer = setTimeout(() => dismiss(id), opts.duration);
      timers.current.set(id, timer);
    }
  }, [dismiss]);

  const value: ToastContextValue = {
    toasts,
    toast,
    dismiss,
    update,
    success: (message, opts = {}) => toast({ ...opts, message, variant: "success" }),
    error: (message, opts = {}) => toast({ ...opts, message, variant: "error" }),
    info: (message, opts = {}) => toast({ ...opts, message, variant: "info" }),
    loading: (message, opts = {}) =>
      toast({ ...opts, message, variant: "loading", duration: Infinity }),
  };

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-6 right-6 z-[100] flex flex-col gap-2">
        <AnimatePresence mode="popLayout">
          {toasts.map((t) => (
            <ToastItem key={t.id} toast={t} onDismiss={dismiss} />
          ))}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}
