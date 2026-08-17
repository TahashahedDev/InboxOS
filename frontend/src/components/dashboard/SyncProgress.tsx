"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Circle, Loader2, RefreshCw, XCircle } from "lucide-react";
import type { SyncJob } from "@/types";

interface SyncProgressProps {
  job: SyncJob | null;
  isRunning: boolean;
  onStartSync: () => Promise<void>;
  error: string | null;
}

type StepStatus = "completed" | "active" | "pending" | "failed";

interface Step {
  label: string;
  status: StepStatus;
}

function buildSteps(job: SyncJob): Step[] {
  const isDone = job.status === "completed";
  const isFailed = job.status === "failed";
  const isIncremental = job.sync_type === "incremental";
  const processed = job.processed_messages;
  const total = job.total_messages;

  // Which step index is currently active?
  let activeIdx: number;
  if (isDone || isFailed) {
    activeIdx = 99;
  } else if (job.status === "pending") {
    activeIdx = 0;
  } else if (isIncremental) {
    if (total === null) activeIdx = 1;
    else if (total === 0 || processed >= total) activeIdx = 3;
    else activeIdx = 2;
  } else {
    if (total === null) activeIdx = 1;
    else activeIdx = 2;
  }

  const stepStatus = (idx: number): StepStatus => {
    if (isFailed && idx === activeIdx) return "failed";
    if (isDone || idx < activeIdx) return "completed";
    if (idx === activeIdx) return "active";
    return "pending";
  };

  if (isIncremental) {
    const downloadLabel =
      total === null
        ? "Downloading new emails"
        : total === 0
        ? "No new changes"
        : processed > 0
        ? `Downloading new emails — ${processed.toLocaleString()} / ${total.toLocaleString()}`
        : "Downloading new emails";

    return [
      { label: "Connecting to mail server", status: stepStatus(0) },
      { label: "Reading inbox history", status: stepStatus(1) },
      { label: downloadLabel, status: stepStatus(2) },
      { label: isDone ? "Inbox refreshed" : "Refreshing inbox", status: stepStatus(3) },
    ];
  }

  const downloadLabel =
    total === null
      ? "Syncing emails"
      : processed > 0
      ? `Syncing emails — ${processed.toLocaleString()} / ${total.toLocaleString()}`
      : "Syncing emails";

  const finalLabel =
    isDone && total !== null ? `Indexed ${total.toLocaleString()} emails` : "Finalizing";

  return [
    { label: "Connecting to mail server", status: stepStatus(0) },
    { label: "Collecting message IDs", status: stepStatus(1) },
    { label: downloadLabel, status: stepStatus(2) },
    { label: finalLabel, status: stepStatus(3) },
  ];
}

function StepIcon({ status }: { status: StepStatus }) {
  switch (status) {
    case "completed":
      return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />;
    case "active":
      return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-indigo-400" />;
    case "failed":
      return <XCircle className="h-3.5 w-3.5 shrink-0 text-red-400" />;
    default:
      return <Circle className="h-3.5 w-3.5 shrink-0 text-zinc-700" />;
  }
}

const STEP_TEXT: Record<StepStatus, string> = {
  completed: "text-zinc-400",
  active: "text-zinc-200",
  failed: "text-red-400",
  pending: "text-zinc-600",
};

export function SyncProgress({ job, isRunning, onStartSync, error }: SyncProgressProps) {
  const isCompleted = job?.status === "completed";
  const isFailed = job?.status === "failed";
  const showSteps = !!(job && (isRunning || isCompleted || isFailed));
  const steps = job ? buildSteps(job) : null;

  const headerLabel = isRunning
    ? job?.sync_type === "incremental"
      ? "Checking for new emails…"
      : "Syncing your inbox…"
    : isCompleted
    ? "Sync complete"
    : isFailed
    ? "Sync failed"
    : "Email sync";

  return (
    <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/60">
      {/* Header row */}
      <div className="flex items-center justify-between px-4 py-3">
        <div className="flex items-center gap-2">
          {isRunning ? (
            <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
          ) : isCompleted ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          ) : isFailed ? (
            <XCircle className="h-4 w-4 text-red-400" />
          ) : (
            <RefreshCw className="h-4 w-4 text-zinc-400" />
          )}
          <span className="text-sm font-medium text-zinc-200">{headerLabel}</span>
        </div>
        {!isRunning && (
          <button
            onClick={onStartSync}
            className="flex items-center gap-1 text-xs text-indigo-400 transition-colors hover:text-indigo-300"
          >
            <RefreshCw className="h-3 w-3" />
            {job ? "Re-sync" : "Start sync"}
          </button>
        )}
      </div>

      {/* Phase checklist */}
      <AnimatePresence>
        {showSteps && steps && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="overflow-hidden border-t border-zinc-800/60"
          >
            <ul className="space-y-1.5 px-4 py-3">
              {steps.map((step, i) => (
                <li key={i} className="flex items-center gap-2.5">
                  <StepIcon status={step.status} />
                  <span className={`text-xs leading-snug transition-colors ${STEP_TEXT[step.status]}`}>
                    {step.label}
                  </span>
                </li>
              ))}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Error detail */}
      {(error || (isFailed && job?.error_message)) && (
        <p className="border-t border-zinc-800/60 px-4 pb-3 pt-0 text-xs text-red-400">
          {error ?? job?.error_message}
        </p>
      )}
    </div>
  );
}
