"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Loader2, Maximize2, Minimize2, Send, Sparkles, X } from "lucide-react";
import { emails as emailsApi, ai as aiApi } from "@/lib/api";
import { useToast } from "@/components/ui/toast";
import { invalidateAll } from "@/lib/syncEvents";
import { cn } from "@/lib/utils";
import type { EmailBodyResponse } from "@/types";

const TONE_BUTTONS = [
  { id: "professional", label: "Professional" },
  { id: "friendly", label: "Friendly" },
  { id: "formal", label: "Formal" },
  { id: "shorter", label: "Shorter" },
  { id: "expand", label: "Expand" },
  { id: "grammar", label: "Fix Grammar" },
] as const;

type ToneId = (typeof TONE_BUTTONS)[number]["id"];

interface ComposeState {
  to: string;
  cc: string;
  subject: string;
  body: string;
}

interface ComposeWindowProps {
  open: boolean;
  replyTo?: EmailBodyResponse | null;
  replyAll?: boolean;
  forwardOf?: EmailBodyResponse | null;
  onClose: () => void;
  onSent?: () => void;
}

export function ComposeWindow({ open, replyTo, replyAll, forwardOf, onClose, onSent }: ComposeWindowProps) {
  const { success: showSuccess } = useToast();
  const [state, setState] = useState<ComposeState>({
    to: "",
    cc: "",
    subject: "",
    body: "",
  });
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isExpanded, setIsExpanded] = useState(false);
  const [isDraftingAI, setIsDraftingAI] = useState(false);
  const [showCc, setShowCc] = useState(false);
  const [improvingTone, setImprovingTone] = useState<ToneId | null>(null);
  const [prevBody, setPrevBody] = useState<string | null>(null);
  const bodyRef = useRef<HTMLTextAreaElement>(null);

  const toRef = useRef<HTMLInputElement>(null);

  // Pre-fill for reply / reply-all
  useEffect(() => {
    if (!replyTo) return;
    const allTo = replyAll
      ? [replyTo.sender_email, ...replyTo.to].filter(Boolean).join(", ")
      : (replyTo.sender_email ?? "");
    const cc = replyAll ? replyTo.cc.join(", ") : "";
    setState({
      to: allTo,
      cc,
      subject: replyTo.subject?.startsWith("Re:")
        ? replyTo.subject
        : `Re: ${replyTo.subject ?? ""}`,
      body: "",
    });
    setShowCc(!!replyAll && replyTo.cc.length > 0);
    setTimeout(() => bodyRef.current?.focus(), 100);
  }, [replyTo, replyAll]);

  // Pre-fill for forward
  useEffect(() => {
    if (!forwardOf) return;
    const dateStr = forwardOf.date
      ? new Date(forwardOf.date).toLocaleString()
      : "";
    // Prefer plain text; if missing, strip HTML tags from HTML body; fall back to snippet.
    let bodyText = forwardOf.body_text;
    if (!bodyText && forwardOf.body_html) {
      const tmp = document.createElement("div");
      tmp.innerHTML = forwardOf.body_html;
      bodyText = tmp.innerText || tmp.textContent || "";
    }
    const quoted = [
      "---------- Forwarded message ----------",
      `From: ${forwardOf.sender_name ? `${forwardOf.sender_name} <${forwardOf.sender_email}>` : (forwardOf.sender_email ?? "")}`,
      dateStr ? `Date: ${dateStr}` : null,
      `Subject: ${forwardOf.subject ?? ""}`,
      forwardOf.to.length > 0 ? `To: ${forwardOf.to.join(", ")}` : null,
      "",
      bodyText ?? forwardOf.snippet ?? "",
    ]
      .filter((l) => l !== null)
      .join("\n");
    setState({
      to: "",
      cc: "",
      subject: forwardOf.subject?.startsWith("Fwd:")
        ? forwardOf.subject
        : `Fwd: ${forwardOf.subject ?? ""}`,
      body: quoted,
    });
    setShowCc(false);
    setTimeout(() => toRef.current?.focus(), 100);
  }, [forwardOf]);

  // Reset when opened fresh (no replyTo / forwardOf)
  useEffect(() => {
    if (open && !replyTo && !forwardOf) {
      setState({ to: "", cc: "", subject: "", body: "" });
      setError(null);
      setShowCc(false);
    }
  }, [open, replyTo, forwardOf]);

  const update = useCallback(
    <K extends keyof ComposeState>(key: K, value: ComposeState[K]) =>
      setState((prev) => ({ ...prev, [key]: value })),
    [],
  );

  const handleSend = useCallback(async () => {
    const toList = state.to
      .split(/[,;]/)
      .map((s) => s.trim())
      .filter(Boolean);

    if (toList.length === 0) {
      setError("Please enter at least one recipient.");
      return;
    }
    if (!state.subject.trim() && !state.body.trim()) {
      setError("Subject and body are both empty.");
      return;
    }

    setIsSending(true);
    setError(null);

    try {
      const ccList = state.cc
        .split(/[,;]/)
        .map((s) => s.trim())
        .filter(Boolean);

      const payload = {
        to: toList,
        cc: ccList,
        subject: state.subject,
        body: state.body,
        ...(replyTo
          ? {
              thread_id: replyTo.thread_id,
              // Use the RFC 2822 Message-ID header for correct In-Reply-To threading.
              // Falls back to gmail_message_id if header not available.
              in_reply_to: replyTo.message_id_header ?? replyTo.gmail_message_id ?? replyTo.id,
            }
          : {}),
      };

      if (replyTo) {
        await emailsApi.reply(replyTo.id, payload);
      } else {
        await emailsApi.send(payload);
      }
      showSuccess(replyTo ? "Reply sent" : forwardOf ? "Forwarded" : "Email sent");
      invalidateAll();
      onSent?.();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to send email.");
    } finally {
      setIsSending(false);
    }
  }, [state, replyTo, forwardOf, onClose, onSent, showSuccess]);

  const handleAIDraft = useCallback(async () => {
    if (!replyTo) return;
    setIsDraftingAI(true);
    try {
      const res = await aiApi.draftReply(replyTo.id, replyTo.body_text ?? undefined);
      update("body", res.draft);
      setTimeout(() => {
        bodyRef.current?.focus();
        const len = res.draft.length;
        bodyRef.current?.setSelectionRange(len, len);
      }, 50);
    } catch {
      setError("AI unavailable — make sure Ollama is running.");
    } finally {
      setIsDraftingAI(false);
    }
  }, [replyTo, update]);

  const handleImprove = useCallback(
    async (tone: ToneId) => {
      if (!state.body.trim() || improvingTone) return;
      const cursorPos = bodyRef.current?.selectionStart ?? null;
      setPrevBody(state.body);
      setImprovingTone(tone);
      setError(null);
      try {
        const res = await aiApi.improve(state.body, tone);
        update("body", res.improved);
        setTimeout(() => {
          if (!bodyRef.current) return;
          bodyRef.current.focus();
          const pos = cursorPos !== null ? Math.min(cursorPos, res.improved.length) : res.improved.length;
          bodyRef.current.setSelectionRange(pos, pos);
        }, 50);
      } catch {
        setError("AI unavailable — make sure Ollama is running.");
        setPrevBody(null);
      } finally {
        setImprovingTone(null);
      }
    },
    [state.body, improvingTone, update],
  );

  const title = forwardOf
    ? `Fwd: ${forwardOf.subject ?? "(no subject)"}`
    : replyTo
      ? `Re: ${replyTo.subject ?? "(no subject)"}`
      : "New Message";

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0, y: 20, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 20, scale: 0.97 }}
          transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
          className={cn(
            "fixed z-50 flex flex-col overflow-hidden rounded-t-2xl border border-zinc-800 bg-zinc-950 shadow-2xl transition-all duration-200",
            "inset-x-0 bottom-0 h-[85vh]",
            isExpanded
              ? "sm:inset-x-auto sm:left-1/2 sm:right-auto sm:h-[80vh] sm:w-[720px] sm:-translate-x-1/2"
              : "sm:inset-x-auto sm:left-auto sm:right-6 sm:h-[520px] sm:w-[540px]",
          )}
        >
          {/* Header */}
          <div className="flex h-11 shrink-0 items-center justify-between bg-zinc-900/80 px-4">
            <span className="max-w-[320px] truncate text-sm font-medium text-zinc-200">
              {title}
            </span>
            <div className="flex items-center gap-1">
              <button
                onClick={() => setIsExpanded((v) => !v)}
                className="rounded p-1.5 text-zinc-500 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
                title={isExpanded ? "Collapse" : "Expand"}
              >
                {isExpanded ? (
                  <Minimize2 className="h-3.5 w-3.5" />
                ) : (
                  <Maximize2 className="h-3.5 w-3.5" />
                )}
              </button>
              <button
                onClick={onClose}
                className="rounded p-1.5 text-zinc-500 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
                aria-label="Close"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Fields */}
          <div className="flex flex-col border-b border-zinc-800/60">
            <div className="flex items-center gap-2 border-b border-zinc-800/60 px-4 py-2">
              <span className="w-10 shrink-0 text-xs text-zinc-600">To</span>
              <input
                ref={toRef}
                type="text"
                value={state.to}
                onChange={(e) => update("to", e.target.value)}
                placeholder="recipient@example.com"
                className="flex-1 bg-transparent text-sm text-zinc-200 placeholder-zinc-700 outline-none"
              />
              {!showCc && (
                <button
                  onClick={() => setShowCc(true)}
                  className="text-xs text-zinc-600 hover:text-zinc-400"
                >
                  Cc
                </button>
              )}
            </div>

            {showCc && (
              <div className="flex items-center gap-2 border-b border-zinc-800/60 px-4 py-2">
                <span className="w-10 shrink-0 text-xs text-zinc-600">Cc</span>
                <input
                  type="text"
                  value={state.cc}
                  onChange={(e) => update("cc", e.target.value)}
                  placeholder="cc@example.com"
                  className="flex-1 bg-transparent text-sm text-zinc-200 placeholder-zinc-700 outline-none"
                />
              </div>
            )}

            <div className="flex items-center gap-2 px-4 py-2">
              <span className="w-10 shrink-0 text-xs text-zinc-600">Subject</span>
              <input
                type="text"
                value={state.subject}
                onChange={(e) => update("subject", e.target.value)}
                placeholder="Subject"
                className="flex-1 bg-transparent text-sm text-zinc-200 placeholder-zinc-700 outline-none"
              />
            </div>
          </div>

          {/* Body */}
          <textarea
            ref={bodyRef}
            value={state.body}
            onChange={(e) => update("body", e.target.value)}
            placeholder={forwardOf ? "Add a note…" : replyTo ? "Write your reply…" : "Write your message…"}
            disabled={!!improvingTone}
            className="flex-1 resize-none bg-transparent px-4 py-3 text-sm leading-relaxed text-zinc-200 placeholder-zinc-700 outline-none disabled:opacity-70"
          />

          {/* AI tone toolbar — appears when body has content */}
          <AnimatePresence>
            {state.body.trim() && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="overflow-hidden border-t border-zinc-800/40"
              >
                <div className="flex items-center gap-1 bg-zinc-950/50 px-3 py-1.5 flex-wrap">
                  <Sparkles className="h-3 w-3 shrink-0 text-indigo-400" />
                  {TONE_BUTTONS.map(({ id, label }) => (
                    <button
                      key={id}
                      onClick={() => handleImprove(id)}
                      disabled={!!improvingTone}
                      title={`AI: ${label}`}
                      className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition-all disabled:cursor-not-allowed ${
                        improvingTone === id
                          ? "bg-indigo-500/20 text-indigo-300"
                          : "text-zinc-500 hover:bg-indigo-500/10 hover:text-indigo-300 disabled:opacity-40"
                      }`}
                    >
                      {improvingTone === id ? (
                        <span className="flex items-center gap-1">
                          <Loader2 className="h-3 w-3 animate-spin" />
                          {label}
                        </span>
                      ) : (
                        label
                      )}
                    </button>
                  ))}
                  {prevBody && !improvingTone && (
                    <button
                      onClick={() => { update("body", prevBody); setPrevBody(null); }}
                      className="ml-auto rounded-md px-2 py-0.5 text-[11px] font-medium text-zinc-600 transition-colors hover:text-zinc-300"
                    >
                      Undo
                    </button>
                  )}
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Footer */}
          <div className="flex shrink-0 items-center justify-between border-t border-zinc-800/60 px-4 py-3">
            <div className="flex items-center gap-2">
              {error && <p className="text-xs text-red-400">{error}</p>}
            </div>
            <div className="flex items-center gap-2">
              {replyTo && !forwardOf && (
                <button
                  onClick={handleAIDraft}
                  disabled={isDraftingAI}
                  className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-indigo-400 transition-colors hover:bg-indigo-500/10 disabled:opacity-50"
                >
                  {isDraftingAI ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                  AI Draft
                </button>
              )}
              <button
                onClick={handleSend}
                disabled={isSending}
                className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-indigo-500 disabled:opacity-50"
              >
                {isSending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Send className="h-3.5 w-3.5" />
                )}
                Send
              </button>
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
