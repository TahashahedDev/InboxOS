"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { useSync } from "@/hooks/useSync";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { TopBar } from "@/components/dashboard/TopBar";
import { auth } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { GoogleIcon } from "@/components/ui/google-icon";
import { MicrosoftIcon } from "@/components/ui/microsoft-icon";
import { AccountProvider, useAccountContext } from "@/context/AccountContext";
import { CommandPalette } from "@/components/ui/CommandPalette";
import {
  CheckCircle,
  ExternalLink,
  Loader2,
  LogOut,
  Mail,
  RefreshCw,
  Shield,
  User,
} from "lucide-react";

function AccountRow({
  provider,
  connected,
  email,
  lastSync,
  onConnect,
  onDisconnect,
  connecting,
  disconnecting,
  disabled,
}: {
  provider: "gmail" | "outlook";
  connected: boolean;
  email?: string;
  lastSync?: string | null;
  onConnect: () => void;
  onDisconnect: () => void;
  connecting: boolean;
  disconnecting: boolean;
  disabled: boolean;
}) {
  const isGmail = provider === "gmail";
  return (
    <div className="flex items-center justify-between gap-4 py-4">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-zinc-800 bg-zinc-900">
          {isGmail ? <GoogleIcon className="h-4 w-4" /> : <MicrosoftIcon size={17} />}
        </div>
        <div className="min-w-0">
          <p className="text-sm font-medium text-zinc-200">{isGmail ? "Google" : "Microsoft"}</p>
          {connected && email ? (
            <p className="truncate text-xs text-zinc-500">{email}</p>
          ) : (
            <p className="text-xs text-zinc-600">Not connected</p>
          )}
          {connected && lastSync && (
            <p className="mt-0.5 flex items-center gap-1 text-[11px] text-zinc-700">
              <RefreshCw className="h-2.5 w-2.5" />
              {new Date(lastSync).toLocaleString(undefined, {
                month: "short",
                day: "numeric",
                hour: "2-digit",
                minute: "2-digit",
              })}
            </p>
          )}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-3">
        {connected ? (
          <>
            <span className="flex items-center gap-1.5 text-xs font-medium text-emerald-400">
              <CheckCircle className="h-3 w-3" />
              Active
            </span>
            <Button
              variant="outline"
              size="sm"
              onClick={onDisconnect}
              disabled={disconnecting || disabled}
              className="h-7 border-zinc-800 px-3 text-xs text-zinc-400 hover:border-red-500/40 hover:bg-red-500/5 hover:text-red-400"
            >
              {disconnecting ? <Loader2 className="h-3 w-3 animate-spin" /> : "Disconnect"}
            </Button>
          </>
        ) : (
          <Button
            variant="outline"
            size="sm"
            onClick={onConnect}
            disabled={connecting || disabled}
            className="h-7 border-zinc-800 px-3 text-xs"
          >
            {connecting ? <Loader2 className="h-3 w-3 animate-spin" /> : "Connect"}
          </Button>
        )}
      </div>
    </div>
  );
}

function SettingsContent() {
  const {
    user,
    gmailAccount,
    outlookAccount,
    accounts,
    isLoading,
    isAuthenticated,
    isDefinitelyUnauthenticated,
    logout,
    refetch,
  } = useAuth();
  const { setAccounts } = useAccountContext();
  const router = useRouter();
  const { success: showSuccess, error: showError } = useToast();

  const accountsKey = accounts.map((a) => a.id).join(",");
  useEffect(() => {
    setAccounts(accounts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountsKey, setAccounts]);

  const { job: gmailJob, isRunning: gmailRunning, startSync: startGmailSync } = useSync({
    hasHistoryId: !!gmailAccount?.gmail_history_id,
    provider: "gmail",
    enabled: !!gmailAccount,
  });
  const { job: outlookJob, isRunning: outlookRunning, startSync: startOutlookSync } = useSync({
    hasHistoryId: !!outlookAccount,
    provider: "outlook",
    enabled: !!outlookAccount,
  });

  const isRunning = gmailRunning || outlookRunning;
  const job = gmailJob ?? outlookJob;

  const [paletteOpen, setPaletteOpen] = useState(false);
  const [disconnectingGmail, setDisconnectingGmail] = useState(false);
  const [disconnectingOutlook, setDisconnectingOutlook] = useState(false);
  const [connectingGmail, setConnectingGmail] = useState(false);
  const [connectingOutlook, setConnectingOutlook] = useState(false);

  const hasAccount = isAuthenticated && !!(gmailAccount ?? outlookAccount);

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

  const startSync = useCallback(async () => {
    if (gmailAccount) await startGmailSync();
    if (outlookAccount) await startOutlookSync();
  }, [gmailAccount, outlookAccount, startGmailSync, startOutlookSync]);

  const handleDisconnectGmail = useCallback(async () => {
    setDisconnectingGmail(true);
    try {
      await auth.disconnectGmail();
      showSuccess("Google account disconnected");
      await refetch();
    } catch {
      showError("Could not disconnect Google. Please try again.");
    } finally {
      setDisconnectingGmail(false);
    }
  }, [refetch, showSuccess, showError]);

  const handleDisconnectOutlook = useCallback(async () => {
    setDisconnectingOutlook(true);
    try {
      await auth.disconnectOutlook();
      showSuccess("Microsoft account disconnected");
      await refetch();
    } catch {
      showError("Could not disconnect Microsoft. Please try again.");
    } finally {
      setDisconnectingOutlook(false);
    }
  }, [refetch, showSuccess, showError]);

  const handleConnectGmail = useCallback(async () => {
    setConnectingGmail(true);
    try {
      const { url } = await auth.getAuthUrl();
      window.location.href = url;
    } catch {
      setConnectingGmail(false);
      showError("Could not start Google sign-in. Please try again.");
    }
  }, [showError]);

  const handleConnectOutlook = useCallback(async () => {
    setConnectingOutlook(true);
    try {
      const { url } = await auth.getOutlookAuthUrl();
      window.location.href = url;
    } catch {
      setConnectingOutlook(false);
      showError("Could not start Microsoft sign-in. Please try again.");
    }
  }, [showError]);

  if (isLoading)
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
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
        />
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <div className="mb-7">
            <h1 className="text-xl font-semibold tracking-tight text-white">Settings</h1>
            <p className="mt-1 text-sm text-zinc-500">Manage your account and connected providers</p>
          </div>

          <div className="max-w-lg space-y-4">
            {/* Profile */}
            <section className="rounded-2xl border border-zinc-800/80 bg-zinc-900/40 p-5">
              <div className="mb-4 flex items-center gap-2">
                <User className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-200">Profile</h2>
              </div>
              <dl className="space-y-3">
                {[
                  { label: "Name", value: user?.display_name ?? "—" },
                  { label: "Email", value: user?.email ?? "—" },
                  {
                    label: "Member since",
                    value: user?.created_at
                      ? new Date(user.created_at).toLocaleDateString("en-US", {
                          month: "long",
                          year: "numeric",
                        })
                      : "—",
                  },
                ].map(({ label, value }) => (
                  <div key={label} className="flex items-center justify-between">
                    <dt className="text-xs text-zinc-600">{label}</dt>
                    <dd className="text-sm text-zinc-300">{value}</dd>
                  </div>
                ))}
              </dl>
            </section>

            {/* Connected Accounts */}
            <section className="rounded-2xl border border-zinc-800/80 bg-zinc-900/40 p-5">
              <div className="mb-1 flex items-center gap-2">
                <Mail className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-200">Connected Accounts</h2>
              </div>

              <div className="divide-y divide-zinc-800/60">
                <AccountRow
                  provider="gmail"
                  connected={!!gmailAccount}
                  email={gmailAccount?.email}
                  lastSync={gmailAccount?.last_full_sync_at}
                  onConnect={handleConnectGmail}
                  onDisconnect={handleDisconnectGmail}
                  connecting={connectingGmail}
                  disconnecting={disconnectingGmail}
                  disabled={connectingGmail || connectingOutlook || disconnectingGmail || disconnectingOutlook}
                />
                <AccountRow
                  provider="outlook"
                  connected={!!outlookAccount}
                  email={outlookAccount?.email}
                  lastSync={outlookAccount?.last_full_sync_at}
                  onConnect={handleConnectOutlook}
                  onDisconnect={handleDisconnectOutlook}
                  connecting={connectingOutlook}
                  disconnecting={disconnectingOutlook}
                  disabled={connectingGmail || connectingOutlook || disconnectingGmail || disconnectingOutlook}
                />
              </div>
            </section>

            {/* Security */}
            <section className="rounded-2xl border border-zinc-800/80 bg-zinc-900/40 p-5">
              <div className="mb-4 flex items-center gap-2">
                <Shield className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-200">Security</h2>
              </div>
              <ul className="space-y-2.5">
                {[
                  "OAuth tokens encrypted with 3-tier Fernet encryption",
                  "Session tokens expire after 15 minutes and auto-refresh",
                  "All connections use HTTPS with HttpOnly cookies",
                ].map((item) => (
                  <li key={item} className="flex items-start gap-2.5">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
                    <span className="text-xs leading-relaxed text-zinc-500">{item}</span>
                  </li>
                ))}
              </ul>
            </section>

            {/* Danger zone */}
            <section className="rounded-2xl border border-zinc-800/80 bg-zinc-900/40 p-5">
              <div className="mb-1 flex items-center gap-2">
                <LogOut className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-200">Sign out</h2>
              </div>
              <p className="mb-4 text-xs leading-relaxed text-zinc-600">
                Your connected accounts and email data remain intact.
              </p>
              <button
                onClick={logout}
                className="rounded-lg border border-zinc-800 px-3.5 py-2 text-xs font-medium text-zinc-400 transition-colors hover:border-red-500/30 hover:bg-red-500/5 hover:text-red-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500/50"
              >
                Sign out of InboxOS
              </button>
            </section>

            <p className="pb-2 text-center text-xs text-zinc-700">
              InboxOS ·{" "}
              <a
                href="https://github.com/tahashahed/InboxOS"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 transition-colors hover:text-zinc-500"
              >
                Source code
                <ExternalLink className="h-2.5 w-2.5" />
              </a>
            </p>
          </div>
        </main>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <AccountProvider>
      <SettingsContent />
    </AccountProvider>
  );
}
