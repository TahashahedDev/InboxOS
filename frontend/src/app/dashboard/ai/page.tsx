"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AccountProvider, useAccountContext } from "@/context/AccountContext";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { useAuth } from "@/hooks/useAuth";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { TopBar } from "@/components/dashboard/TopBar";
import { useSync } from "@/hooks/useSync";
import { ai as aiApi, emails as emailsApi } from "@/lib/api";
import type { AINLSearchResponse, AIStatusResponse, Email } from "@/types";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Loader2,
  MessageSquare,
  Search,
  Sparkles,
  Tag,
  XCircle,
  Zap,
} from "lucide-react";

// ─── Provider badge ───────────────────────────────────────────────────────────

function ProviderBadge({ status, loading }: { status: AIStatusResponse | null; loading: boolean }) {
  if (loading) {
    return (
      <span className="flex items-center gap-1.5 rounded-full border border-zinc-700 bg-zinc-900 px-3 py-1 text-xs text-zinc-500">
        <Loader2 className="h-3 w-3 animate-spin" /> Checking…
      </span>
    );
  }
  if (!status) return null;
  if (status.available) {
    return (
      <span className="flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-400">
        <CheckCircle2 className="h-3 w-3" />
        {status.provider} {status.model ? `· ${status.model}` : ""} · live
      </span>
    );
  }
  return (
    <span className="flex items-center gap-1.5 rounded-full border border-red-500/30 bg-red-500/10 px-3 py-1 text-xs text-red-400">
      <XCircle className="h-3 w-3" />
      {status.provider} · unavailable
    </span>
  );
}

// ─── AI activity log ──────────────────────────────────────────────────────────

interface ActivityEntry {
  id: string;
  icon: React.ReactNode;
  label: string;
  result: string;
  ts: Date;
}

// ─── NL Search ────────────────────────────────────────────────────────────────

const EXAMPLE_QUERIES = [
  "unread emails from my bank",
  "flight booking confirmations",
  "invoices I received this year",
  "starred emails about interviews",
];

function NLSearchPanel({
  available,
  onActivity,
}: {
  available: boolean;
  onActivity: (entry: ActivityEntry) => void;
}) {
  const [query, setQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);
  const [result, setResult] = useState<AINLSearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleSearch = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || isSearching) return;
    setIsSearching(true);
    setError(null);
    setResult(null);
    try {
      const res = await aiApi.nlSearch(trimmed);
      setResult(res);
      onActivity({
        id: Date.now().toString(),
        icon: <Search className="h-3.5 w-3.5 text-indigo-400" />,
        label: `Search: "${trimmed}"`,
        result: `${res.total} result${res.total !== 1 ? "s" : ""} · ${res.translated_query || "plain text"}`,
        ts: new Date(),
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Search failed");
    } finally {
      setIsSearching(false);
    }
  };

  return (
    <div className="rounded-xl border border-zinc-800/60 bg-zinc-900/30 p-5">
      <div className="mb-4 flex items-center gap-2">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/10 ring-1 ring-indigo-500/20">
          <Search className="h-4 w-4 text-indigo-400" />
        </div>
        <div>
          <p className="text-sm font-semibold text-zinc-200">Natural Language Search</p>
          <p className="text-xs text-zinc-500">Describe what you&apos;re looking for in plain English</p>
        </div>
      </div>

      <form
        onSubmit={(e) => { e.preventDefault(); handleSearch(query); }}
        className="flex gap-2"
      >
        <input
          ref={inputRef}
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={available ? "Try: 'unread emails from my bank'…" : "Connect Ollama to use AI search"}
          disabled={!available || isSearching}
          className="flex-1 rounded-lg border border-zinc-700/60 bg-zinc-900/60 px-3 py-2 text-sm text-zinc-200 placeholder-zinc-600 outline-none focus:border-indigo-500/50 focus:ring-1 focus:ring-indigo-500/30 disabled:cursor-not-allowed disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={!available || isSearching || !query.trim()}
          className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isSearching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ArrowRight className="h-3.5 w-3.5" />}
        </button>
      </form>

      {!result && !isSearching && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {EXAMPLE_QUERIES.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => { setQuery(q); handleSearch(q); }}
              disabled={!available}
              className="rounded-full border border-zinc-800 bg-zinc-900/60 px-2.5 py-1 text-[11px] text-zinc-500 transition-colors hover:border-zinc-700 hover:text-zinc-300 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {error && <p className="mt-3 text-xs text-red-400">{error}</p>}

      {result && (
        <motion.div
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          className="mt-4"
        >
          <div className="mb-2.5 flex items-center gap-2">
            <span className="text-xs text-zinc-500">
              Translated to{" "}
              <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-[11px] text-zinc-300">
                {result.translated_query || "(plain text search)"}
              </code>
            </span>
            <span className="text-xs text-zinc-600">· {result.total} result{result.total !== 1 ? "s" : ""}</span>
          </div>

          {result.emails.length === 0 ? (
            <p className="text-xs text-zinc-600">No emails matched this query.</p>
          ) : (
            <div className="flex flex-col gap-1.5">
              {result.emails.slice(0, 6).map((email) => (
                <div
                  key={email.id}
                  className="rounded-lg border border-zinc-800/60 bg-zinc-900/50 px-3 py-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className={`truncate text-xs font-medium ${email.is_read ? "text-zinc-400" : "text-zinc-100"}`}>
                      {email.subject || "(no subject)"}
                    </span>
                    {email.date && (
                      <span className="shrink-0 text-[10px] text-zinc-600">
                        {new Date(email.date).toLocaleDateString()}
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 text-[11px] text-zinc-500">
                    {email.sender_name || email.sender_email}
                  </p>
                </div>
              ))}
            </div>
          )}

          <button
            type="button"
            onClick={() => { setResult(null); setQuery(""); inputRef.current?.focus(); }}
            className="mt-2.5 text-[11px] text-zinc-600 underline hover:text-zinc-400 transition-colors"
          >
            Clear results
          </button>
        </motion.div>
      )}
    </div>
  );
}

// ─── Email demo panel ─────────────────────────────────────────────────────────

interface EmailAIResult {
  type: "summary" | "labels" | "draft";
  content: string | string[];
}

function EmailDemoCard({
  email,
  available,
  onActivity,
}: {
  email: Email;
  available: boolean;
  onActivity: (entry: ActivityEntry) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState<"summary" | "labels" | "draft" | null>(null);
  const [results, setResults] = useState<Record<string, EmailAIResult>>({});

  const run = useCallback(
    async (type: "summary" | "labels" | "draft") => {
      if (loading || results[type]) return;
      setLoading(type);
      try {
        let result: EmailAIResult;
        if (type === "summary") {
          const res = await aiApi.summarize(email.id);
          result = { type: "summary", content: res.summary };
          onActivity({
            id: Date.now().toString(),
            icon: <Sparkles className="h-3.5 w-3.5 text-violet-400" />,
            label: `Summarized: "${email.subject?.slice(0, 40) ?? "no subject"}"`,
            result: res.summary.slice(0, 80) + (res.summary.length > 80 ? "…" : ""),
            ts: new Date(),
          });
        } else if (type === "labels") {
          const res = await aiApi.suggestLabels(email.id);
          result = { type: "labels", content: res.labels };
          onActivity({
            id: Date.now().toString(),
            icon: <Tag className="h-3.5 w-3.5 text-emerald-400" />,
            label: `Labels for: "${email.subject?.slice(0, 40) ?? "no subject"}"`,
            result: res.labels.join(", "),
            ts: new Date(),
          });
        } else {
          const res = await aiApi.draftReply(email.id);
          result = { type: "draft", content: res.draft };
          onActivity({
            id: Date.now().toString(),
            icon: <MessageSquare className="h-3.5 w-3.5 text-amber-400" />,
            label: `Draft reply for: "${email.subject?.slice(0, 40) ?? "no subject"}"`,
            result: res.draft.slice(0, 80) + (res.draft.length > 80 ? "…" : ""),
            ts: new Date(),
          });
        }
        setResults((prev) => ({ ...prev, [type]: result }));
        setExpanded(true);
      } catch {
        // error shown inline
      } finally {
        setLoading(null);
      }
    },
    [email.id, email.subject, loading, results, onActivity],
  );

  const fromDisplay = email.sender_name || email.sender_email || "Unknown";

  return (
    <div className="rounded-xl border border-zinc-800/60 bg-zinc-900/20 transition-colors hover:border-zinc-700/60">
      <div className="flex items-start gap-3 p-4">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-zinc-700 to-zinc-800 text-xs font-bold text-zinc-300">
          {fromDisplay[0]?.toUpperCase() ?? "?"}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className={`truncate text-sm font-medium ${email.is_read ? "text-zinc-400" : "text-zinc-100"}`}>
                {email.subject || "(no subject)"}
              </p>
              <p className="mt-0.5 text-xs text-zinc-600">{fromDisplay}</p>
            </div>
            <button
              onClick={() => setExpanded((v) => !v)}
              className="shrink-0 rounded p-1 text-zinc-600 transition-colors hover:text-zinc-400"
            >
              {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {(["summary", "labels", "draft"] as const).map((type) => {
              const icons = {
                summary: <Sparkles className="h-3 w-3" />,
                labels: <Tag className="h-3 w-3" />,
                draft: <MessageSquare className="h-3 w-3" />,
              };
              const labels = { summary: "Summarize", labels: "Suggest Labels", draft: "Draft Reply" };
              const done = !!results[type];
              return (
                <button
                  key={type}
                  onClick={() => run(type)}
                  disabled={!available || !!loading || done}
                  className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11px] font-medium transition-all ${
                    done
                      ? "border border-emerald-500/20 bg-emerald-500/5 text-emerald-400"
                      : "border border-zinc-700/60 bg-zinc-800/40 text-zinc-400 hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-300 disabled:cursor-not-allowed disabled:opacity-40"
                  }`}
                >
                  {loading === type ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    icons[type]
                  )}
                  {labels[type]}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <AnimatePresence>
        {expanded && Object.keys(results).length > 0 && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            className="overflow-hidden"
          >
            <div className="flex flex-col gap-3 border-t border-zinc-800/60 px-4 pb-4 pt-3">
              {results.summary && (
                <div>
                  <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-violet-400">Summary</p>
                  <p className="text-xs leading-relaxed text-zinc-300">{results.summary.content as string}</p>
                </div>
              )}
              {results.labels && (
                <div>
                  <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-400">Suggested Labels</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(results.labels.content as string[]).map((label) => (
                      <span
                        key={label}
                        className="rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] text-emerald-300"
                      >
                        {label}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {results.draft && (
                <div>
                  <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-amber-400">Draft Reply</p>
                  <pre className="whitespace-pre-wrap rounded-lg border border-zinc-800/60 bg-zinc-900/60 p-3 text-[11px] leading-relaxed text-zinc-300">
                    {results.draft.content as string}
                  </pre>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

function AIPageContent() {
  const { user, gmailAccount, outlookAccount, accounts, isLoading, isAuthenticated, isDefinitelyUnauthenticated, logout } = useAuth();
  const { setAccounts } = useAccountContext();
  const accountsKey = accounts.map((a) => a.id).join(",");
  useEffect(() => {
    setAccounts(accounts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountsKey, setAccounts]);
  const router = useRouter();
  const { job, isRunning, startSync } = useSync({ hasHistoryId: !!gmailAccount?.gmail_history_id });
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [recentEmails, setRecentEmails] = useState<Email[]>([]);
  const [emailsLoading, setEmailsLoading] = useState(false);
  const [activity, setActivity] = useState<ActivityEntry[]>([]);

  const hasAccount = isAuthenticated && !!(gmailAccount ?? outlookAccount);
  const isAvailable = !!aiStatus?.available;

  useEffect(() => {
    if (isDefinitelyUnauthenticated) router.push("/");
  }, [isDefinitelyUnauthenticated, router]);

  useEffect(() => {
    aiApi
      .status()
      .then(setAiStatus)
      .catch(() => setAiStatus({ available: false, provider: "ollama", model: null }))
      .finally(() => setStatusLoading(false));
  }, []);

  useEffect(() => {
    if (!hasAccount) return;
    setEmailsLoading(true);
    emailsApi
      .list({ per_page: 5, inbox: true })
      .then((res) => setRecentEmails(res.emails))
      .catch(() => {})
      .finally(() => setEmailsLoading(false));
  }, [hasAccount]);

  const addActivity = useCallback((entry: ActivityEntry) => {
    setActivity((prev) => [entry, ...prev].slice(0, 10));
  }, []);

  const syncStatus = isRunning
    ? "syncing"
    : job?.status === "completed"
      ? "synced"
      : job?.status === "failed"
        ? "error"
        : "idle";

  if (isLoading)
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950">
        <Loader2 className="h-6 w-6 animate-spin text-indigo-400" />
      </div>
    );
  if (!isAuthenticated) return null;

  return (
    <div className="flex h-screen overflow-hidden bg-zinc-950">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <TopBar
          user={user}
          gmailAccount={gmailAccount}
          outlookAccount={outlookAccount}
          syncStatus={syncStatus}
          onLogout={logout}
          onSync={hasAccount && !isRunning ? startSync : undefined}
        />
        <main className="flex-1 overflow-y-auto px-6 py-8">
          <div className="mx-auto max-w-2xl">

            {/* Header */}
            <div className="mb-8 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500/20 to-violet-500/20 ring-1 ring-indigo-500/30">
                  <Sparkles className="h-5 w-5 text-indigo-400" />
                </div>
                <div>
                  <h1 className="text-xl font-bold text-white">AI Assistant</h1>
                  <p className="text-sm text-zinc-500">Powered by local LLM via Ollama</p>
                </div>
              </div>
              <ProviderBadge status={aiStatus} loading={statusLoading} />
            </div>

            {/* Setup instructions when unavailable */}
            {!statusLoading && !aiStatus?.available && (
              <div className="mb-6 rounded-xl border border-amber-500/20 bg-amber-500/5 p-4">
                <div className="mb-2 flex items-center gap-2">
                  <Zap className="h-4 w-4 text-amber-400" />
                  <p className="text-sm font-semibold text-amber-400">Ollama not detected</p>
                </div>
                <p className="mb-3 text-xs leading-relaxed text-zinc-400">
                  AI features require Ollama running locally. Install it and pull a model:
                </p>
                <pre className="overflow-x-auto rounded-lg bg-zinc-900 px-4 py-3 text-xs leading-relaxed text-zinc-300">
                  {`brew install ollama\nollama pull llama3.2\nollama serve`}
                </pre>
              </div>
            )}

            {/* Feature status row */}
            {!statusLoading && isAvailable && (
              <div className="mb-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  { icon: "✦", title: "Summarize", color: "violet" },
                  { icon: "🏷", title: "Label Suggest", color: "emerald" },
                  { icon: "✍️", title: "Draft Reply", color: "amber" },
                  { icon: "🔍", title: "NL Search", color: "indigo" },
                ].map((feat) => (
                  <div
                    key={feat.title}
                    className="flex items-center gap-2 rounded-xl border border-zinc-800/60 bg-zinc-900/30 px-3 py-2.5"
                  >
                    <span className="text-base">{feat.icon}</span>
                    <div>
                      <p className="text-xs font-medium text-zinc-300">{feat.title}</p>
                      <span className="text-[10px] font-semibold text-emerald-400">LIVE</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Gmail-only notice for Outlook accounts */}
            {isAuthenticated && !gmailAccount && (
              <div className="mb-6 rounded-xl border border-amber-500/20 bg-amber-500/5 p-4">
                <p className="text-sm font-semibold text-amber-400">Gmail account required</p>
                <p className="mt-1 text-xs text-zinc-400">
                  AI features are currently only available for Gmail accounts. Connect a Gmail account in Settings to use this feature.
                </p>
              </div>
            )}

            {/* NL Search */}
            <div className="mb-4">
              <NLSearchPanel available={isAvailable && !!gmailAccount} onActivity={addActivity} />
            </div>

            {/* Try AI on your emails */}
            <div className="mb-4 rounded-xl border border-zinc-800/60 bg-zinc-900/20 p-5">
              <div className="mb-4 flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-violet-500/10 ring-1 ring-violet-500/20">
                  <Sparkles className="h-4 w-4 text-violet-400" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-zinc-200">Try AI on Your Emails</p>
                  <p className="text-xs text-zinc-500">Summarize, label, or draft replies for real emails</p>
                </div>
              </div>

              {!hasAccount ? (
                <p className="text-xs text-zinc-600">Connect an email account to enable this feature.</p>
              ) : emailsLoading ? (
                <div className="flex items-center gap-2 py-4 text-xs text-zinc-600">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Loading your inbox…
                </div>
              ) : recentEmails.length === 0 ? (
                <p className="text-xs text-zinc-600">No emails found — sync your inbox first.</p>
              ) : (
                <div className="flex flex-col gap-2">
                  {recentEmails.map((email) => (
                    <EmailDemoCard
                      key={email.id}
                      email={email}
                      available={isAvailable && !!gmailAccount}
                      onActivity={addActivity}
                    />
                  ))}
                </div>
              )}
            </div>

            {/* Recent AI activity */}
            <AnimatePresence>
              {activity.length > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="mb-4 rounded-xl border border-zinc-800/60 bg-zinc-900/20 p-5"
                >
                  <div className="mb-3 flex items-center gap-2">
                    <Clock className="h-3.5 w-3.5 text-zinc-500" />
                    <p className="text-xs font-semibold text-zinc-400">Recent Activity</p>
                  </div>
                  <div className="flex flex-col gap-2">
                    {activity.map((entry) => (
                      <motion.div
                        key={entry.id}
                        initial={{ opacity: 0, x: -8 }}
                        animate={{ opacity: 1, x: 0 }}
                        className="flex items-start gap-2.5 rounded-lg border border-zinc-800/40 bg-zinc-900/40 px-3 py-2"
                      >
                        <div className="mt-0.5 shrink-0">{entry.icon}</div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs text-zinc-300">{entry.label}</p>
                          <p className="mt-0.5 truncate text-[11px] text-zinc-600">{entry.result}</p>
                        </div>
                        <span className="shrink-0 text-[10px] text-zinc-700">
                          {entry.ts.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </span>
                      </motion.div>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Model config */}
            {isAvailable && (
              <div className="rounded-xl border border-zinc-800/40 bg-zinc-900/20 p-4">
                <p className="mb-2 text-xs font-medium text-zinc-500">Active Configuration</p>
                <div className="flex flex-col gap-1 text-xs text-zinc-600">
                  <span>Provider: <span className="text-zinc-400">{aiStatus!.provider}</span></span>
                  {aiStatus!.model && (
                    <span>Model: <span className="text-zinc-400">{aiStatus!.model}</span></span>
                  )}
                  <span>Endpoint: <span className="text-zinc-400">http://localhost:11434</span></span>
                </div>
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}

export default function AIPage() {
  return (
    <AccountProvider>
      <AIPageContent />
    </AccountProvider>
  );
}
