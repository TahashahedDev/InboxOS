"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { useEmails } from "@/hooks/useEmails";
import { useSync } from "@/hooks/useSync";
import { useDashboardStats } from "@/hooks/useDashboardStats";
import { useToast } from "@/components/ui/toast";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { TopBar } from "@/components/dashboard/TopBar";
import { StatCard } from "@/components/dashboard/StatCard";
import { EmailTable } from "@/components/dashboard/EmailTable";
import { SyncProgress } from "@/components/dashboard/SyncProgress";
import { ComposeWindow } from "@/components/dashboard/ComposeWindow";
import { CommandPalette } from "@/components/ui/CommandPalette";
import { Button } from "@/components/ui/button";
import { GoogleIcon } from "@/components/ui/google-icon";
import { MicrosoftIcon } from "@/components/ui/microsoft-icon";
import { useOAuthConnect } from "@/hooks/useOAuthConnect";
import { auth } from "@/lib/api";
import {
  Briefcase,
  DollarSign,
  Inbox,
  Loader2,
  Mail,
  MailOpen,
  Megaphone,
  MessageCircle,
  Newspaper,
  Plane,
  ShieldAlert,
  Star,
} from "lucide-react";
import { invalidateAll } from "@/lib/syncEvents";
import type { SyncJob } from "@/types";

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  if (hour < 22) return "Good evening";
  return "Good night";
}

function LoadingScreen() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-zinc-950">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600">
        <Loader2 className="h-6 w-6 animate-spin text-white" />
      </div>
      <p className="text-sm text-zinc-500">Loading your inbox…</p>
    </div>
  );
}

function ConnectAccountBanner() {
  const { connect: connectGmail, isLoading: gmailLoading, error: gmailError } = useOAuthConnect();
  const [outlookLoading, setOutlookLoading] = useState(false);
  const [outlookError, setOutlookError] = useState<string | null>(null);

  const connectOutlook = useCallback(async () => {
    setOutlookLoading(true);
    setOutlookError(null);
    try {
      const { url } = await auth.getOutlookAuthUrl();
      window.location.href = url;
    } catch {
      setOutlookLoading(false);
      setOutlookError("Failed to start Microsoft sign-in. Please try again.");
    }
  }, []);

  const error = gmailError ?? outlookError;

  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-6 px-6 py-20">
      <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900">
        <Inbox className="h-8 w-8 text-zinc-600" />
      </div>
      <div className="text-center">
        <h2 className="text-lg font-semibold text-white">Connect your email</h2>
        <p className="mt-2 max-w-sm text-sm text-zinc-500">
          Connect Gmail or Outlook to start organizing your inbox automatically with AI.
        </p>
      </div>
      <div className="flex w-full max-w-xs flex-col gap-3">
        <Button variant="gradient" size="lg" onClick={connectGmail} disabled={gmailLoading || outlookLoading} className="w-full gap-2">
          {gmailLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <GoogleIcon className="h-4 w-4" />}
          Continue with Google
        </Button>
        <Button variant="outline" size="lg" onClick={connectOutlook} disabled={gmailLoading || outlookLoading} className="w-full gap-2">
          {outlookLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <MicrosoftIcon size={16} />}
          Continue with Microsoft
        </Button>
      </div>
      {error && (
        <p className="rounded-xl border border-red-500/20 bg-red-500/10 px-4 py-2 text-sm text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}

import type { FilterOption } from "@/components/dashboard/EmailTable";
import { AccountProvider, useAccountContext } from "@/context/AccountContext";
type ActiveFilter = FilterOption;

function DashboardContent() {
  const { user, gmailAccount, outlookAccount, accounts, isLoading, isAuthenticated, isDefinitelyUnauthenticated, logout } = useAuth();
  const { selectedAccountId, selectedAccount, setAccounts } = useAccountContext();

  // Sync accounts list into context so TopBar switcher has them.
  // Use a primitive key to avoid infinite loops — accounts is a new array reference each render.
  const accountsKey = accounts.map((a) => a.id).join(",");
  useEffect(() => {
    setAccounts(accounts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountsKey, setAccounts]);
  const router = useRouter();
  const { info: showInfo } = useToast();

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>("All");
  const [activeCategory, setActiveCategory] = useState<"jobs" | "finance" | "travel" | "newsletters" | undefined>(undefined);
  const [sort, setSort] = useState<"newest" | "oldest">("newest");
  const [composeOpen, setComposeOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const emailTableRef = useRef<HTMLDivElement>(null);

  const hasAccount = isAuthenticated && !!(gmailAccount ?? outlookAccount);

  const handleSyncComplete = useCallback(
    (job: SyncJob) => {
      if (job.status === "completed") {
        invalidateAll();
        if (job.sync_type === "incremental" && job.processed_messages > 0) {
          showInfo(
            `Inbox updated — ${job.processed_messages} change${job.processed_messages !== 1 ? "s" : ""}`,
          );
        }
      }
    },
    [showInfo],
  );

  const { job: gmailJob, isRunning: gmailRunning, startSync: startGmailSync, error: gmailSyncError } = useSync({
    hasHistoryId: !!gmailAccount?.gmail_history_id,
    provider: "gmail",
    enabled: !!gmailAccount,
    onComplete: handleSyncComplete,
  });
  const { job: outlookJob, isRunning: outlookRunning, startSync: startOutlookSync } = useSync({
    hasHistoryId: !!outlookAccount,
    provider: "outlook",
    enabled: !!outlookAccount,
    onComplete: handleSyncComplete,
  });

  const isRunning = gmailRunning || outlookRunning;
  const job = gmailJob ?? outlookJob;
  const syncError = gmailSyncError;
  const startSync = useCallback(async (forceFullSync?: boolean) => {
    const provider = selectedAccount?.provider;
    const tasks: Promise<void>[] = [];
    if ((!provider || provider === "gmail") && gmailAccount) tasks.push(startGmailSync(forceFullSync));
    if ((!provider || provider === "outlook") && outlookAccount) tasks.push(startOutlookSync(forceFullSync));
    await Promise.all(tasks);
  }, [selectedAccount, gmailAccount, outlookAccount, startGmailSync, startOutlookSync]);

  const { stats, refetch: refetchStats } = useDashboardStats(hasAccount, selectedAccountId ?? undefined);

  const {
    emails,
    total,
    pages,
    isLoading: emailsLoading,
    refetch,
  } = useEmails({
    page,
    per_page: 100,
    search: debouncedSearch || undefined,
    unread: activeFilter === "Unread",
    starred: activeFilter === "Starred",
    inbox: activeFilter === "Inbox",
    category: activeCategory,
    sort,
    account_id: selectedAccountId ?? undefined,
    enabled: hasAccount,
  });

  // Debounce search
  useEffect(() => {
    const id = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(id);
  }, [search]);

  useEffect(() => {
    if (isDefinitelyUnauthenticated) {
      router.push("/");
    }
  }, [isDefinitelyUnauthenticated, router]);

  // Global keyboard shortcuts
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;

      // ⌘K / Ctrl+K → command palette
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setPaletteOpen(true);
        return;
      }
      // C → compose
      if (e.key === "c" || e.key === "C") {
        setComposeOpen(true);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const handleFilterChange = useCallback((f: ActiveFilter) => {
    setActiveFilter(f);
    setActiveCategory(undefined);
    setPage(1);
  }, []);

  const handleSortChange = useCallback((s: "newest" | "oldest") => {
    setSort(s);
    setPage(1);
  }, []);

  // Combined refresh — keeps stats and email list in sync after actions
  const handleRefresh = useCallback(() => {
    refetch();
    refetchStats();
  }, [refetch, refetchStats]);

  const scrollToTable = useCallback(() => {
    emailTableRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  const applyStatFilter = useCallback((filter: ActiveFilter) => {
    setActiveFilter(filter);
    setActiveCategory(undefined);
    setSearch("");
    setDebouncedSearch("");
    setPage(1);
    scrollToTable();
  }, [scrollToTable]);

  const applyCategoryFilter = useCallback((cat: "jobs" | "finance" | "travel" | "newsletters") => {
    setActiveCategory(cat);
    setActiveFilter("All");
    setSearch("");
    setDebouncedSearch("");
    setPage(1);
    scrollToTable();
  }, [scrollToTable]);

  const syncStatus = isRunning
    ? "syncing"
    : job?.status === "completed"
      ? "synced"
      : job?.status === "failed"
        ? "error"
        : "idle";

  if (isLoading) return <LoadingScreen />;
  if (!isAuthenticated) return null;

  const statCards = [
    {
      title: "Total Emails",
      value: stats?.total ?? 0,
      icon: Mail,
      gradient: "from-indigo-500 to-violet-500",
      iconBg: "bg-gradient-to-br from-indigo-500 to-violet-600",
      onClick: () => applyStatFilter("All"),
    },
    {
      title: "Unread",
      value: stats?.unread ?? 0,
      icon: MailOpen,
      gradient: "from-red-500 to-rose-500",
      iconBg: "bg-gradient-to-br from-red-500 to-rose-600",
      onClick: () => applyStatFilter("Unread"),
    },
    {
      title: "Starred",
      value: stats?.starred ?? 0,
      icon: Star,
      gradient: "from-amber-500 to-orange-500",
      iconBg: "bg-gradient-to-br from-amber-500 to-orange-600",
      onClick: () => applyStatFilter("Starred"),
    },
    {
      title: "Inbox",
      value: stats?.inbox ?? 0,
      icon: Inbox,
      gradient: "from-violet-500 to-purple-500",
      iconBg: "bg-gradient-to-br from-violet-500 to-purple-600",
      onClick: () => applyStatFilter("Inbox"),
    },
    {
      title: "Promotions",
      value: stats?.promotions ?? 0,
      icon: Megaphone,
      gradient: "from-pink-500 to-rose-500",
      iconBg: "bg-gradient-to-br from-pink-500 to-rose-600",
      onClick: () => { setSearch("label:CATEGORY_PROMOTIONS"); setDebouncedSearch("label:CATEGORY_PROMOTIONS"); setActiveCategory(undefined); setActiveFilter("All"); setPage(1); scrollToTable(); },
    },
    {
      title: "Social",
      value: stats?.social ?? 0,
      icon: MessageCircle,
      gradient: "from-emerald-500 to-teal-500",
      iconBg: "bg-gradient-to-br from-emerald-500 to-teal-600",
      onClick: () => { setSearch("label:CATEGORY_SOCIAL"); setDebouncedSearch("label:CATEGORY_SOCIAL"); setActiveCategory(undefined); setActiveFilter("All"); setPage(1); scrollToTable(); },
    },
    {
      title: "Spam",
      value: stats?.spam ?? 0,
      icon: ShieldAlert,
      gradient: "from-red-600 to-red-700",
      iconBg: "bg-gradient-to-br from-red-600 to-red-700",
      onClick: () => { setSearch("label:SPAM"); setDebouncedSearch("label:SPAM"); setActiveCategory(undefined); setActiveFilter("All"); setPage(1); scrollToTable(); },
    },
  ];

  const smartCards = [
    {
      title: "Jobs",
      value: stats?.jobs ?? 0,
      icon: Briefcase,
      gradient: "from-blue-500 to-cyan-500",
      iconBg: "bg-gradient-to-br from-blue-500 to-cyan-600",
      onClick: () => applyCategoryFilter("jobs"),
    },
    {
      title: "Finance",
      value: stats?.finance ?? 0,
      icon: DollarSign,
      gradient: "from-green-500 to-emerald-500",
      iconBg: "bg-gradient-to-br from-green-500 to-emerald-600",
      onClick: () => applyCategoryFilter("finance"),
    },
    {
      title: "Travel",
      value: stats?.travel ?? 0,
      icon: Plane,
      gradient: "from-sky-500 to-blue-500",
      iconBg: "bg-gradient-to-br from-sky-500 to-blue-600",
      onClick: () => applyCategoryFilter("travel"),
    },
    {
      title: "Newsletters",
      value: stats?.newsletters ?? 0,
      icon: Newspaper,
      gradient: "from-orange-500 to-amber-500",
      iconBg: "bg-gradient-to-br from-orange-500 to-amber-600",
      onClick: () => applyCategoryFilter("newsletters"),
    },
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-zinc-950">
      <Sidebar />

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSync={hasAccount && !isRunning ? startSync : undefined}
        onCompose={() => setComposeOpen(true)}
      />

      <ComposeWindow
        open={composeOpen}
        onClose={() => setComposeOpen(false)}
        onSent={() => {
          refetch();
          refetchStats();
          if (hasAccount && !isRunning) startSync();
        }}
      />

      <div className="flex flex-1 flex-col overflow-hidden">
        <TopBar
          user={user}
          gmailAccount={gmailAccount}
          outlookAccount={outlookAccount}
          syncStatus={syncStatus}
          onLogout={logout}
          onSync={hasAccount && !isRunning ? startSync : undefined}
          onOpenPalette={() => setPaletteOpen(true)}
          onCompose={() => setComposeOpen(true)}
        />

        {!hasAccount ? (
          <ConnectAccountBanner />
        ) : (
          <main className="flex-1 overflow-y-auto px-4 py-4 md:px-6 md:py-5">
            <div className="mb-6 flex items-center justify-between">
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-white">
                  {user?.display_name
                    ? `${getGreeting()}, ${user.display_name.split(" ")[0]}.`
                    : "Dashboard"}
                </h1>
                <p className="mt-0.5 text-sm font-medium text-zinc-500">
                  {selectedAccount
                    ? `Monitoring ${selectedAccount.email}`
                    : accounts.length > 1
                      ? `All Accounts (${accounts.length})`
                      : `Monitoring ${(gmailAccount ?? outlookAccount)?.email ?? ""}`}
                </p>
              </div>
            </div>

            {(job || (stats !== null && stats.total === 0)) && (
              <div className="mb-5">
                <SyncProgress
                  job={job}
                  isRunning={isRunning}
                  onStartSync={startSync}
                  error={syncError}
                />
              </div>
            )}

            <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7">
              {statCards.map((card, i) => (
                <StatCard key={card.title} {...card} delay={i * 0.05} />
              ))}
            </div>

            <div className="mb-6">
              <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-600">
                Smart Categories
              </p>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {smartCards.map((card, i) => (
                  <StatCard key={card.title} {...card} delay={0.35 + i * 0.05} />
                ))}
              </div>
            </div>

            <div ref={emailTableRef}>
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-semibold text-zinc-300">
                    {activeCategory
                      ? `${activeCategory.charAt(0).toUpperCase() + activeCategory.slice(1)} Emails`
                      : "Recent Emails"}
                  </h2>
                  {(activeCategory || activeFilter !== "All") && (
                    <button
                      onClick={() => { setActiveCategory(undefined); setActiveFilter("All"); setSearch(""); setDebouncedSearch(""); setPage(1); }}
                      className="flex items-center gap-1 rounded-full bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-400 hover:bg-zinc-700 hover:text-zinc-200"
                    >
                      Clear filter ×
                    </button>
                  )}
                </div>
                <button
                  onClick={() => setComposeOpen(true)}
                  className="flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-400"
                >
                  <Mail className="h-3.5 w-3.5" />
                  Compose
                </button>
              </div>
              <EmailTable
                emails={emails}
                total={total}
                page={page}
                pages={pages}
                onPageChange={setPage}
                onSearchChange={(s) => { setSearch(s); setActiveCategory(undefined); }}
                onFilterChange={handleFilterChange}
                activeFilter={activeFilter}
                sort={sort}
                onSortChange={handleSortChange}
                isLoading={emailsLoading}
                onRefresh={handleRefresh}
              />
            </div>
          </main>
        )}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <AccountProvider>
      <DashboardContent />
    </AccountProvider>
  );
}
