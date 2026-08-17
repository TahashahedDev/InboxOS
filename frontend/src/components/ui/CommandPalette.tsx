"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Inbox,
  LayoutDashboard,
  Mail,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  Tag,
  Zap,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface Command {
  id: string;
  label: string;
  description?: string;
  icon: React.FC<{ className?: string }>;
  shortcut?: string;
  group: string;
  action: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onSync?: () => void;
  onCompose?: () => void;
}

export function CommandPalette({ open, onClose, onSync, onCompose }: CommandPaletteProps) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const navigate = useCallback(
    (path: string) => {
      router.push(path);
      onClose();
    },
    [router, onClose],
  );

  const COMMANDS: Command[] = [
    {
      id: "dashboard",
      label: "Dashboard",
      description: "Go to main dashboard",
      icon: LayoutDashboard,
      group: "Navigation",
      action: () => navigate("/dashboard"),
    },
    {
      id: "inbox",
      label: "Inbox",
      description: "View your inbox",
      icon: Inbox,
      group: "Navigation",
      action: () => navigate("/dashboard/inbox"),
    },
    {
      id: "labels",
      label: "Labels",
      description: "Manage email labels",
      icon: Tag,
      group: "Navigation",
      action: () => navigate("/dashboard/labels"),
    },
    {
      id: "rules",
      label: "Rules",
      description: "Manage automation rules",
      icon: Zap,
      group: "Navigation",
      action: () => navigate("/dashboard/rules"),
    },
    {
      id: "ai",
      label: "AI Assistant",
      description: "AI-powered email tools",
      icon: Sparkles,
      group: "Navigation",
      action: () => navigate("/dashboard/ai"),
    },
    {
      id: "settings",
      label: "Settings",
      description: "Account & preferences",
      icon: Settings,
      group: "Navigation",
      action: () => navigate("/dashboard/settings"),
    },
    ...(onCompose
      ? [
          {
            id: "compose",
            label: "Compose New Email",
            description: "Write a new email",
            icon: Mail,
            shortcut: "C",
            group: "Actions",
            action: () => {
              onCompose();
              onClose();
            },
          },
        ]
      : []),
    ...(onSync
      ? [
          {
            id: "sync",
            label: "Sync inbox",
            description: "Sync latest emails",
            icon: RefreshCw,
            group: "Actions",
            action: () => {
              onSync();
              onClose();
            },
          },
        ]
      : []),
  ];

  const filtered = query.trim()
    ? COMMANDS.filter(
        (cmd) =>
          cmd.label.toLowerCase().includes(query.toLowerCase()) ||
          cmd.description?.toLowerCase().includes(query.toLowerCase()),
      )
    : COMMANDS;

  const grouped = filtered.reduce<Record<string, Command[]>>((acc, cmd) => {
    acc[cmd.group] = [...(acc[cmd.group] ?? []), cmd];
    return acc;
  }, {});

  // Flatten for keyboard navigation
  const flat = Object.values(grouped).flat();

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const executeActive = useCallback(() => {
    flat[activeIndex]?.action();
  }, [flat, activeIndex]);

  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((i) => Math.min(i + 1, flat.length - 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((i) => Math.max(i - 1, 0));
      } else if (e.key === "Enter") {
        e.preventDefault();
        executeActive();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, flat, executeActive, onClose]);

  // Scroll active item into view
  useEffect(() => {
    const el = listRef.current?.querySelector(`[data-index="${activeIndex}"]`);
    el?.scrollIntoView({ block: "nearest" });
  }, [activeIndex]);

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.12 }}
            className="fixed inset-0 z-[60] bg-black/60 backdrop-blur-sm"
            onClick={onClose}
          />

          {/* Palette */}
          <div className="fixed inset-0 z-[61] flex items-start justify-center pt-[20vh]">
            <motion.div
              initial={{ opacity: 0, scale: 0.97, y: -8 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.97, y: -8 }}
              transition={{ duration: 0.15, ease: [0.22, 1, 0.36, 1] }}
              className="w-full max-w-lg overflow-hidden rounded-2xl border border-zinc-700/60 bg-zinc-900 shadow-2xl shadow-black/60"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Search input */}
              <div className="flex items-center gap-3 border-b border-zinc-800 px-4 py-3.5">
                <Search className="h-4 w-4 shrink-0 text-zinc-500" />
                <input
                  ref={inputRef}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search commands…"
                  className="flex-1 bg-transparent text-sm text-zinc-100 placeholder-zinc-600 outline-none"
                />
                <kbd className="rounded border border-zinc-700 bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-500">
                  ESC
                </kbd>
              </div>

              {/* Results */}
              <div ref={listRef} className="max-h-80 overflow-y-auto py-2">
                {flat.length === 0 ? (
                  <p className="py-8 text-center text-sm text-zinc-600">No commands found</p>
                ) : (
                  Object.entries(grouped).map(([group, cmds]) => {
                    let groupOffset = 0;
                    for (const [g, arr] of Object.entries(grouped)) {
                      if (g === group) break;
                      groupOffset += arr.length;
                    }
                    return (
                      <div key={group}>
                        <p className="px-4 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-zinc-600">
                          {group}
                        </p>
                        {cmds.map((cmd, localIdx) => {
                          const globalIdx = groupOffset + localIdx;
                          const isActive = globalIdx === activeIndex;
                          return (
                            <button
                              key={cmd.id}
                              data-index={globalIdx}
                              onClick={cmd.action}
                              onMouseEnter={() => setActiveIndex(globalIdx)}
                              className={cn(
                                "flex w-full items-center gap-3 px-4 py-2.5 text-left transition-colors",
                                isActive ? "bg-indigo-500/10" : "hover:bg-zinc-800/60",
                              )}
                            >
                              <div
                                className={cn(
                                  "flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border",
                                  isActive
                                    ? "border-indigo-500/30 bg-indigo-500/10 text-indigo-400"
                                    : "border-zinc-800 bg-zinc-800/50 text-zinc-500",
                                )}
                              >
                                <cmd.icon className="h-3.5 w-3.5" />
                              </div>
                              <div className="min-w-0 flex-1">
                                <p
                                  className={cn(
                                    "text-sm font-medium",
                                    isActive ? "text-indigo-300" : "text-zinc-300",
                                  )}
                                >
                                  {cmd.label}
                                </p>
                                {cmd.description && (
                                  <p className="truncate text-xs text-zinc-600">
                                    {cmd.description}
                                  </p>
                                )}
                              </div>
                              {cmd.shortcut && (
                                <kbd className="shrink-0 rounded border border-zinc-700 bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-500">
                                  {cmd.shortcut}
                                </kbd>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    );
                  })
                )}
              </div>

              {/* Footer hint */}
              <div className="flex items-center justify-between border-t border-zinc-800 px-4 py-2">
                <div className="flex items-center gap-3 text-[10px] text-zinc-600">
                  <span>↑↓ navigate</span>
                  <span>↵ select</span>
                  <span>esc close</span>
                </div>
                <span className="text-[10px] text-zinc-700">InboxOS</span>
              </div>
            </motion.div>
          </div>
        </>
      )}
    </AnimatePresence>
  );
}
