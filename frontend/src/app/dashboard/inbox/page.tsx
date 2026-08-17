"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { useEmails } from "@/hooks/useEmails";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { TopBar } from "@/components/dashboard/TopBar";
import { EmailTable, type FilterOption } from "@/components/dashboard/EmailTable";
import { ComposeWindow } from "@/components/dashboard/ComposeWindow";
import { CommandPalette } from "@/components/ui/CommandPalette";
import { useSync } from "@/hooks/useSync";
import { Loader2 } from "lucide-react";
import { invalidateAll } from "@/lib/syncEvents";
import type { SyncJob } from "@/types";
import { AccountProvider, useAccountContext } from "@/context/AccountContext";

const INBOX_FILTERS = ["All", "Unread", "Starred", "Important"] as const satisfies readonly FilterOption[];

function InboxContent() {
  const { user, gmailAccount, outlookAccount, accounts, isLoading, isAuthenticated, isDefinitelyUnauthenticated, logout } = useAuth();
  const { selectedAccountId, selectedAccount, setAccounts } = useAccountContext();
  const router = useRouter();

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<FilterOption>("All");
  const [sort, setSort] = useState<"newest" | "oldest">("newest");
  const [composeOpen, setComposeOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  // Sync accounts list into context so TopBar switcher has them.
  // Use a primitive key to avoid infinite loops — accounts is a new array reference each render.
  const accountsKey = accounts.map((a) => a.id).join(",");
  useEffect(() => {
    setAccounts(accounts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountsKey, setAccounts]);

  const hasAccount = isAuthenticated && !!(gmailAccount ?? outlookAccount);

  const handleSyncComplete = useCallback((job: SyncJob) => {
    if (job.status === "completed") invalidateAll();
  }, []);

  const { job: gmailJob, isRunning: gmailRunning, startSync: startGmailSync } = useSync({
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
  const startSync = useCallback(async (forceFullSync?: boolean) => {
    const provider = selectedAccount?.provider;
    const tasks: Promise<void>[] = [];
    if ((!provider || provider === "gmail") && gmailAccount) tasks.push(startGmailSync(forceFullSync));
    if ((!provider || provider === "outlook") && outlookAccount) tasks.push(startOutlookSync(forceFullSync));
    await Promise.all(tasks);
  }, [selectedAccount, gmailAccount, outlookAccount, startGmailSync, startOutlookSync]);

  const { emails, total, pages, isLoading: emailsLoading, error: emailsError, refetch } = useEmails({
    page,
    per_page: 100,
    search: debouncedSearch || undefined,
    inbox: true,
    unread: activeFilter === "Unread",
    starred: activeFilter === "Starred",
    important: activeFilter === "Important",
    sort,
    account_id: selectedAccountId ?? undefined,
    enabled: hasAccount,
  });

  const handleFilterChange = useCallback((f: FilterOption) => {
    setActiveFilter(f);
    setPage(1);
  }, []);

  useEffect(() => {
    const id = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(id);
  }, [search]);

  useEffect(() => {
    if (isDefinitelyUnauthenticated) router.push("/");
  }, [isDefinitelyUnauthenticated, router]);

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
      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSync={hasAccount && !isRunning ? startSync : undefined}
        onCompose={() => setComposeOpen(true)}
      />
      <ComposeWindow
        open={composeOpen}
        onClose={() => setComposeOpen(false)}
        onSent={refetch}
      />
      <div className="flex flex-1 flex-col overflow-hidden">
        <TopBar
          user={user}
          gmailAccount={gmailAccount}
          outlookAccount={outlookAccount}
          syncStatus={syncStatus}
          onLogout={logout}
          onSync={hasAccount && !isRunning ? startSync : undefined}
          onCompose={() => setComposeOpen(true)}
          onOpenPalette={() => setPaletteOpen(true)}
        />
        <main className="flex-1 overflow-y-auto px-6 py-5">
          <div className="mb-5">
            <h1 className="text-xl font-bold text-white">Inbox</h1>
            <p className="mt-0.5 text-sm text-zinc-500">{total.toLocaleString()} messages</p>
          </div>
          <EmailTable
            emails={emails}
            total={total}
            page={page}
            pages={pages}
            onPageChange={setPage}
            onSearchChange={setSearch}
            onFilterChange={handleFilterChange}
            activeFilter={activeFilter}
            filterOptions={INBOX_FILTERS}
            sort={sort}
            onSortChange={(s) => { setSort(s); setPage(1); }}
            isLoading={emailsLoading}
            loadError={emailsError}
            onRefresh={refetch}
            emptyTitle={activeFilter === "All" ? "You're all caught up" : undefined}
            emptyDescription={activeFilter === "All" ? "No new messages in your inbox" : undefined}
          />
        </main>
      </div>
    </div>
  );
}

export default function InboxPage() {
  return (
    <AccountProvider>
      <InboxContent />
    </AccountProvider>
  );
}
