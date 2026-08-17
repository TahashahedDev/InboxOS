"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, Loader2, MessageSquare } from "lucide-react";
import { cn, decodeHtmlEntities, formatRelativeTime } from "@/lib/utils";
import type { ThreadMessageOut, ThreadResponse } from "@/types";

function SenderAvatar({ name, email }: { name: string | null; email: string | null }) {
  const display = name || email || "?";
  return (
    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-zinc-700 to-zinc-800 text-xs font-bold text-zinc-300">
      {display[0]?.toUpperCase() ?? "?"}
    </div>
  );
}

function ThreadMessage({
  msg,
  defaultExpanded,
}: {
  msg: ThreadMessageOut;
  defaultExpanded: boolean;
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const fromDisplay = msg.sender_name || msg.sender_email || "Unknown";
  const dateDisplay = msg.date ? formatRelativeTime(new Date(msg.date)) : "";
  const isUnread = !msg.is_read;

  return (
    <div
      className={cn(
        "rounded-xl border transition-colors",
        expanded ? "border-zinc-700/60 bg-zinc-900/40" : "border-zinc-800/40 bg-transparent",
        isUnread && !expanded && "border-zinc-700/40",
      )}
    >
      {/* Header — always visible */}
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center gap-3 px-4 py-3 text-left"
      >
        <SenderAvatar name={msg.sender_name} email={msg.sender_email} />
        <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
          <div className="min-w-0">
            <span
              className={cn(
                "text-sm",
                isUnread ? "font-semibold text-zinc-100" : "font-medium text-zinc-300",
              )}
            >
              {fromDisplay}
            </span>
            {!expanded && (
              <p className="truncate text-xs text-zinc-600">{decodeHtmlEntities(msg.snippet)}</p>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <span className="text-xs text-zinc-600">{dateDisplay}</span>
            <ChevronDown
              className={cn(
                "h-3.5 w-3.5 shrink-0 text-zinc-600 transition-transform",
                expanded && "rotate-180",
              )}
            />
          </div>
        </div>
      </button>

      {/* Body */}
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="overflow-hidden"
          >
            <div className="border-t border-zinc-800/60 px-4 pb-4 pt-3">
              {msg.body_html ? (
                <div className="overflow-hidden rounded-lg bg-white">
                  <iframe
                    srcDoc={`<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>html,body{margin:0;padding:12px;font-family:system-ui,-apple-system,Arial,sans-serif;font-size:14px;line-height:1.5;color:#1f1f1f;background:#ffffff;word-break:break-word;overflow-x:auto}a{color:#1558d6;text-decoration:none}img{max-width:100%;height:auto;border:0}table{border-collapse:collapse}td,th{vertical-align:top;padding:0}blockquote{margin:8px 0 8px 16px;padding-left:12px;border-left:3px solid #d0d0d0;color:#606060}p{margin:0 0 6px}div[style*="display:none"],span[style*="display:none"]{display:none!important}</style></head><body>${msg.body_html}</body></html>`}
                    sandbox="allow-same-origin"
                    className="h-[400px] w-full rounded-lg border-0"
                    title={`Message from ${fromDisplay}`}
                  />
                </div>
              ) : (
                <pre className="whitespace-pre-wrap break-words text-xs leading-relaxed text-zinc-300">
                  {msg.body_text || "(empty)"}
                </pre>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

interface ThreadViewerProps {
  thread: ThreadResponse | null;
  isLoading: boolean;
  error: string | null;
  currentMessageId: string | null;
}

export function ThreadViewer({ thread, isLoading, error, currentMessageId }: ThreadViewerProps) {
  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
        {error}
      </div>
    );
  }

  if (!thread || thread.messages.length === 0) return null;

  const hasMultiple = thread.messages.length > 1;

  return (
    <div className="flex flex-col gap-2">
      {hasMultiple && (
        <div className="flex items-center gap-2 pb-1">
          <MessageSquare className="h-3.5 w-3.5 text-zinc-600" />
          <span className="text-xs text-zinc-600">
            {thread.messages.length} messages in this thread
          </span>
        </div>
      )}

      {thread.messages.map((msg, i) => {
        const isCurrent = msg.gmail_message_id === currentMessageId;
        const defaultExpanded = i === thread.messages.length - 1 || isCurrent;
        return (
          <ThreadMessage
            key={msg.gmail_message_id}
            msg={msg}
            defaultExpanded={defaultExpanded}
          />
        );
      })}
    </div>
  );
}
