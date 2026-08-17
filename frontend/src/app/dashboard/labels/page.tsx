"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { TopBar } from "@/components/dashboard/TopBar";
import { EmailTable } from "@/components/dashboard/EmailTable";
import { useSync } from "@/hooks/useSync";
import { useEmails } from "@/hooks/useEmails";
import { gmail as gmailApi } from "@/lib/api";
import { invalidateAll } from "@/lib/syncEvents";
import { useToast } from "@/components/ui/toast";
import { CommandPalette } from "@/components/ui/CommandPalette";
import type { Label, SyncJob } from "@/types";
import {
  Check,
  ChevronRight,
  Loader2,
  Pencil,
  Plus,
  Search,
  Tag,
  Trash2,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { AccountProvider, useAccountContext } from "@/context/AccountContext";

// Gmail's allowed label color palette
const GMAIL_COLORS = [
  { bg: "#4986e7", text: "#ffffff", label: "Blue" },
  { bg: "#16a766", text: "#ffffff", label: "Green" },
  { bg: "#d5ae49", text: "#ffffff", label: "Yellow" },
  { bg: "#e66550", text: "#ffffff", label: "Red" },
  { bg: "#f691b3", text: "#ffffff", label: "Pink" },
  { bg: "#a479e2", text: "#ffffff", label: "Purple" },
  { bg: "#8f8f8f", text: "#ffffff", label: "Gray" },
  { bg: "#a2dcc1", text: "#444444", label: "Mint" },
  { bg: "#b3efd3", text: "#444444", label: "Teal" },
  { bg: "#fad165", text: "#444444", label: "Amber" },
  { bg: "#92e1c0", text: "#444444", label: "Seafoam" },
  { bg: "#9fc6e0", text: "#444444", label: "Sky" },
];

const SYSTEM_ORDER = [
  "INBOX", "SENT", "DRAFTS", "STARRED", "IMPORTANT",
  "TRASH", "SPAM", "UNREAD",
  "CATEGORY_PERSONAL", "CATEGORY_SOCIAL", "CATEGORY_PROMOTIONS",
  "CATEGORY_UPDATES", "CATEGORY_FORUMS",
];

function formatSystemName(id: string): string {
  return id.replace(/^CATEGORY_/, "").replace(/_/g, " ").toLowerCase()
    .replace(/^\w/, (c) => c.toUpperCase());
}

function LabelColorDot({ color, size = 10 }: { color: { backgroundColor: string; textColor: string } | null; size?: number }) {
  if (!color) return <Tag className="h-3.5 w-3.5 text-zinc-500" />;
  return (
    <span
      className="rounded-full shrink-0 inline-block"
      style={{ width: size, height: size, backgroundColor: color.backgroundColor }}
    />
  );
}

interface EditDialogProps {
  label: Label | null;
  onClose: () => void;
  onSave: (id: string | null, name: string, bg: string | null, text: string | null) => Promise<void>;
}

function EditDialog({ label, onClose, onSave }: EditDialogProps) {
  const [name, setName] = useState(label?.name ?? "");
  const [selectedColor, setSelectedColor] = useState<typeof GMAIL_COLORS[0] | null>(
    label?.color
      ? GMAIL_COLORS.find((c) => c.bg === label.color?.backgroundColor) ?? null
      : null
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleSave = async () => {
    if (!name.trim()) { setError("Name is required"); return; }
    setSaving(true);
    setError(null);
    try {
      await onSave(label?.id ?? null, name.trim(), selectedColor?.bg ?? null, selectedColor?.text ?? null);
      onClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to save");
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="w-full max-w-sm rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white">
            {label ? "Edit label" : "New label"}
          </h2>
          <button onClick={onClose} className="text-zinc-500 hover:text-zinc-300">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs text-zinc-400">Name</label>
            <input
              ref={inputRef}
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSave()}
              placeholder="Label name"
              className="w-full rounded-lg border border-zinc-700 bg-zinc-800/60 px-3 py-2 text-sm text-white placeholder-zinc-500 outline-none focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="mb-2 block text-xs text-zinc-400">Color (optional)</label>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => setSelectedColor(null)}
                className={cn(
                  "flex h-6 w-6 items-center justify-center rounded-full border transition-all",
                  !selectedColor ? "border-indigo-400 ring-2 ring-indigo-400/30" : "border-zinc-600"
                )}
              >
                <X className="h-3 w-3 text-zinc-400" />
              </button>
              {GMAIL_COLORS.map((c) => (
                <button
                  key={c.bg}
                  onClick={() => setSelectedColor(c)}
                  title={c.label}
                  className={cn(
                    "h-6 w-6 rounded-full border-2 transition-all",
                    selectedColor?.bg === c.bg ? "border-white scale-110" : "border-transparent"
                  )}
                  style={{ backgroundColor: c.bg }}
                />
              ))}
            </div>
          </div>

          {error && <p className="text-xs text-red-400">{error}</p>}

          <div className="flex gap-2 pt-1">
            <Button variant="ghost" size="sm" onClick={onClose} className="flex-1">
              Cancel
            </Button>
            <Button
              variant="gradient"
              size="sm"
              onClick={handleSave}
              disabled={saving}
              className="flex-1 gap-1.5"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
              {label ? "Save" : "Create"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

function LabelsPageContent() {
  const { user, gmailAccount, outlookAccount, accounts, isLoading, isAuthenticated, isDefinitelyUnauthenticated, logout } = useAuth();
  const { setAccounts } = useAccountContext();
  const accountsKey = accounts.map((a) => a.id).join(",");
  useEffect(() => {
    setAccounts(accounts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountsKey, setAccounts]);
  const router = useRouter();
  const { error: showError } = useToast();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const handleSyncComplete = useCallback((j: SyncJob) => {
    if (j.status === "completed") invalidateAll();
  }, []);

  const { job, isRunning, startSync } = useSync({
    hasHistoryId: !!gmailAccount?.gmail_history_id,
    provider: "gmail",
    enabled: !!gmailAccount,
    onComplete: handleSyncComplete,
  });

  const [labels, setLabels] = useState<Label[]>([]);
  const [labelsLoading, setLabelsLoading] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [selectedLabel, setSelectedLabel] = useState<Label | null>(null);
  const [editTarget, setEditTarget] = useState<Label | null>(null);
  const [showEdit, setShowEdit] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Label | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  // Email list state when a label is selected
  const [emailPage, setEmailPage] = useState(1);
  const [emailSearch, setEmailSearch] = useState("");
  const [emailDebouncedSearch, setEmailDebouncedSearch] = useState("");
  const [emailSort, setEmailSort] = useState<"newest" | "oldest">("newest");
  const [emailFilter, setEmailFilter] = useState<"All" | "Unread" | "Starred">("All");

  const hasAccount = isAuthenticated && !!gmailAccount;

  const { emails, total, pages, isLoading: emailsLoading, error: emailsError, refetch: refetchEmails } = useEmails({
    page: emailPage,
    per_page: 50,
    search: emailDebouncedSearch || undefined,
    label_id: selectedLabel?.id,
    unread: emailFilter === "Unread" || undefined,
    starred: emailFilter === "Starred" || undefined,
    sort: emailSort,
    enabled: hasAccount && !!selectedLabel,
  });

  useEffect(() => {
    const id = setTimeout(() => { setEmailDebouncedSearch(emailSearch); setEmailPage(1); }, 300);
    return () => clearTimeout(id);
  }, [emailSearch]);

  useEffect(() => {
    if (isDefinitelyUnauthenticated) router.push("/");
  }, [isDefinitelyUnauthenticated, router]);

  const fetchLabels = useCallback(() => {
    if (!hasAccount) return;
    setLabelsLoading(true);
    setFetchError(null);
    gmailApi.labels()
      .then(setLabels)
      .catch((e) => setFetchError(e.message))
      .finally(() => setLabelsLoading(false));
  }, [hasAccount]);

  useEffect(() => { fetchLabels(); }, [fetchLabels]);

  const syncStatus = isRunning
    ? "syncing"
    : job?.status === "completed" ? "synced"
    : job?.status === "failed" ? "error"
    : "idle";

  const handleSave = async (id: string | null, name: string, bg: string | null, text: string | null) => {
    if (id) {
      await gmailApi.updateLabel(id, {
        name,
        ...(bg && text ? { background_color: bg, text_color: text } : {}),
      });
    } else {
      await gmailApi.createLabel({
        name,
        ...(bg && text ? { background_color: bg, text_color: text } : {}),
      });
    }
    fetchLabels();
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(deleteTarget.id);
    try {
      await gmailApi.deleteLabel(deleteTarget.id);
      if (selectedLabel?.id === deleteTarget.id) setSelectedLabel(null);
      fetchLabels();
    } catch {
      showError("Failed to delete label — please try again.");
    } finally {
      setDeleting(null);
      setDeleteTarget(null);
    }
  };

  // Separate and sort labels
  const systemLabels = labels
    .filter((l) => l.type === "system")
    .sort((a, b) => {
      const ai = SYSTEM_ORDER.indexOf(a.id);
      const bi = SYSTEM_ORDER.indexOf(b.id);
      if (ai === -1 && bi === -1) return a.name.localeCompare(b.name);
      if (ai === -1) return 1;
      if (bi === -1) return -1;
      return ai - bi;
    });

  const userLabels = labels
    .filter((l) => l.type === "user")
    .sort((a, b) => a.name.localeCompare(b.name));

  const filterLabels = (list: Label[]) =>
    search ? list.filter((l) => l.name.toLowerCase().includes(search.toLowerCase())) : list;

  const filteredSystem = filterLabels(systemLabels);
  const filteredUser = filterLabels(userLabels);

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

        {!gmailAccount && outlookAccount ? (
          <main className="flex flex-1 flex-col items-center justify-center gap-4 px-6 py-20">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900">
              <Tag className="h-7 w-7 text-zinc-600" />
            </div>
            <div className="text-center">
              <h2 className="text-base font-semibold text-white">Labels are a Gmail feature</h2>
              <p className="mt-2 max-w-sm text-sm text-zinc-500">
                Labels are not available for Outlook accounts. Your Outlook folders can be managed from the{" "}
                <a
                  href="https://outlook.live.com/mail"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-indigo-400 underline hover:text-indigo-300"
                >
                  Outlook web app
                </a>
                .
              </p>
            </div>
          </main>
        ) : (
        <div className="flex flex-1 overflow-hidden">
          {/* Labels sidebar */}
          <div className="flex w-72 shrink-0 flex-col border-r border-zinc-800/80 overflow-hidden">
            <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
              <h1 className="text-sm font-semibold text-white">Labels</h1>
              <button
                onClick={() => { setEditTarget(null); setShowEdit(true); }}
                className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-400 hover:bg-zinc-800 hover:text-indigo-400 transition-colors"
                title="Create label"
              >
                <Plus className="h-4 w-4" />
              </button>
            </div>

            {/* Search */}
            <div className="px-3 py-2 border-b border-zinc-800/80">
              <div className="flex items-center gap-2 rounded-lg border border-zinc-700/60 bg-zinc-800/40 px-2.5 py-1.5">
                <Search className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search labels…"
                  className="flex-1 bg-transparent text-xs text-zinc-300 placeholder-zinc-500 outline-none"
                />
                {search && (
                  <button onClick={() => setSearch("")} className="text-zinc-500 hover:text-zinc-300">
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>
            </div>

            <div className="flex-1 overflow-y-auto py-2">
              {labelsLoading ? (
                <div className="flex items-center gap-2 px-4 py-3 text-xs text-zinc-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading…
                </div>
              ) : fetchError ? (
                <p className="px-4 py-3 text-xs text-red-400">{fetchError}</p>
              ) : (
                <>
                  {/* System labels */}
                  {filteredSystem.length > 0 && (
                    <div>
                      <p className="px-4 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-600">
                        System
                      </p>
                      {filteredSystem.map((label) => (
                        <LabelRow
                          key={label.id}
                          label={label}
                          isSelected={selectedLabel?.id === label.id}
                          onSelect={() => { setSelectedLabel(label); setEmailPage(1); setEmailFilter("All"); setEmailSort("newest"); }}
                          showActions={false}
                          deleting={deleting === label.id}
                        />
                      ))}
                    </div>
                  )}

                  {/* User labels */}
                  {filteredUser.length > 0 && (
                    <div className={filteredSystem.length > 0 ? "mt-2" : ""}>
                      <p className="px-4 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-600">
                        Custom ({filteredUser.length})
                      </p>
                      {filteredUser.map((label) => (
                        <LabelRow
                          key={label.id}
                          label={label}
                          isSelected={selectedLabel?.id === label.id}
                          onSelect={() => { setSelectedLabel(label); setEmailPage(1); setEmailFilter("All"); setEmailSort("newest"); }}
                          showActions
                          onEdit={() => { setEditTarget(label); setShowEdit(true); }}
                          onDelete={() => setDeleteTarget(label)}
                          deleting={deleting === label.id}
                        />
                      ))}
                    </div>
                  )}

                  {filteredSystem.length === 0 && filteredUser.length === 0 && (
                    <p className="px-4 py-3 text-xs text-zinc-600">No labels found.</p>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Email list panel */}
          <div className="flex flex-1 flex-col overflow-hidden">
            {selectedLabel ? (
              <div className="flex flex-1 flex-col overflow-hidden">
                <div className="flex items-center gap-3 border-b border-zinc-800/80 px-4 py-3">
                  <LabelColorDot color={selectedLabel.color} />
                  <span className="text-sm font-semibold text-white">
                    {selectedLabel.type === "system"
                      ? formatSystemName(selectedLabel.name)
                      : selectedLabel.name}
                  </span>
                  <span className="text-xs text-zinc-500">
                    {total.toLocaleString()} emails
                  </span>
                </div>
                <div className="flex-1 overflow-y-auto px-4 py-4">
                  <EmailTable
                    emails={emails}
                    total={total}
                    page={emailPage}
                    pages={pages}
                    onPageChange={setEmailPage}
                    onSearchChange={(s) => { setEmailSearch(s); setEmailPage(1); }}
                    onFilterChange={(f) => { setEmailFilter(f as "All" | "Unread" | "Starred"); setEmailPage(1); }}
                    activeFilter={emailFilter}
                    filterOptions={["All", "Unread", "Starred"] as const}
                    sort={emailSort}
                    onSortChange={(s) => { setEmailSort(s); setEmailPage(1); }}
                    isLoading={emailsLoading}
                    loadError={emailsError}
                    onRefresh={refetchEmails}
                  />
                </div>
              </div>
            ) : (
              <div className="flex flex-1 flex-col items-center justify-center gap-4 text-center px-8">
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900">
                  <Tag className="h-7 w-7 text-zinc-600" />
                </div>
                <div>
                  <p className="text-sm font-medium text-zinc-300">Select a label</p>
                  <p className="mt-1 text-xs text-zinc-600">
                    Click any label to view its emails
                  </p>
                </div>
                <button
                  onClick={() => { setEditTarget(null); setShowEdit(true); }}
                  className="mt-2 flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:bg-zinc-800 hover:text-white transition-colors"
                >
                  <Plus className="h-3.5 w-3.5" /> Create label
                </button>
              </div>
            )}
          </div>
        </div>
        )}
      </div>

      {showEdit && (
        <EditDialog
          label={editTarget}
          onClose={() => setShowEdit(false)}
          onSave={handleSave}
        />
      )}

      <ConfirmDialog
        open={!!deleteTarget}
        title={`Delete label "${deleteTarget?.name}"?`}
        description="This will permanently delete the label from Gmail. Emails with this label will not be deleted."
        confirmLabel="Delete label"
        destructive
        isLoading={deleting === deleteTarget?.id}
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

interface LabelRowProps {
  label: Label;
  isSelected: boolean;
  onSelect: () => void;
  showActions: boolean;
  onEdit?: () => void;
  onDelete?: () => void;
  deleting: boolean;
}

function LabelRow({ label, isSelected, onSelect, showActions, onEdit, onDelete, deleting }: LabelRowProps) {
  const [hovered, setHovered] = useState(false);

  return (
    <div
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className={cn(
        "flex w-full items-center transition-all",
        isSelected ? "bg-indigo-500/10" : "hover:bg-zinc-800/60",
      )}
    >
      {/* Main select button — spans the label name area */}
      <button
        type="button"
        onClick={onSelect}
        className={cn(
          "flex min-w-0 flex-1 items-center gap-2.5 px-3 py-1.5 text-left",
          isSelected ? "text-indigo-300" : "text-zinc-400 hover:text-zinc-200",
        )}
        aria-pressed={isSelected}
        aria-label={`Select label: ${label.type === "system" ? formatSystemName(label.name) : label.name}`}
      >
        <LabelColorDot color={label.color} size={8} />
        <span className="flex-1 truncate text-xs font-medium">
          {label.type === "system" ? formatSystemName(label.name) : label.name}
        </span>
        {label.count > 0 && !hovered && (
          <span className="text-[10px] text-zinc-600">{label.count.toLocaleString()}</span>
        )}
        {!showActions && (
          <ChevronRight className={cn("h-3 w-3 shrink-0", isSelected ? "text-indigo-400" : "text-zinc-700")} />
        )}
      </button>

      {/* Action buttons — siblings to the select button, never nested inside it */}
      {showActions && hovered && (
        <div className="flex shrink-0 items-center gap-0.5 pr-2">
          <button
            type="button"
            onClick={onEdit}
            className="rounded p-0.5 text-zinc-500 hover:bg-zinc-700 hover:text-zinc-200"
            aria-label={`Edit label ${label.name}`}
          >
            <Pencil className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={onDelete}
            disabled={deleting}
            className="rounded p-0.5 text-zinc-500 hover:bg-red-500/10 hover:text-red-400 disabled:opacity-50"
            aria-label={`Delete label ${label.name}`}
          >
            {deleting ? <Loader2 className="h-3 w-3 animate-spin" /> : <Trash2 className="h-3 w-3" />}
          </button>
        </div>
      )}
    </div>
  );
}

export default function LabelsPage() {
  return (
    <AccountProvider>
      <LabelsPageContent />
    </AccountProvider>
  );
}
