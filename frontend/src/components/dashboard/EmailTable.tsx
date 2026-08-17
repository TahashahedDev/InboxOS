"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import {
  Archive,
  ArchiveRestore,
  ArrowDownUp,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Inbox,
  MailCheck,
  MailOpen,
  MailX,
  MoreHorizontal,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Star,
  Tag,
  Trash2,
  X,
} from "lucide-react";

import { ConfirmDialog } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmailRowSkeleton } from "@/components/ui/skeleton";
import { EmailViewer } from "@/components/dashboard/EmailViewer";
import { ComposeWindow } from "@/components/dashboard/ComposeWindow";
import { useToast } from "@/components/ui/toast";
import { emails as emailsApi } from "@/lib/api";
import { invalidateAll } from "@/lib/syncEvents";
import { cn, decodeHtmlEntities, formatRelativeTime } from "@/lib/utils";
import type { BulkAction, Email, EmailBodyResponse } from "@/types";

const SEARCH_HINTS = [
  { label: "from:sender@…", value: "from:" },
  { label: "subject:invoice", value: "subject:invoice" },
  { label: "is:unread", value: "is:unread" },
  { label: "is:starred", value: "is:starred" },
  { label: "label:Work", value: "label:Work" },
  { label: "after:2024/01/01", value: "after:2024/01/01" },
];

interface SearchBarProps {
  value: string;
  onChange: (v: string) => void;
  suggestions: string[];
  onSuggestionSelect: (s: string) => void;
}

const RECENT_SEARCHES_KEY = "inboxos_searches";

function getRecentSearches(): string[] {
  if (typeof window === "undefined") return [];
  try { return JSON.parse(localStorage.getItem(RECENT_SEARCHES_KEY) ?? "[]"); } catch { return []; }
}

function saveRecentSearch(q: string) {
  if (!q.trim()) return;
  try {
    const prev = getRecentSearches().filter((s) => s !== q);
    localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify([q, ...prev].slice(0, 6)));
  } catch {}
}

function SearchBar({ value, onChange, suggestions, onSuggestionSelect }: SearchBarProps) {
  const [focused, setFocused] = useState(false);
  const [recentSearches, setRecentSearches] = useState<string[]>([]);

  const showDropdown = focused && (suggestions.length > 0 || (!value && recentSearches.length > 0));

  return (
    <div className="relative max-w-sm flex-1">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onFocus={() => { setRecentSearches(getRecentSearches()); setFocused(true); }}
        onBlur={() => setTimeout(() => setFocused(false), 150)}
        onKeyDown={(e) => { if (e.key === "Enter" && value.trim()) saveRecentSearch(value.trim()); }}
        placeholder="Search email…"
        aria-label="Search emails"
        className="w-full rounded-lg border border-zinc-800 bg-zinc-900 py-2 pl-9 pr-8 text-sm text-zinc-300 placeholder-zinc-600 outline-none transition focus:border-indigo-500/50 focus:ring-1 focus:ring-indigo-500/30"
      />
      {value && (
        <button
          onClick={() => onChange("")}
          className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-zinc-500 transition-colors hover:text-zinc-300"
          aria-label="Clear search"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      )}
      <AnimatePresence>
        {showDropdown && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.12 }}
            className="absolute left-0 top-full z-30 mt-1 w-full overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 py-1 shadow-2xl"
          >
            {!value && recentSearches.length > 0 && (
              <>
                <div className="px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-600">
                  Recent
                </div>
                {recentSearches.map((s) => (
                  <button
                    key={s}
                    onMouseDown={() => { onChange(s); onSuggestionSelect(s); saveRecentSearch(s); }}
                    className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs text-zinc-300 transition-colors hover:bg-zinc-800"
                  >
                    <Clock className="h-3 w-3 shrink-0 text-zinc-500" />
                    {s}
                  </button>
                ))}
                {suggestions.length > 0 && <div className="my-1 h-px bg-zinc-800" />}
              </>
            )}
            {suggestions.map((s) => (
              <button
                key={s}
                onMouseDown={() => { onSuggestionSelect(s); setFocused(false); }}
                className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs text-zinc-300 transition-colors hover:bg-zinc-800"
              >
                <Search className="h-3 w-3 shrink-0 text-zinc-500" />
                {s}
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

const LABEL_VARIANTS: Record<
  string,
  | "default"
  | "success"
  | "warning"
  | "destructive"
  | "purple"
  | "blue"
  | "pink"
  | "secondary"
> = {
  INBOX: "secondary",
  WORK: "blue",
  FINANCE: "success",
  NEWSLETTER: "purple",
  SHOPPING: "warning",
  PERSONAL: "pink",
  SPAM: "destructive",
  IMPORTANT: "default",
  CATEGORY_PROMOTIONS: "warning",
  CATEGORY_SOCIAL: "pink",
  CATEGORY_UPDATES: "blue",
};

function formatLabel(id: string): string {
  return id
    .replace("CATEGORY_", "")
    .toLowerCase()
    .replace(/^\w/, (c) => c.toUpperCase());
}

function EmailRow({
  email,
  selected,
  focused,
  onSelect,
  onStarToggle,
  onQuickAction,
  onClick,
  isTrashView = false,
}: {
  email: Email;
  selected: boolean;
  focused: boolean;
  onSelect: (id: string) => void;
  onStarToggle: (id: string, starred: boolean) => void;
  onQuickAction: (id: string, action: BulkAction) => void;
  onClick: (email: Email) => void;
  isTrashView?: boolean;
}) {
  const fromDisplay = email.sender_name || email.sender_email || "Unknown";
  const dateDisplay = email.date ? formatRelativeTime(new Date(email.date)) : "";

  const visibleLabels = email.label_ids
    .filter((l) => !["UNREAD", "INBOX", "SENT", "DRAFT"].includes(l))
    .slice(0, 2);

  return (
    <motion.tr
      layout
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.15 }}
      onClick={() => onClick(email)}
      className={cn(
        "group cursor-pointer border-b border-zinc-800/60 transition-colors hover:bg-zinc-800/30",
        !email.is_read && "bg-zinc-900/40",
        selected && "bg-indigo-500/5",
        focused && "ring-1 ring-inset ring-indigo-500/40",
      )}
    >
      <td className="w-10 py-3 pl-4">
        <input
          type="checkbox"
          checked={selected}
          onChange={() => onSelect(email.id)}
          className="h-4 w-4 cursor-pointer rounded border-zinc-700 bg-zinc-900 accent-indigo-500"
          onClick={(e) => e.stopPropagation()}
          aria-label={`Select email from ${fromDisplay}`}
        />
      </td>

      <td className="w-8 py-3">
        <button
          onClick={(e) => {
            e.stopPropagation();
            onStarToggle(email.id, !email.is_starred);
          }}
          className="text-zinc-600 transition-colors hover:text-amber-400"
          aria-label={email.is_starred ? "Unstar email" : "Star email"}
        >
          <Star
            className="h-4 w-4"
            fill={email.is_starred ? "currentColor" : "none"}
            stroke="currentColor"
            strokeWidth={email.is_starred ? 0 : 2}
            color={email.is_starred ? "#f59e0b" : undefined}
          />
        </button>
      </td>

      <td className="w-36 py-3 pr-3">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-zinc-700 to-zinc-800 text-xs font-bold text-zinc-300">
            {fromDisplay[0]?.toUpperCase() ?? "?"}
          </div>
          <span
            className={cn(
              "truncate text-sm",
              email.is_read ? "font-normal text-zinc-400" : "font-semibold text-zinc-100",
            )}
          >
            {fromDisplay}
          </span>
        </div>
      </td>

      <td className="py-3 pr-4">
        <div className="flex items-center gap-3">
          <span
            className={cn(
              "truncate text-sm",
              email.is_read ? "text-zinc-400" : "font-medium text-zinc-100",
            )}
          >
            {email.subject || "(no subject)"}
          </span>
          <span className="hidden truncate text-xs text-zinc-600 md:block">
            — {decodeHtmlEntities(email.snippet)}
          </span>
        </div>
      </td>

      <td className="hidden w-40 py-3 lg:table-cell">
        <div className="flex flex-wrap gap-1">
          {visibleLabels.map((label) => (
            <Badge
              key={label}
              variant={LABEL_VARIANTS[label] ?? "secondary"}
              className="px-1.5 py-0 text-[10px]"
            >
              {formatLabel(label)}
            </Badge>
          ))}
        </div>
      </td>

      <td className="w-24 py-3 pr-4 text-right text-xs text-zinc-500">{dateDisplay}</td>

      <td className="w-20 py-3 pr-3 text-right">
        <div className="flex items-center justify-end gap-1 opacity-0 transition-opacity group-hover:opacity-100">
          {isTrashView ? (
            <>
              <button
                onClick={(e) => { e.stopPropagation(); onQuickAction(email.id, "restore_trash"); }}
                className="rounded-md p-1 text-zinc-500 transition-colors hover:bg-zinc-700 hover:text-zinc-300"
                aria-label="Restore to inbox"
              >
                <ArchiveRestore className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); onQuickAction(email.id, "delete"); }}
                className="rounded-md p-1 text-zinc-500 transition-colors hover:bg-zinc-700 hover:text-red-400"
                aria-label="Delete permanently"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </>
          ) : (
            <>
              <button
                onClick={(e) => { e.stopPropagation(); onQuickAction(email.id, "archive"); }}
                className="rounded-md p-1 text-zinc-500 transition-colors hover:bg-zinc-700 hover:text-zinc-300"
                aria-label="Archive"
              >
                <Archive className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); onQuickAction(email.id, "trash"); }}
                className="rounded-md p-1 text-zinc-500 transition-colors hover:bg-zinc-700 hover:text-red-400"
                aria-label="Move to trash"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </>
          )}
          <button
            onClick={(e) => { e.stopPropagation(); onQuickAction(email.id, email.is_read ? "mark_unread" : "mark_read"); }}
            className="rounded-md p-1 text-zinc-500 transition-colors hover:bg-zinc-700 hover:text-zinc-300"
            aria-label={email.is_read ? "Mark as unread" : "Mark as read"}
          >
            {email.is_read ? <MailX className="h-3.5 w-3.5" /> : <MailOpen className="h-3.5 w-3.5" />}
          </button>
        </div>
      </td>
    </motion.tr>
  );
}

interface BulkDialogState {
  open: boolean;
  action: BulkAction | null;
  count: number;
  singleId?: string;
}

const BULK_ACTION_LABELS: Record<
  BulkAction,
  { label: string; icon: React.FC<{ className?: string }>; destructive?: boolean }
> = {
  archive: { label: "Archive", icon: Archive },
  unarchive: { label: "Unarchive", icon: ArchiveRestore },
  trash: { label: "Move to Trash", icon: Trash2, destructive: true },
  restore_trash: { label: "Restore to Inbox", icon: ArchiveRestore },
  delete: { label: "Delete Permanently", icon: X, destructive: true },
  mark_read: { label: "Mark as Read", icon: MailOpen },
  mark_unread: { label: "Mark as Unread", icon: MailCheck },
  star: { label: "Star", icon: Star },
  unstar: { label: "Unstar", icon: Star },
  spam: { label: "Mark as Spam", icon: ShieldAlert, destructive: true },
  not_spam: { label: "Not Spam", icon: ShieldCheck },
  apply_label: { label: "Apply Label", icon: Tag },
  remove_label: { label: "Remove Label", icon: Tag },
};

const DEFAULT_FILTER_OPTIONS = ["All", "Unread", "Starred", "Inbox"] as const;

export type FilterOption = "All" | "Unread" | "Starred" | "Inbox" | "Important";

type SortOption = "newest" | "oldest";

const SORT_LABELS: Record<SortOption, string> = {
  newest: "Newest first",
  oldest: "Oldest first",
};

export interface EmailTableProps {
  emails: Email[];
  total: number;
  page: number;
  pages: number;
  onPageChange: (p: number) => void;
  onSearchChange: (s: string) => void;
  onFilterChange: (f: FilterOption) => void;
  activeFilter: FilterOption;
  filterOptions?: readonly FilterOption[];
  sort: SortOption;
  onSortChange: (s: SortOption) => void;
  isLoading: boolean;
  loadError?: string | null;
  onRefresh: () => void;
  isTrashView?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
}

export function EmailTable({
  emails,
  total,
  page,
  pages,
  onPageChange,
  onSearchChange,
  onFilterChange,
  activeFilter,
  filterOptions = DEFAULT_FILTER_OPTIONS,
  sort,
  onSortChange,
  isLoading,
  loadError,
  onRefresh,
  isTrashView = false,
  emptyTitle,
  emptyDescription,
}: EmailTableProps) {
  const { success: showSuccess, error: showError, toast } = useToast();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [focusedIndex, setFocusedIndex] = useState<number | null>(null);
  const [localEmails, setLocalEmails] = useState<Email[]>(emails);
  const tableRef = useRef<HTMLDivElement>(null);
  const [bulkDialog, setBulkDialog] = useState<BulkDialogState>({
    open: false,
    action: null,
    count: 0,
  });
  const [isBulkLoading, setIsBulkLoading] = useState(false);
  const [showSortMenu, setShowSortMenu] = useState(false);
  const [showMoreMenu, setShowMoreMenu] = useState(false);
  const [viewerEmail, setViewerEmail] = useState<Email | null>(null);
  const [composeOpen, setComposeOpen] = useState(false);
  const [replyTo, setReplyTo] = useState<EmailBodyResponse | null>(null);
  const [isReplyAll, setIsReplyAll] = useState(false);
  const [forwardOf, setForwardOf] = useState<EmailBodyResponse | null>(null);

  // Search state — controlled here so hints can react to it
  const [searchValue, setSearchValue] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const suggestTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleSearchChange = useCallback(
    (v: string) => {
      setSearchValue(v);
      onSearchChange(v);

      // Autocomplete for from:/subject: operators
      if (suggestTimerRef.current) clearTimeout(suggestTimerRef.current);
      const trimmed = v.trim();
      if (trimmed.match(/^(from:|subject:)\S*$/i)) {
        suggestTimerRef.current = setTimeout(async () => {
          try {
            const res = await emailsApi.searchSuggestions(trimmed);
            setSuggestions(res);
          } catch {
            setSuggestions([]);
          }
        }, 250);
      } else {
        setSuggestions([]);
      }
    },
    [onSearchChange],
  );

  const applyHint = useCallback(
    (value: string) => {
      setSearchValue(value);
      onSearchChange(value);
      setSuggestions([]);
      if (value.trim()) saveRecentSearch(value.trim());
    },
    [onSearchChange],
  );

  // Track whether a bulk action just finished so we can skip one stale-emails sync.
  // When isBulkLoading transitions true→false the emails prop is still the pre-action
  // snapshot; syncing it would cause a visible flash of the removed emails. We instead
  // skip that one fire and wait for the subsequent emails-change (from invalidateAll's
  // re-fetch) which carries the authoritative post-action data.
  const skipNextEmailsSyncRef = useRef(false);
  useEffect(() => {
    if (isBulkLoading) {
      skipNextEmailsSyncRef.current = true;
      return;
    }
    if (skipNextEmailsSyncRef.current) {
      skipNextEmailsSyncRef.current = false;
      return;
    }
    setLocalEmails(emails);
  }, [emails, isBulkLoading]);

  const toggleSelect = useCallback((id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      if (next.size === 0) setShowMoreMenu(false);
      return next;
    });
  }, []);

  const toggleSelectAll = useCallback(() => {
    setSelected((prev) => {
      const next = prev.size === localEmails.length ? new Set<string>() : new Set(localEmails.map((e) => e.id));
      if (next.size === 0) setShowMoreMenu(false);
      return next;
    });
  }, [localEmails]);

  const handleEmailClick = useCallback((email: Email) => {
    setViewerEmail(email);
    if (!email.is_read) {
      setLocalEmails((prev) => prev.map((e) => (e.id === email.id ? { ...e, is_read: true } : e)));
      emailsApi.action(email.id, "mark_read").catch(() => {});
    }
  }, []);

  const handleViewerAction = useCallback(
    async (id: string, action: BulkAction): Promise<void> => {
      const REMOVE_ACTIONS = new Set(["trash", "archive", "delete", "spam", "not_spam", "restore_trash"]);
      if (REMOVE_ACTIONS.has(action)) {
        setLocalEmails((prev) => prev.filter((e) => e.id !== id));
      } else {
        setLocalEmails((prev) =>
          prev.map((e) => {
            if (e.id !== id) return e;
            switch (action) {
              case "mark_read":   return { ...e, is_read: true };
              case "mark_unread": return { ...e, is_read: false };
              case "star":        return { ...e, is_starred: true };
              case "unstar":      return { ...e, is_starred: false };
              default:            return e;
            }
          }),
        );
      }
      try {
        await emailsApi.action(id, action);
      } catch (err) {
        setLocalEmails(emails);
        throw err;
      } finally {
        invalidateAll();
      }
    },
    [emails],
  );

  const handleReply = useCallback((body: EmailBodyResponse) => {
    setReplyTo(body);
    setIsReplyAll(false);
    setForwardOf(null);
    setComposeOpen(true);
    setViewerEmail(null);
  }, []);

  const handleReplyAll = useCallback((body: EmailBodyResponse) => {
    setReplyTo(body);
    setIsReplyAll(true);
    setForwardOf(null);
    setComposeOpen(true);
    setViewerEmail(null);
  }, []);

  const handleForward = useCallback((body: EmailBodyResponse) => {
    setForwardOf(body);
    setReplyTo(null);
    setIsReplyAll(false);
    setComposeOpen(true);
    setViewerEmail(null);
  }, []);

  const handleStarToggle = useCallback(async (id: string, starred: boolean) => {
    setLocalEmails((prev) =>
      prev.map((e) => (e.id === id ? { ...e, is_starred: starred } : e)),
    );
    try {
      await emailsApi.action(id, starred ? "star" : "unstar");
    } catch {
      setLocalEmails((prev) =>
        prev.map((e) => (e.id === id ? { ...e, is_starred: !starred } : e)),
      );
    }
  }, []);

  const openBulkDialog = useCallback(
    (action: BulkAction) => setBulkDialog({ open: true, action, count: selected.size }),
    [selected.size],
  );

  const openQuickActionDialog = useCallback((id: string, action: BulkAction) => {
    setBulkDialog({ open: true, action, count: 1, singleId: id });
  }, []);

  // Keyboard: j/k navigate, e=archive, #=trash, s=star, Enter=open, Esc=clear focus
  const handleTableKeyDown = useCallback(
    (e: ReactKeyboardEvent<HTMLDivElement>) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;

      const count = localEmails.length;
      if (count === 0) return;

      if (e.key === "j" || e.key === "J") {
        e.preventDefault();
        setFocusedIndex((prev) => (prev === null ? 0 : Math.min(prev + 1, count - 1)));
      } else if (e.key === "k" || e.key === "K") {
        e.preventDefault();
        setFocusedIndex((prev) => (prev === null ? 0 : Math.max(prev - 1, 0)));
      } else if (e.key === "Enter" && focusedIndex !== null) {
        handleEmailClick(localEmails[focusedIndex]);
      } else if ((e.key === "e" || e.key === "E") && focusedIndex !== null) {
        e.preventDefault();
        openQuickActionDialog(localEmails[focusedIndex].id, "archive");
      } else if (e.key === "#" && focusedIndex !== null) {
        e.preventDefault();
        openQuickActionDialog(localEmails[focusedIndex].id, "trash");
      } else if ((e.key === "s" || e.key === "S") && focusedIndex !== null) {
        e.preventDefault();
        const email = localEmails[focusedIndex];
        handleStarToggle(email.id, !email.is_starred);
      } else if (e.key === "Escape") {
        setFocusedIndex(null);
      }
    },
    [localEmails, focusedIndex, handleEmailClick, openQuickActionDialog, handleStarToggle],
  );

  const executeBulkAction = useCallback(async () => {
    if (!bulkDialog.action) return;

    const ids = bulkDialog.singleId ? [bulkDialog.singleId] : Array.from(selected);
    if (ids.length === 0) return;

    const action = bulkDialog.action;
    setIsBulkLoading(true);
    setBulkDialog((prev) => ({ ...prev, open: false }));

    const REMOVE_ACTIONS = new Set(["trash", "archive", "delete", "spam", "not_spam", "restore_trash"]);
    if (REMOVE_ACTIONS.has(action)) {
      const idsSet = new Set(ids);
      const afterCount = localEmails.filter((e) => !idsSet.has(e.id)).length;
      if (afterCount === 0 && page > 1) onPageChange(page - 1);
      setLocalEmails((prev) => prev.filter((e) => !idsSet.has(e.id)));
    } else {
      setLocalEmails((prev) =>
        prev.map((e) => {
          if (!ids.includes(e.id)) return e;
          switch (action) {
            case "unarchive":  return { ...e, is_inbox: true };
            case "mark_read":  return { ...e, is_read: true };
            case "mark_unread":return { ...e, is_read: false };
            case "star":       return { ...e, is_starred: true };
            case "unstar":     return { ...e, is_starred: false };
            default:           return e;
          }
        }),
      );
    }

    const undoAction: Partial<Record<BulkAction, BulkAction>> = {
      archive: "unarchive",
      trash: "unarchive",
    };

    try {
      const res = await emailsApi.bulk(ids, action);
      setSelected(new Set());

      const failedCount = res.failed ?? 0;
      const n = res.affected;

      const successMessages: Partial<Record<BulkAction, string>> = {
        archive: `Archived ${n} email${n !== 1 ? "s" : ""}`,
        unarchive: `Unarchived ${n} email${n !== 1 ? "s" : ""}`,
        trash: `Moved ${n} email${n !== 1 ? "s" : ""} to Trash`,
        restore_trash: `Restored ${n} email${n !== 1 ? "s" : ""} to Inbox`,
        delete: `Deleted ${n} email${n !== 1 ? "s" : ""}`,
        mark_read: `Marked ${n} as read`,
        mark_unread: `Marked ${n} as unread`,
        star: `Starred ${n} email${n !== 1 ? "s" : ""}`,
        unstar: `Unstarred ${n} email${n !== 1 ? "s" : ""}`,
        spam: `Marked ${n} as spam`,
        not_spam: `Moved ${n} to inbox`,
      };

      let msg = successMessages[action];
      if (failedCount > 0 && msg) {
        msg = `${n} succeeded, ${failedCount} failed`;
      }

      const undo = undoAction[action];
      if (msg && undo && failedCount === 0) {
        toast({
          message: msg,
          variant: "success",
          duration: 5000,
          action: {
            label: "Undo",
            onClick: async () => {
              await emailsApi.bulk(ids, undo).catch(() => {});
              invalidateAll();
            },
          },
        });
      } else if (msg) {
        if (failedCount > 0) {
          showError(msg);
        } else {
          showSuccess(msg);
        }
      }
    } catch {
      setLocalEmails(emails);
      showError("Action failed — please try again.");
    } finally {
      setIsBulkLoading(false);
      invalidateAll();
    }
  }, [bulkDialog, selected, emails, localEmails, page, onPageChange, showSuccess, showError, toast]);

  const actionInfo = bulkDialog.action ? BULK_ACTION_LABELS[bulkDialog.action] : null;

  return (
    <>
      <EmailViewer
        email={viewerEmail}
        onClose={() => setViewerEmail(null)}
        onAction={handleViewerAction}
        onStarToggle={handleStarToggle}
        onReply={handleReply}
        onReplyAll={handleReplyAll}
        onForward={handleForward}
      />

      <ComposeWindow
        open={composeOpen}
        replyTo={replyTo}
        replyAll={isReplyAll}
        forwardOf={forwardOf}
        onClose={() => { setComposeOpen(false); setReplyTo(null); setIsReplyAll(false); setForwardOf(null); }}
        onSent={onRefresh}
      />

      <ConfirmDialog
        open={bulkDialog.open}
        title={`${actionInfo?.label ?? "Action"} ${bulkDialog.count} email${bulkDialog.count !== 1 ? "s" : ""}?`}
        description={
          bulkDialog.action === "delete"
            ? `This will permanently delete ${bulkDialog.count} email${bulkDialog.count !== 1 ? "s" : ""} from Gmail. This cannot be undone.`
            : bulkDialog.action === "trash"
              ? `This will move ${bulkDialog.count} email${bulkDialog.count !== 1 ? "s" : ""} to Trash. You can restore them within 30 days.`
              : `This will ${actionInfo?.label.toLowerCase() ?? "update"} ${bulkDialog.count} selected email${bulkDialog.count !== 1 ? "s" : ""}.`
        }
        confirmLabel={actionInfo?.label ?? "Confirm"}
        destructive={actionInfo?.destructive}
        isLoading={isBulkLoading}
        onConfirm={executeBulkAction}
        onCancel={() => setBulkDialog((prev) => ({ ...prev, open: false }))}
      />

      <div
        ref={tableRef}
        className="flex flex-col overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950"
        tabIndex={0}
        onKeyDown={handleTableKeyDown}
        aria-label="Email list"
      >
        {/* Toolbar */}
        <div className="flex items-center gap-3 border-b border-zinc-800 px-4 py-2.5">
          <SearchBar
            value={searchValue}
            onChange={handleSearchChange}
            suggestions={suggestions}
            onSuggestionSelect={applyHint}
          />

          <div className="hidden items-center gap-1 overflow-x-auto no-scrollbar md:flex">
            {filterOptions.map((f) => (
              <button
                key={f}
                onClick={() => onFilterChange(f)}
                className={cn(
                  "shrink-0 rounded-full px-3 py-1 text-xs font-medium transition-colors",
                  activeFilter === f
                    ? "bg-indigo-600 text-white"
                    : "bg-zinc-800 text-zinc-400 hover:bg-zinc-700 hover:text-zinc-200",
                )}
              >
                {f}
              </button>
            ))}
          </div>

          <div className="ml-auto flex items-center gap-1">
            <AnimatePresence>
              {selected.size > 0 && (() => {
                const selectedEmails = localEmails.filter((e) => selected.has(e.id));
                const allRead = selectedEmails.length > 0 && selectedEmails.every((e) => e.is_read);
                const allStarred = selectedEmails.length > 0 && selectedEmails.every((e) => e.is_starred);
                return (
                  <motion.div
                    initial={{ opacity: 0, width: 0 }}
                    animate={{ opacity: 1, width: "auto" }}
                    exit={{ opacity: 0, width: 0 }}
                    className="flex items-center gap-0.5 overflow-hidden"
                  >
                    <span className="shrink-0 px-2 text-xs font-medium text-zinc-400">
                      {selected.size} selected
                    </span>
                    <div className="mx-1 h-4 w-px shrink-0 bg-zinc-700" />
                    {isTrashView ? (
                      <>
                        <Button
                          variant="ghost" size="sm"
                          onClick={() => openBulkDialog("restore_trash")}
                          className="shrink-0 gap-1.5 text-xs" title="Restore to Inbox"
                        >
                          <ArchiveRestore className="h-3.5 w-3.5" />
                          <span className="hidden lg:inline">Restore</span>
                        </Button>
                        <Button
                          variant="ghost" size="sm"
                          onClick={() => openBulkDialog("delete")}
                          className="shrink-0 gap-1.5 text-xs text-red-400 hover:text-red-300" title="Delete Permanently"
                        >
                          <X className="h-3.5 w-3.5" />
                          <span className="hidden lg:inline">Delete</span>
                        </Button>
                      </>
                    ) : (
                      <>
                        <Button
                          variant="ghost" size="sm"
                          onClick={() => openBulkDialog("archive")}
                          className="shrink-0 gap-1.5 text-xs" title="Archive"
                        >
                          <Archive className="h-3.5 w-3.5" />
                          <span className="hidden lg:inline">Archive</span>
                        </Button>
                        <Button
                          variant="ghost" size="sm"
                          onClick={() => openBulkDialog("trash")}
                          className="shrink-0 gap-1.5 text-xs text-red-400 hover:text-red-300" title="Trash"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          <span className="hidden lg:inline">Trash</span>
                        </Button>
                      </>
                    )}
                    <Button
                      variant="ghost" size="sm"
                      onClick={() => openBulkDialog(allRead ? "mark_unread" : "mark_read")}
                      className="shrink-0 gap-1.5 text-xs"
                      title={allRead ? "Mark as unread" : "Mark as read"}
                    >
                      {allRead ? <MailCheck className="h-3.5 w-3.5" /> : <MailOpen className="h-3.5 w-3.5" />}
                      <span className="hidden lg:inline">{allRead ? "Unread" : "Read"}</span>
                    </Button>
                    <Button
                      variant="ghost" size="sm"
                      onClick={() => openBulkDialog(allStarred ? "unstar" : "star")}
                      className="shrink-0 gap-1.5 text-xs"
                      title={allStarred ? "Unstar" : "Star"}
                    >
                      <Star className={cn("h-3.5 w-3.5", allStarred && "fill-amber-400 text-amber-400")} />
                      <span className="hidden lg:inline">{allStarred ? "Unstar" : "Star"}</span>
                    </Button>
                    <div className="mx-1 h-4 w-px shrink-0 bg-zinc-700" />
                  </motion.div>
                );
              })()}
            </AnimatePresence>
            {/* More menu lives outside overflow-hidden motion.div so its dropdown isn't clipped */}
            {selected.size > 0 && (
              <div className="relative">
                <Button
                  variant="ghost" size="icon"
                  className="h-7 w-7 shrink-0"
                  onClick={() => setShowMoreMenu((v) => !v)}
                  title="More actions"
                >
                  <MoreHorizontal className="h-3.5 w-3.5" />
                </Button>
                {showMoreMenu && (
                  <>
                    <div className="fixed inset-0 z-10" onClick={() => setShowMoreMenu(false)} />
                    <div className="absolute right-0 top-full z-20 mt-1 w-48 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 py-1 shadow-xl">
                      <button
                        onClick={() => { openBulkDialog("unarchive"); setShowMoreMenu(false); }}
                        className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs text-zinc-300 transition-colors hover:bg-zinc-800"
                      >
                        <ArchiveRestore className="h-3.5 w-3.5 text-zinc-500" /> Unarchive
                      </button>
                      <button
                        onClick={() => { openBulkDialog("spam"); setShowMoreMenu(false); }}
                        className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs text-zinc-300 transition-colors hover:bg-zinc-800"
                      >
                        <ShieldAlert className="h-3.5 w-3.5 text-zinc-500" /> Mark as spam
                      </button>
                      <button
                        onClick={() => { openBulkDialog("not_spam"); setShowMoreMenu(false); }}
                        className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs text-zinc-300 transition-colors hover:bg-zinc-800"
                      >
                        <ShieldCheck className="h-3.5 w-3.5 text-zinc-500" /> Not spam
                      </button>
                      <div className="my-1 h-px bg-zinc-800" />
                      <button
                        onClick={() => { openBulkDialog("delete"); setShowMoreMenu(false); }}
                        className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs text-red-400 transition-colors hover:bg-zinc-800"
                      >
                        <X className="h-3.5 w-3.5" /> Delete permanently
                      </button>
                    </div>
                  </>
                )}
              </div>
            )}

            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              onClick={onRefresh}
              title="Refresh"
            >
              <RefreshCw className={cn("h-3.5 w-3.5", isLoading && "animate-spin")} />
            </Button>
            <div className="relative hidden sm:block">
              <button
                onClick={() => setShowSortMenu((v) => !v)}
                className="flex items-center gap-1 rounded-md px-2 py-1.5 text-xs text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-zinc-200"
              >
                <ArrowDownUp className="h-3 w-3" />
                {SORT_LABELS[sort]}
                <ChevronDown className="h-3 w-3" />
              </button>
              {showSortMenu && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setShowSortMenu(false)} />
                  <div className="absolute right-0 top-full z-20 mt-1 w-40 rounded-xl border border-zinc-800 bg-zinc-900 py-1 shadow-xl">
                    {(Object.entries(SORT_LABELS) as [SortOption, string][]).map(([val, label]) => (
                      <button
                        key={val}
                        onClick={() => { onSortChange(val); setShowSortMenu(false); }}
                        className={cn(
                          "w-full px-3 py-2 text-left text-xs transition-colors hover:bg-zinc-800",
                          sort === val ? "text-indigo-400" : "text-zinc-300",
                        )}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Search operator hints — slide in when search is empty */}
        <AnimatePresence>
          {!searchValue && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
              className="overflow-hidden"
            >
              <div className="flex flex-wrap items-center gap-1.5 border-b border-zinc-800/50 bg-zinc-950/60 px-4 py-2">
                <span className="shrink-0 text-[11px] text-zinc-600">Try:</span>
                {SEARCH_HINTS.map((hint) => (
                  <button
                    key={hint.value}
                    onClick={() => applyHint(hint.value)}
                    className="rounded-md border border-zinc-800/80 bg-zinc-900/30 px-2 py-0.5 font-mono text-[11px] text-zinc-500 transition-all hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-300"
                  >
                    {hint.label}
                  </button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Table */}
        <div className="overflow-auto max-h-[calc(100vh-16rem)]">
          <table className="w-full min-w-[640px]">
            <thead className="sticky top-0 z-10">
              <tr className="border-b border-zinc-800/60 bg-zinc-950">
                <th className="w-10 py-2.5 pl-4 text-left">
                  <input
                    type="checkbox"
                    checked={selected.size === localEmails.length && localEmails.length > 0}
                    onChange={toggleSelectAll}
                    className="h-4 w-4 cursor-pointer rounded border-zinc-700 bg-zinc-900 accent-indigo-500"
                    aria-label="Select all emails"
                  />
                </th>
                <th className="w-8" />
                <th className="w-36 py-2.5 pr-3 text-left text-xs font-medium uppercase tracking-wider text-zinc-500">
                  From
                </th>
                <th className="py-2.5 pr-4 text-left text-xs font-medium uppercase tracking-wider text-zinc-500">
                  Subject
                </th>
                <th className="hidden w-40 py-2.5 text-left text-xs font-medium uppercase tracking-wider text-zinc-500 lg:table-cell">
                  Labels
                </th>
                <th className="w-24 py-2.5 pr-4 text-right text-xs font-medium uppercase tracking-wider text-zinc-500">
                  Date
                </th>
                <th className="w-20" />
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                Array.from({ length: 8 }).map((_, i) => <EmailRowSkeleton key={i} />)
              ) : loadError ? (
                <tr>
                  <td colSpan={7} className="py-20 text-center">
                    <div className="flex flex-col items-center gap-3">
                      <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-red-500/20 bg-red-500/10">
                        <MailX className="h-5 w-5 text-red-400" />
                      </div>
                      <p className="text-sm font-medium text-zinc-400">Unable to load emails</p>
                      <p className="text-xs text-zinc-600">{loadError}</p>
                      <button
                        onClick={onRefresh}
                        className="mt-1 flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-400"
                      >
                        <RefreshCw className="h-3 w-3" />
                        Try again
                      </button>
                    </div>
                  </td>
                </tr>
              ) : localEmails.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-20 text-center">
                    <div className="flex flex-col items-center gap-3">
                      <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900">
                        {searchValue
                          ? <Search className="h-5 w-5 text-zinc-600" />
                          : <Inbox className="h-5 w-5 text-zinc-600" />}
                      </div>
                      <p className="text-sm font-medium text-zinc-400">
                        {emptyTitle ?? (searchValue ? "No results" : "No emails found")}
                      </p>
                      <p className="text-xs text-zinc-600">
                        {emptyDescription ?? (
                          searchValue
                            ? "No emails match your search — try different keywords or operators"
                            : activeFilter !== "All"
                              ? `No emails match the "${activeFilter}" filter`
                              : "Sync your Gmail to see emails here"
                        )}
                      </p>
                      {searchValue && (
                        <button
                          onClick={() => { handleSearchChange(""); }}
                          className="mt-1 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-400"
                        >
                          Clear search
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                <AnimatePresence initial={false}>
                  {localEmails.map((email, i) => (
                    <EmailRow
                      key={email.id}
                      email={email}
                      selected={selected.has(email.id)}
                      focused={focusedIndex === i}
                      onSelect={toggleSelect}
                      onStarToggle={handleStarToggle}
                      onQuickAction={openQuickActionDialog}
                      onClick={handleEmailClick}
                      isTrashView={isTrashView}
                    />
                  ))}
                </AnimatePresence>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-zinc-800 px-4 py-2.5">
          <p className="text-xs text-zinc-500">
            {total > 0 ? (
              <>Showing {localEmails.length} of {total.toLocaleString()} emails</>
            ) : (
              "No emails"
            )}
          </p>
          <div className="flex items-center gap-1">
            <button
              disabled={page <= 1}
              onClick={() => onPageChange(page - 1)}
              className="rounded p-1.5 text-zinc-500 transition-colors hover:bg-zinc-800 hover:text-zinc-300 disabled:cursor-not-allowed disabled:opacity-30"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="px-2 text-xs tabular-nums text-zinc-400">
              {page} / {Math.max(pages, 1)}
            </span>
            <button
              disabled={page >= pages}
              onClick={() => onPageChange(page + 1)}
              className="rounded p-1.5 text-zinc-500 transition-colors hover:bg-zinc-800 hover:text-zinc-300 disabled:cursor-not-allowed disabled:opacity-30"
              aria-label="Next page"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
