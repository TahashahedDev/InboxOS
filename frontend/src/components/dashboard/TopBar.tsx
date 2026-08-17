"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { MicrosoftIcon } from "@/components/ui/microsoft-icon";
import { GoogleIcon } from "@/components/ui/google-icon";
import type { User, GmailAccount, OutlookAccount, SyncStatus, ConnectedAccount } from "@/types";
import {
  AlertCircle,
  Bell,
  Check,
  CheckCircle,
  ChevronDown,
  Edit,
  Layers,
  Loader2,
  LogOut,
  Menu,
  Monitor,
  Moon,
  RefreshCw,
  Search,
  Settings,
  Sun,
} from "lucide-react";
import { useTheme } from "@/components/ui/ThemeProvider";
import { useSidebar } from "@/components/ui/SidebarContext";
import { useAccountContext } from "@/context/AccountContext";

interface TopBarProps {
  user: User | null;
  gmailAccount: GmailAccount | null;
  outlookAccount?: OutlookAccount | null;
  syncStatus?: SyncStatus;
  onLogout: () => void;
  onSync?: () => void;
  onOpenPalette?: () => void;
  onCompose?: () => void;
}

function SyncStatusBadge({ status }: { status: SyncStatus }) {
  const configs: Record<
    SyncStatus,
    {
      label: string;
      icon: React.ReactNode;
      variant: "success" | "default" | "destructive" | "secondary";
    }
  > = {
    synced: {
      label: "Synced",
      icon: <CheckCircle className="h-3 w-3" />,
      variant: "success",
    },
    syncing: {
      label: "Syncing…",
      icon: <Loader2 className="h-3 w-3 animate-spin" />,
      variant: "default",
    },
    error: {
      label: "Sync error",
      icon: <AlertCircle className="h-3 w-3" />,
      variant: "destructive",
    },
    idle: {
      label: "Idle",
      icon: <CheckCircle className="h-3 w-3" />,
      variant: "secondary",
    },
  };
  const cfg = configs[status];
  return (
    <Badge variant={cfg.variant} className="gap-1.5">
      {cfg.icon}
      {cfg.label}
    </Badge>
  );
}

function getInitials(name: string | null, email: string): string {
  if (name) {
    return name
      .split(" ")
      .map((n) => n[0])
      .slice(0, 2)
      .join("")
      .toUpperCase();
  }
  return email[0].toUpperCase();
}

function ProviderIcon({ provider }: { provider: "gmail" | "outlook" }) {
  return provider === "outlook" ? (
    <MicrosoftIcon size={12} className="shrink-0" />
  ) : (
    <GoogleIcon className="h-3 w-3 shrink-0" />
  );
}

function AccountSwitcher({ accounts }: { accounts: ConnectedAccount[] }) {
  const { selectedAccountId, setSelectedAccountId, selectedAccount } = useAccountContext();
  const [open, setOpen] = useState(false);

  if (accounts.length === 0) return null;

  const label = selectedAccount
    ? selectedAccount.email
    : accounts.length === 1
      ? accounts[0].email
      : "All Accounts";

  const displayAccount = selectedAccount ?? (accounts.length === 1 ? accounts[0] : null);

  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-zinc-300 transition-all duration-150 hover:bg-zinc-800/80 hover:text-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/50"
      >
        {displayAccount ? (
          <ProviderIcon provider={displayAccount.provider} />
        ) : (
          <Layers className="h-3 w-3 shrink-0 text-zinc-400" />
        )}
        <span className="max-w-[140px] truncate font-medium">{label}</span>
        <ChevronDown
          className={`h-3 w-3 shrink-0 text-zinc-500 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div
            role="listbox"
            aria-label="Select account"
            className="absolute left-0 top-[calc(100%+6px)] z-20 w-60 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950 shadow-2xl shadow-black/40 animate-in fade-in slide-in-from-top-1 duration-100"
          >
            <p className="px-3 pb-1.5 pt-2.5 text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
              Accounts
            </p>
            {accounts.length > 1 && (
              <button
                role="option"
                aria-selected={selectedAccountId === null}
                onClick={() => { setSelectedAccountId(null); setOpen(false); }}
                className="flex w-full items-center gap-2.5 px-3 py-2.5 text-sm text-zinc-300 transition-colors hover:bg-zinc-800/70 hover:text-zinc-100"
              >
                <Layers className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                <span className="flex-1 text-left font-medium">All Accounts</span>
                {selectedAccountId === null && (
                  <Check className="h-3.5 w-3.5 shrink-0 text-indigo-400" />
                )}
              </button>
            )}
            {accounts.length > 1 && <div className="mx-3 border-t border-zinc-800/60" />}
            {accounts.map((acc) => (
              <button
                key={acc.id}
                role="option"
                aria-selected={selectedAccountId === acc.id}
                onClick={() => { setSelectedAccountId(acc.id); setOpen(false); }}
                className="flex w-full items-center gap-2.5 px-3 py-2.5 text-sm text-zinc-300 transition-colors hover:bg-zinc-800/70 hover:text-zinc-100"
              >
                <ProviderIcon provider={acc.provider} />
                <span className="flex-1 truncate text-left">{acc.email}</span>
                {selectedAccountId === acc.id && (
                  <Check className="h-3.5 w-3.5 shrink-0 text-indigo-400" />
                )}
              </button>
            ))}
            <div className="pb-1" />
          </div>
        </>
      )}
    </div>
  );
}

export function TopBar({
  user,
  gmailAccount,
  outlookAccount = null,
  syncStatus = "synced",
  onLogout,
  onSync,
  onOpenPalette,
  onCompose,
}: TopBarProps) {
  const [showMenu, setShowMenu] = useState(false);
  const [mounted, setMounted] = useState(false);
  const { theme, resolvedTheme, setTheme } = useTheme();

  useEffect(() => { setMounted(true); }, []);
  const { accounts, selectedAccount: contextSelectedAccount } = useAccountContext();

  // Whether ANY email account is connected (controls sync button visibility)
  const hasAccount = !!(gmailAccount ?? outlookAccount);

  // Avatar/name reflects the account selected in the switcher; falls back to
  // the first connected account when viewing "All Accounts".
  const activeAccount = contextSelectedAccount
    ? (contextSelectedAccount.provider === "gmail" ? gmailAccount : outlookAccount) ?? (gmailAccount ?? outlookAccount)
    : (gmailAccount ?? outlookAccount);

  const cycleTheme = () => {
    if (theme === "dark") setTheme("light");
    else if (theme === "light") setTheme("system");
    else setTheme("dark");
  };
  const { openMobile } = useSidebar();

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-zinc-800 bg-zinc-950/80 px-5 backdrop-blur-sm">
      {/* Left — account switcher + sync status */}
      <div className="flex items-center gap-3">
        {hasAccount ? (
          <>
            <Avatar className="h-7 w-7">
              {activeAccount?.avatar_url && (
                <AvatarImage
                  src={activeAccount.avatar_url}
                  alt={activeAccount.display_name ?? activeAccount.email}
                  referrerPolicy="no-referrer"
                />
              )}
              <AvatarFallback className="bg-gradient-to-br from-rose-500 to-pink-600 text-xs font-bold text-white">
                {getInitials(activeAccount?.display_name ?? null, activeAccount?.email ?? "")}
              </AvatarFallback>
            </Avatar>
            <AccountSwitcher accounts={accounts} />
            <SyncStatusBadge status={syncStatus} />
          </>
        ) : (
          <p className="text-sm text-zinc-500">No email account connected</p>
        )}
      </div>

      {/* Right — actions */}
      <div className="flex items-center gap-1">
        {/* Mobile menu toggle */}
        <button
          onClick={openMobile}
          title="Open menu"
          aria-label="Open menu"
          className="flex h-9 w-9 items-center justify-center rounded-md text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-zinc-200 md:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Command palette trigger */}
        {onOpenPalette && (
          <button
            onClick={onOpenPalette}
            title="Command palette (⌘K)"
            className="hidden items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/50 px-2.5 py-1.5 text-xs text-zinc-500 transition-colors hover:border-zinc-700 hover:text-zinc-300 sm:flex"
          >
            <Search className="h-3.5 w-3.5" />
            <span>Search</span>
            <kbd className="rounded border border-zinc-700 bg-zinc-800 px-1 py-0.5 text-[10px]">
              ⌘K
            </kbd>
          </button>
        )}

        {/* Compose */}
        {onCompose && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onCompose}
            title="Compose (C)"
            aria-label="Compose new email"
          >
            <Edit className="h-4 w-4" />
          </Button>
        )}

        {/* Sync */}
        {hasAccount && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onSync}
            title={syncStatus === "syncing" ? "Syncing…" : "Sync now"}
            aria-label={syncStatus === "syncing" ? "Syncing" : "Sync inbox"}
            disabled={!onSync}
          >
            <RefreshCw
              className={`h-4 w-4 ${syncStatus === "syncing" ? "animate-spin" : ""}`}
            />
          </Button>
        )}

        {/* Theme toggle — rendered only after mount to avoid SSR/client mismatch */}
        <button
          onClick={cycleTheme}
          title={mounted ? (theme === "dark" ? "Dark mode — click for light" : theme === "light" ? "Light mode — click for system" : "System theme — click for dark") : "Toggle theme"}
          aria-label={mounted ? (theme === "dark" ? "Switch to light mode" : theme === "light" ? "Switch to system theme" : "Switch to dark mode") : "Toggle theme"}
          className="flex h-9 w-9 items-center justify-center rounded-md text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-zinc-200"
        >
          {mounted ? (
            theme === "system" ? (
              <Monitor className="h-4 w-4" />
            ) : resolvedTheme === "dark" ? (
              <Sun className="h-4 w-4" />
            ) : (
              <Moon className="h-4 w-4" />
            )
          ) : (
            <Sun className="h-4 w-4" />
          )}
        </button>

        <Link
          href="/dashboard/inbox"
          title="Inbox"
          aria-label="Go to inbox"
          className="flex h-9 w-9 items-center justify-center rounded-md text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-zinc-200"
        >
          <Bell className="h-4 w-4" />
        </Link>

        {/* User avatar with dropdown */}
        <div className="relative ml-1">
          <button
            onClick={() => setShowMenu((v) => !v)}
            className="flex items-center gap-2 rounded-lg p-1 transition-colors hover:bg-zinc-800"
          >
            <Avatar className="h-7 w-7">
              {user?.avatar_url && (
                <AvatarImage
                  src={user.avatar_url}
                  alt={user.display_name ?? user.email}
                  referrerPolicy="no-referrer"
                />
              )}
              <AvatarFallback className="text-xs">
                {user ? getInitials(user.display_name, user.email) : "?"}
              </AvatarFallback>
            </Avatar>
            <span className="hidden text-sm font-medium text-zinc-300 md:block">
              {user?.display_name ?? user?.email ?? "Account"}
            </span>
          </button>

          {showMenu && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setShowMenu(false)} />
              <div className="absolute right-0 top-full z-20 mt-1 w-52 rounded-xl border border-zinc-800 bg-zinc-900 py-1 shadow-xl">
                <div className="border-b border-zinc-800 px-4 py-2.5">
                  <p className="text-sm font-medium text-zinc-200">
                    {user?.display_name ?? "User"}
                  </p>
                  <p className="truncate text-xs text-zinc-500">{user?.email}</p>
                </div>
                <Link
                  href="/dashboard/settings"
                  onClick={() => setShowMenu(false)}
                  className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-zinc-300 transition-colors hover:bg-zinc-800/60 hover:text-zinc-100"
                >
                  <Settings className="h-4 w-4" />
                  Settings
                </Link>
                <button
                  onClick={() => {
                    setShowMenu(false);
                    onLogout();
                  }}
                  className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-red-400 transition-colors hover:bg-zinc-800/60 hover:text-red-300"
                >
                  <LogOut className="h-4 w-4" />
                  Sign out
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
