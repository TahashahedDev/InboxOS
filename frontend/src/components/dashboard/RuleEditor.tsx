"use client";

import { useCallback, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Minus, Plus, X } from "lucide-react";
import { cn } from "@/lib/utils";
import type {
  ConditionField,
  ConditionOperator,
  Rule,
  RuleAction,
  RuleActionType,
  RuleCondition,
  RuleCreate,
} from "@/types";

interface RuleEditorProps {
  initial?: Rule;
  onSave: (body: RuleCreate) => Promise<void>;
  onCancel: () => void;
}

const FIELD_LABELS: Record<ConditionField, string> = {
  sender: "Sender",
  domain: "Sender domain",
  subject: "Subject",
  snippet: "Body preview",
  label: "Label",
};

const OPERATOR_LABELS: Record<ConditionOperator, string> = {
  contains: "contains",
  not_contains: "does not contain",
  equals: "equals",
  not_equals: "does not equal",
  starts_with: "starts with",
  ends_with: "ends with",
  matches_regex: "matches regex",
};

const ACTION_LABELS: Record<RuleActionType, string> = {
  archive: "Archive",
  unarchive: "Move to Inbox",
  trash: "Move to Trash",
  mark_read: "Mark as Read",
  mark_unread: "Mark as Unread",
  star: "Star",
  unstar: "Unstar",
  label: "Apply Label",
  unlabel: "Remove Label",
};

const FIELDS = Object.keys(FIELD_LABELS) as ConditionField[];
const OPERATORS = Object.keys(OPERATOR_LABELS) as ConditionOperator[];
const ACTIONS = Object.keys(ACTION_LABELS) as RuleActionType[];

function emptyCondition(): RuleCondition {
  return { field: "sender", operator: "contains", value: "" };
}

function emptyAction(): RuleAction {
  return { type: "archive" };
}

function Select<T extends string>({
  value,
  options,
  labels,
  onChange,
  className,
}: {
  value: T;
  options: T[];
  labels: Record<T, string>;
  onChange: (v: T) => void;
  className?: string;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value as T)}
      className={cn(
        "rounded-lg border border-zinc-700 bg-zinc-800 px-2.5 py-1.5 text-sm text-zinc-200",
        "focus:border-indigo-500 focus:outline-none",
        className,
      )}
    >
      {options.map((o) => (
        <option key={o} value={o}>
          {labels[o]}
        </option>
      ))}
    </select>
  );
}

export function RuleEditor({ initial, onSave, onCancel }: RuleEditorProps) {
  const [name, setName] = useState(initial?.name ?? "");
  const [matchMode, setMatchMode] = useState<"all" | "any">(initial?.match_mode ?? "all");
  const [priority, setPriority] = useState(initial?.priority ?? 0);
  const [conditions, setConditions] = useState<RuleCondition[]>(
    initial?.conditions.length ? (initial.conditions as RuleCondition[]) : [emptyCondition()],
  );
  const [actions, setActions] = useState<RuleAction[]>(
    initial?.actions.length ? (initial.actions as RuleAction[]) : [emptyAction()],
  );
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const updateCondition = useCallback(
    (i: number, patch: Partial<RuleCondition>) =>
      setConditions((prev) => prev.map((c, idx) => (idx === i ? { ...c, ...patch } : c))),
    [],
  );
  const addCondition = () => setConditions((prev) => [...prev, emptyCondition()]);
  const removeCondition = (i: number) =>
    setConditions((prev) => prev.filter((_, idx) => idx !== i));

  const updateAction = useCallback(
    (i: number, patch: Partial<RuleAction>) =>
      setActions((prev) => prev.map((a, idx) => (idx === i ? { ...a, ...patch } : a))),
    [],
  );
  const addAction = () => setActions((prev) => [...prev, emptyAction()]);
  const removeAction = (i: number) => setActions((prev) => prev.filter((_, idx) => idx !== i));

  const handleSave = async () => {
    if (!name.trim()) {
      setSaveError("Rule name is required.");
      return;
    }
    if (conditions.some((c) => !c.value.trim())) {
      setSaveError("All conditions must have a value.");
      return;
    }
    setIsSaving(true);
    setSaveError(null);
    try {
      await onSave({ name: name.trim(), match_mode: matchMode, conditions, actions, priority });
    } catch {
      setSaveError("Failed to save rule. Please try again.");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-5">
      {/* Name + Priority */}
      <div className="flex gap-3">
        <div className="flex-1">
          <label className="mb-1.5 block text-xs font-medium text-zinc-400">Rule name</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Archive newsletters"
            className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-sm text-zinc-200 placeholder:text-zinc-600 focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div className="w-24">
          <label className="mb-1.5 block text-xs font-medium text-zinc-400">
            Priority
            <span className="ml-1 text-zinc-600">(0–1000)</span>
          </label>
          <input
            type="number"
            min={0}
            max={1000}
            value={priority}
            onChange={(e) => setPriority(Math.max(0, Math.min(1000, Number(e.target.value))))}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-sm text-zinc-200 focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>

      {/* Conditions */}
      <div>
        <div className="mb-2 flex items-center gap-2">
          <span className="text-xs font-medium text-zinc-400">When</span>
          <select
            value={matchMode}
            onChange={(e) => setMatchMode(e.target.value as "all" | "any")}
            className="rounded-md border border-zinc-700 bg-zinc-800 px-2 py-1 text-xs text-zinc-300 focus:border-indigo-500 focus:outline-none"
          >
            <option value="all">ALL</option>
            <option value="any">ANY</option>
          </select>
          <span className="text-xs font-medium text-zinc-400">of these conditions match:</span>
        </div>

        <div className="space-y-2">
          <AnimatePresence initial={false}>
            {conditions.map((cond, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                transition={{ duration: 0.15 }}
                className="flex items-center gap-2"
              >
                <Select
                  value={cond.field}
                  options={FIELDS}
                  labels={FIELD_LABELS}
                  onChange={(v) => updateCondition(i, { field: v })}
                />
                <Select
                  value={cond.operator}
                  options={OPERATORS}
                  labels={OPERATOR_LABELS}
                  onChange={(v) => updateCondition(i, { operator: v })}
                />
                <input
                  type="text"
                  value={cond.value}
                  onChange={(e) => updateCondition(i, { value: e.target.value })}
                  placeholder="value"
                  className="min-w-0 flex-1 rounded-lg border border-zinc-700 bg-zinc-800 px-2.5 py-1.5 text-sm text-zinc-200 placeholder:text-zinc-600 focus:border-indigo-500 focus:outline-none"
                />
                {conditions.length > 1 && (
                  <button
                    onClick={() => removeCondition(i)}
                    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-zinc-500 hover:bg-zinc-800 hover:text-red-400"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                )}
              </motion.div>
            ))}
          </AnimatePresence>
        </div>

        <button
          onClick={addCondition}
          className="mt-2 flex items-center gap-1.5 text-xs text-indigo-400 hover:text-indigo-300"
        >
          <Plus className="h-3.5 w-3.5" /> Add condition
        </button>
      </div>

      {/* Actions */}
      <div>
        <span className="mb-2 block text-xs font-medium text-zinc-400">Then do:</span>
        <div className="space-y-2">
          <AnimatePresence initial={false}>
            {actions.map((action, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                transition={{ duration: 0.15 }}
                className="flex items-center gap-2"
              >
                <Select
                  value={action.type}
                  options={ACTIONS}
                  labels={ACTION_LABELS}
                  onChange={(v) => updateAction(i, { type: v, params: {} })}
                  className="flex-1"
                />
                {(action.type === "label" || action.type === "unlabel") && (
                  <input
                    type="text"
                    value={action.params?.label_id ?? ""}
                    onChange={(e) =>
                      updateAction(i, { params: { label_id: e.target.value } })
                    }
                    placeholder="Label ID"
                    className="min-w-0 flex-1 rounded-lg border border-zinc-700 bg-zinc-800 px-2.5 py-1.5 text-sm text-zinc-200 placeholder:text-zinc-600 focus:border-indigo-500 focus:outline-none"
                  />
                )}
                {actions.length > 1 && (
                  <button
                    onClick={() => removeAction(i)}
                    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-zinc-500 hover:bg-zinc-800 hover:text-red-400"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                )}
              </motion.div>
            ))}
          </AnimatePresence>
        </div>

        <button
          onClick={addAction}
          className="mt-2 flex items-center gap-1.5 text-xs text-indigo-400 hover:text-indigo-300"
        >
          <Plus className="h-3.5 w-3.5" /> Add action
        </button>
      </div>

      {/* Error */}
      {saveError && (
        <p className="rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {saveError}
        </p>
      )}

      {/* Footer */}
      <div className="flex justify-end gap-2 border-t border-zinc-800 pt-4">
        <button
          onClick={onCancel}
          disabled={isSaving}
          className="rounded-lg px-4 py-2 text-sm text-zinc-400 hover:text-zinc-200 disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          onClick={handleSave}
          disabled={isSaving}
          className="flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {isSaving ? "Saving…" : initial ? "Save changes" : "Create rule"}
        </button>
      </div>
    </div>
  );
}

export function RuleEditorDialog({
  open,
  initial,
  onSave,
  onClose,
}: {
  open: boolean;
  initial?: Rule;
  onSave: (body: RuleCreate) => Promise<void>;
  onClose: () => void;
}) {
  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.97, y: 8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: 8 }}
            transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
            className="fixed inset-x-0 top-[10vh] z-50 mx-auto w-full max-w-2xl rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl"
          >
            <div className="mb-5 flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">
                {initial ? "Edit rule" : "New rule"}
              </h2>
              <button
                onClick={onClose}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <RuleEditor
              initial={initial}
              onSave={async (body) => {
                await onSave(body);
                onClose();
              }}
              onCancel={onClose}
            />
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
