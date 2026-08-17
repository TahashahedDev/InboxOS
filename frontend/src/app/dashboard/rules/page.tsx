"use client";

import { useState, useCallback, useEffect } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  CheckCircle,
  Clock,
  Loader2,
  Play,
  Plus,
  Power,
  Trash2,
  Zap,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { TopBar } from "@/components/dashboard/TopBar";
import { RuleEditorDialog } from "@/components/dashboard/RuleEditor";
import { ConfirmDialog } from "@/components/ui/dialog";
import { useAuth } from "@/hooks/useAuth";
import { useRules } from "@/hooks/useRules";
import { useSync } from "@/hooks/useSync";
import { useToast } from "@/components/ui/toast";
import type { Rule, RuleCreate, RuleRunResponse } from "@/types";
import { AccountProvider, useAccountContext } from "@/context/AccountContext";
import { CommandPalette } from "@/components/ui/CommandPalette";

const ACTION_LABELS: Record<string, string> = {
  archive: "Archive",
  unarchive: "Move to Inbox",
  trash: "Trash",
  mark_read: "Mark read",
  mark_unread: "Mark unread",
  star: "Star",
  unstar: "Unstar",
  label: "Apply label",
  unlabel: "Remove label",
};

function conditionSummary(conditions: Rule["conditions"], matchMode: "all" | "any"): string {
  if (!conditions.length) return "No conditions";
  const parts = conditions.map((c) => `${c.field} ${c.operator} "${c.value}"`);
  return parts.slice(0, 2).join(` ${matchMode === "all" ? "AND" : "OR"} `) +
    (parts.length > 2 ? ` + ${parts.length - 2} more` : "");
}

function actionSummary(actions: Rule["actions"]): string {
  return actions
    .map((a) => ACTION_LABELS[a.type] ?? a.type)
    .join(", ");
}

function RunResultBanner({
  result,
  onDismiss,
}: {
  result: RuleRunResponse;
  onDismiss: () => void;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      className={cn(
        "flex items-center gap-3 rounded-xl border px-4 py-3 text-sm",
        result.dry_run
          ? "border-indigo-500/20 bg-indigo-500/10 text-indigo-300"
          : "border-emerald-500/20 bg-emerald-500/10 text-emerald-300",
      )}
    >
      <CheckCircle className="h-4 w-4 shrink-0" />
      <span>
        {result.dry_run
          ? `Preview: ${result.matched} email${result.matched !== 1 ? "s" : ""} would be affected.`
          : `Applied to ${result.applied} email${result.applied !== 1 ? "s" : ""}.`}
      </span>
      <button onClick={onDismiss} className="ml-auto text-xs opacity-60 hover:opacity-100">
        Dismiss
      </button>
    </motion.div>
  );
}

function RuleCard({
  rule,
  onEdit,
  onToggle,
  onDelete,
  onRun,
}: {
  rule: Rule;
  onEdit: () => void;
  onToggle: () => void;
  onDelete: () => void;
  onRun: (dryRun: boolean) => void;
}) {
  const [isRunning, setIsRunning] = useState(false);
  const [showRunMenu, setShowRunMenu] = useState(false);

  const handleRun = async (dryRun: boolean) => {
    setShowRunMenu(false);
    setIsRunning(true);
    try {
      await onRun(dryRun);
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.97 }}
      className={cn(
        "group relative rounded-xl border bg-zinc-900/60 p-4 transition-colors",
        rule.is_enabled
          ? "border-zinc-800 hover:border-zinc-700"
          : "border-zinc-800/50 opacity-60",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="truncate font-medium text-zinc-200">{rule.name}</span>
            <span
              className={cn(
                "shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-medium",
                rule.is_enabled
                  ? "bg-emerald-500/15 text-emerald-400"
                  : "bg-zinc-700/50 text-zinc-500",
              )}
            >
              {rule.is_enabled ? "Active" : "Disabled"}
            </span>
          </div>
          <p className="mt-1 truncate text-xs text-zinc-500">
            IF {conditionSummary(rule.conditions, rule.match_mode)}
          </p>
          <p className="truncate text-xs text-zinc-600">
            THEN {actionSummary(rule.actions)}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100">
          {/* Run */}
          <div className="relative">
            <button
              onClick={() => setShowRunMenu((v) => !v)}
              disabled={isRunning}
              className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-800 hover:text-indigo-400 disabled:opacity-50"
              title="Run rule"
            >
              {isRunning ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
            </button>
            <AnimatePresence>
              {showRunMenu && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setShowRunMenu(false)} />
                  <motion.div
                    initial={{ opacity: 0, scale: 0.95, y: 4 }}
                    animate={{ opacity: 1, scale: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.95, y: 4 }}
                    transition={{ duration: 0.1 }}
                    className="absolute right-0 top-8 z-20 w-44 overflow-hidden rounded-xl border border-zinc-700 bg-zinc-900 shadow-xl"
                  >
                    <button
                      onClick={() => handleRun(true)}
                      className="flex w-full items-center gap-2 px-3 py-2 text-xs text-zinc-300 hover:bg-zinc-800"
                    >
                      Preview (dry run)
                    </button>
                    <button
                      onClick={() => handleRun(false)}
                      className="flex w-full items-center gap-2 px-3 py-2 text-xs text-emerald-400 hover:bg-zinc-800"
                    >
                      Apply now
                    </button>
                  </motion.div>
                </>
              )}
            </AnimatePresence>
          </div>

          {/* Edit */}
          <button
            onClick={onEdit}
            className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"
            title="Edit rule"
          >
            <Zap className="h-3.5 w-3.5" />
          </button>

          {/* Toggle */}
          <button
            onClick={onToggle}
            className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"
            title={rule.is_enabled ? "Disable rule" : "Enable rule"}
          >
            <Power className="h-3.5 w-3.5" />
          </button>

          {/* Delete */}
          <button
            onClick={onDelete}
            className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 hover:bg-red-500/15 hover:text-red-400"
            title="Delete rule"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Meta */}
      <div className="mt-3 flex items-center gap-3 border-t border-zinc-800/60 pt-2.5 text-[11px] text-zinc-600">
        <span>{rule.conditions.length} condition{rule.conditions.length !== 1 ? "s" : ""}</span>
        <span>·</span>
        <span>{rule.actions.length} action{rule.actions.length !== 1 ? "s" : ""}</span>
        {rule.run_count > 0 && (
          <>
            <span>·</span>
            <span className="flex items-center gap-1">
              <Clock className="h-3 w-3" />
              Run {rule.run_count}×
            </span>
          </>
        )}
      </div>
    </motion.div>
  );
}

function RulesPageContent() {
  const { user, gmailAccount, outlookAccount, accounts, logout } = useAuth();
  const { setAccounts } = useAccountContext();
  const accountsKey = accounts.map((a) => a.id).join(",");
  useEffect(() => {
    setAccounts(accounts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountsKey, setAccounts]);
  const { rules, isLoading, error, create, update, toggle, remove, run } = useRules();
  const t = useToast();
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
  const startSync = useCallback(async (force?: boolean) => {
    if (gmailAccount) await startGmailSync(force);
    if (outlookAccount) await startOutlookSync(force);
  }, [gmailAccount, outlookAccount, startGmailSync, startOutlookSync]);

  const [paletteOpen, setPaletteOpen] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<Rule | undefined>();
  const [runResult, setRunResult] = useState<RuleRunResponse | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Rule | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const hasAccount = !!(gmailAccount ?? outlookAccount);

  const syncStatus = isRunning
    ? "syncing"
    : job?.status === "completed" ? "synced"
    : job?.status === "failed" ? "error"
    : "idle";

  const openCreate = () => {
    setEditTarget(undefined);
    setEditorOpen(true);
  };

  const openEdit = (rule: Rule) => {
    setEditTarget(rule);
    setEditorOpen(true);
  };

  const handleSave = async (body: RuleCreate) => {
    if (editTarget) {
      await update(editTarget.id, body);
      t.success("Rule saved");
    } else {
      await create(body);
      t.success("Rule created");
    }
  };

  const handleDelete = useCallback((rule: Rule) => {
    setDeleteTarget(rule);
  }, []);

  const confirmDelete = useCallback(async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    try {
      await remove(deleteTarget.id);
      t.success("Rule deleted");
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  }, [deleteTarget, remove, t]);

  const handleRun = async (id: string, dryRun: boolean) => {
    const result = await run(id, dryRun);
    setRunResult(result);
  };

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

        <main className="flex-1 overflow-y-auto px-6 py-5">
          <div className="mb-5 flex items-center justify-between">
            <div>
              <h1 className="text-xl font-bold text-white">Rules</h1>
              <p className="mt-0.5 text-sm text-zinc-500">
                Automate actions on incoming email based on conditions
              </p>
            </div>
            <button
              onClick={openCreate}
              className="flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
            >
              <Plus className="h-4 w-4" />
              New rule
            </button>
          </div>

          {/* Run result banner */}
          <AnimatePresence>
            {runResult && (
              <div className="mb-4">
                <RunResultBanner result={runResult} onDismiss={() => setRunResult(null)} />
              </div>
            )}
          </AnimatePresence>

          {!gmailAccount && !isLoading ? (
            <div className="flex flex-col items-center justify-center gap-4 py-20">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900">
                <Zap className="h-7 w-7 text-zinc-600" />
              </div>
              <div className="text-center">
                <p className="font-medium text-zinc-300">Gmail required</p>
                <p className="mt-1 max-w-xs text-sm text-zinc-600">
                  Rules are currently only supported for Gmail accounts. Connect a Gmail account in Settings to use this feature.
                </p>
              </div>
            </div>
          ) : isLoading ? (
            <div className="flex items-center justify-center py-20">
              <Loader2 className="h-6 w-6 animate-spin text-zinc-600" />
            </div>
          ) : error ? (
            <p className="py-10 text-center text-sm text-red-400">{error}</p>
          ) : rules.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-4 py-20">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900">
                <Zap className="h-7 w-7 text-zinc-600" />
              </div>
              <div className="text-center">
                <p className="font-medium text-zinc-300">No rules yet</p>
                <p className="mt-1 text-sm text-zinc-600">
                  Create your first rule to automate inbox actions
                </p>
              </div>
              <button
                onClick={openCreate}
                className="flex items-center gap-2 rounded-xl border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:border-zinc-600 hover:text-zinc-200"
              >
                <Plus className="h-4 w-4" />
                Create a rule
              </button>
            </div>
          ) : (
            <div className="grid gap-3">
              <AnimatePresence mode="popLayout">
                {rules.map((rule) => (
                  <RuleCard
                    key={rule.id}
                    rule={rule}
                    onEdit={() => openEdit(rule)}
                    onToggle={() => {
                      toggle(rule.id, !rule.is_enabled)
                        .then(() => t.success(rule.is_enabled ? "Rule disabled" : "Rule enabled"))
                        .catch(() => t.error("Failed to update rule"));
                    }}
                    onDelete={() => handleDelete(rule)}
                    onRun={(dryRun) => handleRun(rule.id, dryRun)}
                  />
                ))}
              </AnimatePresence>
            </div>
          )}
        </main>
      </div>

      <RuleEditorDialog
        open={editorOpen}
        initial={editTarget}
        onSave={handleSave}
        onClose={() => setEditorOpen(false)}
      />

      <ConfirmDialog
        open={!!deleteTarget}
        title={`Delete rule "${deleteTarget?.name}"?`}
        description="This rule will be permanently deleted and will no longer run automatically."
        confirmLabel="Delete rule"
        destructive
        isLoading={isDeleting}
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

export default function RulesPage() {
  return (
    <AccountProvider>
      <RulesPageContent />
    </AccountProvider>
  );
}
