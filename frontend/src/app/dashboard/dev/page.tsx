"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { health, ai as aiApi, sync as syncApi, emails as emailsApi } from "@/lib/api";
import {
  Activity,
  CheckCircle2,
  Database,
  Loader2,
  RefreshCw,
  Server,
  Sparkles,
  XCircle,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface CheckResult {
  label: string;
  status: "ok" | "error" | "loading";
  detail: string;
  latencyMs?: number;
}

async function runCheck(
  label: string,
  fn: () => Promise<string>,
): Promise<CheckResult> {
  const start = Date.now();
  try {
    const detail = await fn();
    return { label, status: "ok", detail, latencyMs: Date.now() - start };
  } catch (err) {
    return {
      label,
      status: "error",
      detail: err instanceof Error ? err.message : "Unknown error",
      latencyMs: Date.now() - start,
    };
  }
}

function StatusIcon({ status }: { status: CheckResult["status"] }) {
  if (status === "loading") return <Loader2 className="h-4 w-4 animate-spin text-zinc-500" />;
  if (status === "ok") return <CheckCircle2 className="h-4 w-4 text-emerald-400" />;
  return <XCircle className="h-4 w-4 text-red-400" />;
}

function CheckRow({ check }: { check: CheckResult }) {
  return (
    <div className="flex items-start justify-between gap-4 py-3">
      <div className="flex items-start gap-3">
        <StatusIcon status={check.status} />
        <div>
          <p className="text-sm font-medium text-zinc-200">{check.label}</p>
          <p className={cn("text-xs", check.status === "error" ? "text-red-400" : "text-zinc-500")}>
            {check.detail}
          </p>
        </div>
      </div>
      {check.latencyMs !== undefined && (
        <span className="shrink-0 text-xs tabular-nums text-zinc-600">
          {check.latencyMs}ms
        </span>
      )}
    </div>
  );
}

export default function DevPage() {
  const { isLoading, isAuthenticated, isDefinitelyUnauthenticated } = useAuth();
  const router = useRouter();
  const [checks, setChecks] = useState<CheckResult[]>([]);
  const [running, setRunning] = useState(false);
  const [lastRun, setLastRun] = useState<Date | null>(null);

  useEffect(() => {
    if (process.env.NODE_ENV !== "development") {
      router.replace("/dashboard");
      return;
    }
    if (isDefinitelyUnauthenticated) router.push("/");
  }, [isDefinitelyUnauthenticated, router]);

  const runAll = useCallback(async () => {
    setRunning(true);
    const loading: CheckResult[] = [
      { label: "API health", status: "loading", detail: "Checking…" },
      { label: "Database", status: "loading", detail: "Checking…" },
      { label: "Email stats", status: "loading", detail: "Checking…" },
      { label: "Sync status", status: "loading", detail: "Checking…" },
      { label: "AI provider", status: "loading", detail: "Checking…" },
    ];
    setChecks(loading);

    const results = await Promise.all([
      runCheck("API health", async () => {
        const res = await health.check();
        return `Status: ${res.status}`;
      }),
      runCheck("Database", async () => {
        const res = await health.ready();
        const db = res.checks?.database ?? "unknown";
        return `Database: ${db}`;
      }),
      runCheck("Email stats", async () => {
        const stats = await emailsApi.stats();
        return `${stats.total.toLocaleString()} emails, ${stats.unread.toLocaleString()} unread`;
      }),
      runCheck("Sync status", async () => {
        const res = await syncApi.status();
        if (!res.job) return "No recent sync job";
        return `${res.job.status} — ${res.job.processed_messages} messages (${res.job.sync_type})`;
      }),
      runCheck("AI provider", async () => {
        const ai = await aiApi.status();
        return ai.available
          ? `${ai.provider} · ${ai.model ?? "unknown model"} · available`
          : `${ai.provider} · unavailable`;
      }),
    ]);

    setChecks(results);
    setLastRun(new Date());
    setRunning(false);
  }, []);

  useEffect(() => {
    runAll();
  }, [runAll]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950">
        <Loader2 className="h-6 w-6 animate-spin text-indigo-400" />
      </div>
    );
  }
  if (!isAuthenticated) return null;

  const allOk = checks.length > 0 && checks.every((c) => c.status === "ok");
  const anyError = checks.some((c) => c.status === "error");

  return (
    <div className="flex h-screen overflow-hidden bg-zinc-950">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <div className="flex h-14 shrink-0 items-center justify-between border-b border-zinc-800 px-5">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-indigo-400" />
            <span className="text-sm font-semibold text-zinc-200">Developer Diagnostics</span>
            <span className="rounded-full border border-zinc-700 bg-zinc-800 px-2 py-0.5 text-[10px] font-medium text-zinc-500">
              Internal
            </span>
          </div>
          <button
            onClick={runAll}
            disabled={running}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-400 transition-colors hover:border-zinc-700 hover:text-zinc-200 disabled:opacity-50"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", running && "animate-spin")} />
            {running ? "Running…" : "Run checks"}
          </button>
        </div>

        <main className="flex-1 overflow-y-auto px-6 py-6">
          <div className="mx-auto max-w-xl">
            {/* Overall status */}
            <div
              className={cn(
                "mb-5 flex items-center gap-3 rounded-xl border p-4",
                allOk
                  ? "border-emerald-500/20 bg-emerald-500/5"
                  : anyError
                    ? "border-red-500/20 bg-red-500/5"
                    : "border-zinc-800 bg-zinc-900/30",
              )}
            >
              {running ? (
                <Loader2 className="h-5 w-5 animate-spin text-zinc-500" />
              ) : allOk ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-400" />
              ) : anyError ? (
                <XCircle className="h-5 w-5 text-red-400" />
              ) : (
                <Activity className="h-5 w-5 text-zinc-500" />
              )}
              <div>
                <p className="text-sm font-medium text-zinc-200">
                  {running
                    ? "Running diagnostics…"
                    : allOk
                      ? "All systems operational"
                      : anyError
                        ? "Some checks failed"
                        : "Waiting"}
                </p>
                {lastRun && !running && (
                  <p className="text-xs text-zinc-600">
                    Last checked {lastRun.toLocaleTimeString()}
                  </p>
                )}
              </div>
            </div>

            {/* Checks */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/30">
              <div className="flex items-center gap-2 border-b border-zinc-800 px-4 py-2.5">
                <Server className="h-3.5 w-3.5 text-zinc-600" />
                <span className="text-xs font-medium uppercase tracking-wider text-zinc-600">
                  Services
                </span>
              </div>
              <div className="divide-y divide-zinc-800/60 px-4">
                {checks.map((check) => (
                  <CheckRow key={check.label} check={check} />
                ))}
              </div>
            </div>

            {/* Environment */}
            <div className="mt-4 rounded-xl border border-zinc-800 bg-zinc-900/30">
              <div className="flex items-center gap-2 border-b border-zinc-800 px-4 py-2.5">
                <Database className="h-3.5 w-3.5 text-zinc-600" />
                <span className="text-xs font-medium uppercase tracking-wider text-zinc-600">
                  Environment
                </span>
              </div>
              <div className="divide-y divide-zinc-800/60 px-4">
                {[
                  ["API base", "/api/v1"],
                  ["Environment", process.env.NODE_ENV ?? "unknown"],
                  ["Next.js", "15.1.0"],
                ].map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between py-3">
                    <span className="text-sm text-zinc-500">{k}</span>
                    <span className="font-mono text-xs text-zinc-300">{v}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Shortcuts reference */}
            <div className="mt-4 rounded-xl border border-zinc-800 bg-zinc-900/30">
              <div className="flex items-center gap-2 border-b border-zinc-800 px-4 py-2.5">
                <Sparkles className="h-3.5 w-3.5 text-zinc-600" />
                <span className="text-xs font-medium uppercase tracking-wider text-zinc-600">
                  Keyboard shortcuts
                </span>
              </div>
              <div className="divide-y divide-zinc-800/60 px-4">
                {[
                  ["⌘K / Ctrl+K", "Open command palette"],
                  ["C", "Compose new email"],
                  ["E", "Archive (in email viewer)"],
                  ["#", "Trash (in email viewer)"],
                  ["S", "Star/unstar (in email viewer)"],
                  ["R / U", "Mark read / unread (in email viewer)"],
                  ["Esc", "Close email viewer"],
                ].map(([key, desc]) => (
                  <div key={key} className="flex items-center justify-between py-3">
                    <span className="text-sm text-zinc-500">{desc}</span>
                    <kbd className="rounded border border-zinc-700 bg-zinc-800 px-2 py-0.5 font-mono text-xs text-zinc-400">
                      {key}
                    </kbd>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
