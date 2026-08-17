"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  Archive,
  ChevronDown,
  Download,
  ExternalLink,
  Eye,
  File,
  FileSpreadsheet,
  FileText,
  Forward,
  Image as ImageIcon,
  Loader2,
  Mail,
  MailOpen,
  MessageSquare,
  Maximize2,
  Paperclip,
  RefreshCw,
  Reply,
  ReplyAll,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Trash2,
  X,
} from "lucide-react";

import { cn, formatRelativeTime } from "@/lib/utils";
import { ai as aiApi } from "@/lib/api";
import { useToast } from "@/components/ui/toast";
import { ThreadViewer } from "@/components/dashboard/ThreadViewer";
import { useEmailBody } from "@/hooks/useEmailBody";
import { useEmailThread } from "@/hooks/useEmailThread";
import type { AttachmentInfo, BulkAction, Email, EmailBodyResponse } from "@/types";

const API_BASE = "/api/v1";

type ViewMode = "body" | "thread";

// ─── helpers ──────────────────────────────────────────────────────────────────

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function isHtmlEffectivelyEmpty(html: string | null | undefined): boolean {
  if (!html) return true;
  // Strip tags, decode common whitespace entities, check for visible text
  const stripped = html
    .replace(/<style[^>]*>[\s\S]*?<\/style>/gi, "")
    .replace(/<script[^>]*>[\s\S]*?<\/script>/gi, "")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&#160;/gi, " ")
    .replace(/\s+/g, " ")
    .trim();
  return stripped.length === 0;
}

function buildAttachmentUrl(emailId: string, attId: string, mimeType: string): string {
  const params = new URLSearchParams({ mime_type: mimeType });
  return `${API_BASE}/emails/${emailId}/attachment/${attId}?${params.toString()}`;
}

function getMimeIcon(mimeType: string): React.ElementType {
  if (mimeType.startsWith("image/")) return ImageIcon;
  if (mimeType === "application/pdf" || mimeType.includes("pdf")) return FileText;
  if (mimeType.includes("spreadsheet") || mimeType.includes("excel") || mimeType.includes("csv")) return FileSpreadsheet;
  if (mimeType.startsWith("text/")) return FileText;
  return File;
}

function getMimeLabel(mimeType: string): string {
  if (mimeType.startsWith("image/")) return mimeType.replace("image/", "").toUpperCase();
  if (mimeType === "application/pdf") return "PDF";
  if (mimeType.includes("spreadsheet") || mimeType.includes("excel")) return "Excel";
  if (mimeType.includes("word") || mimeType.includes("msword")) return "Word";
  if (mimeType.startsWith("text/plain")) return "TXT";
  if (mimeType.startsWith("text/html")) return "HTML";
  if (mimeType.includes("zip") || mimeType.includes("compressed")) return "ZIP";
  return mimeType.split("/")[1]?.toUpperCase() ?? "FILE";
}

// ─── sub-components ───────────────────────────────────────────────────────────

// Render emails like Gmail: light-themed content area regardless of app theme.
// Email authors design for white backgrounds — dark mode adaptation would break layouts.
const EMAIL_IFRAME_CSS = `
  html,body{margin:0;padding:16px;font-family:system-ui,-apple-system,'Segoe UI',Arial,sans-serif;font-size:14px;line-height:1.6;color:#1f1f1f;background:#ffffff;word-break:break-word;-webkit-text-size-adjust:100%;overflow-x:auto}
  a{color:#1558d6;text-decoration:none}a:hover{text-decoration:underline}
  img{max-width:100%;height:auto;display:inline-block;border:0;outline:0}
  table{border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt}
  td,th{vertical-align:top;padding:0;word-break:break-word}
  blockquote{margin:8px 0 8px 16px;padding-left:12px;border-left:3px solid #d0d0d0;color:#606060}
  pre,code{font-family:ui-monospace,monospace;font-size:13px;background:#f5f5f5;padding:2px 4px;border-radius:3px}
  hr{border:none;border-top:1px solid #e0e0e0;margin:12px 0}
  h1,h2,h3,h4,h5,h6{font-weight:600;margin:12px 0 6px}
  p{margin:0 0 8px}
  div[style*="display:none"],span[style*="display:none"]{display:none!important}
  .ExternalClass,.ExternalClass p,.ExternalClass span,.ExternalClass font,.ExternalClass td,.ExternalClass div{line-height:100%}
  .ReadMsgBody,.ExternalClass{width:100%}
`.trim();

function SenderBubble({ name, email }: { name: string | null; email: string | null }) {
  const display = name || email || "Unknown";
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-sm font-bold text-white">
        {display[0]?.toUpperCase() ?? "?"}
      </div>
      <div className="min-w-0">
        {name && <p className="text-sm font-semibold text-zinc-100">{name}</p>}
        <p className="text-xs text-zinc-500">{email}</p>
      </div>
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div className="flex gap-2 text-xs">
      <span className="w-12 shrink-0 text-zinc-600">{label}</span>
      <span className="min-w-0 truncate text-zinc-400">{value}</span>
    </div>
  );
}

function AISummaryButton({ emailId }: { emailId: string }) {
  const [summary, setSummary] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { error: showError } = useToast();

  const run = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await aiApi.summarize(emailId);
      setSummary(res.summary);
    } catch {
      const msg = "AI unavailable — make sure Ollama is running.";
      setError(msg);
      showError(msg);
    } finally {
      setIsLoading(false);
    }
  }, [emailId, showError]);

  if (summary) {
    return (
      <div className="rounded-xl border border-indigo-500/20 bg-indigo-500/5 p-3">
        <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-indigo-400">
          AI Summary
        </p>
        <p className="text-xs leading-relaxed text-zinc-300">{summary}</p>
      </div>
    );
  }

  return (
    <button
      onClick={run}
      disabled={isLoading}
      className="flex items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/50 px-3 py-2 text-xs text-zinc-500 transition-colors hover:border-indigo-500/30 hover:text-indigo-400 disabled:opacity-50"
    >
      {isLoading ? (
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
      ) : (
        <Sparkles className="h-3.5 w-3.5 text-indigo-400" />
      )}
      {error ?? (isLoading ? "Summarizing…" : "Summarize with AI")}
    </button>
  );
}

function AttachmentCard({ att, emailId }: { att: AttachmentInfo; emailId: string }) {
  const [previewOpen, setPreviewOpen] = useState(false);
  const url = buildAttachmentUrl(emailId, att.id, att.mime_type);
  const isImage = att.mime_type.startsWith("image/");
  const isPdf = att.mime_type === "application/pdf" || att.mime_type.includes("pdf");
  const canPreview = isImage || isPdf;
  const MimeIcon = getMimeIcon(att.mime_type);
  const mimeLabel = getMimeLabel(att.mime_type);

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-zinc-800 bg-zinc-900/60 p-3 min-w-[180px] max-w-[240px]">
      {/* File info */}
      <div className="flex items-start gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-zinc-800">
          <MimeIcon className="h-4 w-4 text-zinc-400" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-medium text-zinc-200" title={att.name}>
            {att.name}
          </p>
          <p className="text-[10px] text-zinc-600">
            {mimeLabel} · {formatBytes(att.size)}
          </p>
        </div>
      </div>

      {/* Inline image preview */}
      <AnimatePresence>
        {previewOpen && isImage && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="overflow-hidden"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={url}
              alt={att.name}
              className="max-h-48 w-full rounded-lg object-contain bg-zinc-800"
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).style.display = "none";
              }}
            />
          </motion.div>
        )}
      </AnimatePresence>

      {/* Actions */}
      <div className="flex gap-1.5">
        {canPreview && (
          <button
            onClick={() => {
              if (isImage) {
                setPreviewOpen((v) => !v);
              } else {
                window.open(url, "_blank", "noopener,noreferrer");
              }
            }}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-700/60 bg-zinc-800/60 px-2.5 py-1.5 text-[11px] font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:text-indigo-400"
          >
            <Eye className="h-3 w-3" />
            {isImage ? (previewOpen ? "Hide" : "Preview") : "View"}
          </button>
        )}
        <a
          href={url}
          download={att.name}
          className="flex items-center gap-1.5 rounded-lg border border-zinc-700/60 bg-zinc-800/60 px-2.5 py-1.5 text-[11px] font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:text-indigo-400"
        >
          <Download className="h-3 w-3" />
          Download
        </a>
      </div>
    </div>
  );
}

function BodySkeleton() {
  return (
    <div className="flex flex-col gap-4 animate-pulse">
      <div className="flex items-center gap-2.5">
        <div className="h-9 w-9 rounded-full bg-zinc-800" />
        <div className="flex flex-col gap-1.5">
          <div className="h-3 w-32 rounded bg-zinc-800" />
          <div className="h-2.5 w-20 rounded bg-zinc-800/60" />
        </div>
      </div>
      <div className="h-8 w-36 rounded-xl bg-zinc-800/60" />
      <div className="flex flex-col gap-2 rounded-xl border border-zinc-800/60 bg-zinc-900/40 p-4">
        <div className="h-2.5 w-full rounded bg-zinc-800/70" />
        <div className="h-2.5 w-4/5 rounded bg-zinc-800/70" />
        <div className="h-2.5 w-3/5 rounded bg-zinc-800/70" />
        <div className="h-2.5 w-full rounded bg-zinc-800/70 mt-2" />
        <div className="h-2.5 w-2/3 rounded bg-zinc-800/70" />
        <div className="h-2.5 w-4/5 rounded bg-zinc-800/70" />
      </div>
    </div>
  );
}

function NoContentState({ body }: { body: EmailBodyResponse }) {
  return (
    <div className="flex flex-col items-center gap-4 rounded-xl border border-zinc-800/60 bg-zinc-900/30 px-6 py-10 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-zinc-800/80">
        <Mail className="h-5 w-5 text-zinc-500" />
      </div>
      <div>
        <p className="text-sm font-medium text-zinc-400">No preview available for this email.</p>
        <p className="mt-1 text-xs text-zinc-600">
          The message has no readable content — it may use an unsupported MIME type or contain only attachments.
        </p>
      </div>
      {/* Still show meta */}
      <div className="w-full max-w-xs text-left space-y-1.5 rounded-lg border border-zinc-800 bg-zinc-900/60 px-4 py-3">
        {body.sender_name && (
          <div className="flex gap-2 text-xs">
            <span className="w-12 shrink-0 text-zinc-600">From</span>
            <span className="text-zinc-400">{body.sender_name}</span>
          </div>
        )}
        {body.sender_email && (
          <div className="flex gap-2 text-xs">
            <span className="w-12 shrink-0 text-zinc-600">Email</span>
            <span className="text-zinc-400">{body.sender_email}</span>
          </div>
        )}
        {body.subject && (
          <div className="flex gap-2 text-xs">
            <span className="w-12 shrink-0 text-zinc-600">Subject</span>
            <span className="text-zinc-400">{body.subject}</span>
          </div>
        )}
        {body.date && (
          <div className="flex gap-2 text-xs">
            <span className="w-12 shrink-0 text-zinc-600">Date</span>
            <span className="text-zinc-400">{formatRelativeTime(new Date(body.date))}</span>
          </div>
        )}
      </div>
    </div>
  );
}

function EmailBody({
  body,
  onReply,
  onReplyAll,
  onForward,
}: {
  body: EmailBodyResponse;
  onReply: (body: EmailBodyResponse) => void;
  onReplyAll: (body: EmailBodyResponse) => void;
  onForward: (body: EmailBodyResponse) => void;
}) {
  const [showMeta, setShowMeta] = useState(false);
  const [iframeHeight, setIframeHeight] = useState(480);
  const [iframeBlank, setIframeBlank] = useState(false);
  const iframeRef = useRef<HTMLIFrameElement>(null);

  // Determine what to render
  const htmlIsEmpty = isHtmlEffectivelyEmpty(body.body_html);
  const hasText = !!body.body_text?.trim();
  // Use HTML unless it appears empty; fall back to plaintext; fall back to empty state
  const renderMode: "html" | "text" | "empty" = (() => {
    if (!htmlIsEmpty && !iframeBlank) return "html";
    if (hasText) return "text";
    return "empty";
  })();

  return (
    <div className="flex flex-col gap-4">
      {/* Sender + meta */}
      <div className="flex flex-col gap-2.5">
        <div className="flex items-start justify-between gap-2">
          <SenderBubble name={body.sender_name} email={body.sender_email} />
          <div className="flex shrink-0 flex-col items-end gap-1">
            <span className="text-xs text-zinc-500">
              {body.date ? formatRelativeTime(new Date(body.date)) : ""}
            </span>
            <button
              onClick={() => setShowMeta((v) => !v)}
              className="flex items-center gap-1 text-[10px] text-zinc-600 hover:text-zinc-400"
            >
              {showMeta ? "less" : "details"}
              <ChevronDown
                className={cn("h-2.5 w-2.5 transition-transform", showMeta && "rotate-180")}
              />
            </button>
          </div>
        </div>

        <AnimatePresence>
          {showMeta && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.15 }}
              className="overflow-hidden"
            >
              <div className="flex flex-col gap-1 rounded-lg border border-zinc-800/60 bg-zinc-900/40 px-3 py-2">
                <MetaRow label="To" value={body.to.join(", ")} />
                {body.cc.length > 0 && <MetaRow label="Cc" value={body.cc.join(", ")} />}
                {body.reply_to && <MetaRow label="Reply-To" value={body.reply_to} />}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* AI summary */}
      <AISummaryButton emailId={body.id} />

      {/* Body */}
      {renderMode === "html" && (
        <div className="overflow-hidden rounded-xl border border-zinc-800/60 bg-white">
          <iframe
            ref={iframeRef}
            srcDoc={`<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>${EMAIL_IFRAME_CSS}</style></head><body>${body.body_html}</body></html>`}
            sandbox="allow-same-origin"
            style={{ height: iframeHeight, minHeight: 200, maxHeight: 4000 }}
            className="w-full rounded-xl border-0 transition-[height] duration-150"
            title="Email body"
            onLoad={() => {
              try {
                const doc = iframeRef.current?.contentDocument;
                if (doc) {
                  const h = doc.documentElement.scrollHeight || doc.body?.scrollHeight || 0;
                  if (h <= 10 && hasText) {
                    // Iframe rendered blank — fall back to plaintext
                    setIframeBlank(true);
                  } else if (h > 0) {
                    setIframeHeight(Math.min(h + 24, 4000));
                  }
                }
              } catch {
                // Cross-origin sandbox — keep default height
              }
            }}
            onError={() => {
              if (hasText) setIframeBlank(true);
            }}
          />
        </div>
      )}

      {renderMode === "text" && (
        <div className="overflow-hidden rounded-xl border border-zinc-800/60 bg-zinc-950/60">
          <pre className="whitespace-pre-wrap break-words p-4 text-xs leading-relaxed text-zinc-300">
            {body.body_text}
          </pre>
        </div>
      )}

      {renderMode === "empty" && <NoContentState body={body} />}

      {/* Attachments */}
      {body.attachments.length > 0 && (
        <div>
          <p className="mb-2.5 text-xs font-medium text-zinc-500">
            <Paperclip className="mr-1 inline h-3 w-3" />
            {body.attachments.length} attachment{body.attachments.length !== 1 ? "s" : ""}
          </p>
          <div className="flex flex-wrap gap-2">
            {body.attachments.map((att) => (
              <AttachmentCard
                key={att.id}
                att={att}
                emailId={body.id}
              />
            ))}
          </div>
        </div>
      )}

      {/* Reply bar */}
      <div className="flex flex-wrap gap-2 border-t border-zinc-800/60 pt-3">
        <button
          onClick={() => onReply(body)}
          className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2 text-xs font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-400"
        >
          <Reply className="h-3.5 w-3.5" />
          Reply
        </button>
        {(body.to.length > 0 || body.cc.length > 0) && (
          <button
            onClick={() => onReplyAll(body)}
            className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2 text-xs font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-400"
          >
            <ReplyAll className="h-3.5 w-3.5" />
            Reply All
          </button>
        )}
        <button
          onClick={() => onForward(body)}
          className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2 text-xs font-medium text-zinc-400 transition-colors hover:border-indigo-500/30 hover:bg-indigo-500/5 hover:text-indigo-400"
        >
          <Forward className="h-3.5 w-3.5" />
          Forward
        </button>
      </div>
    </div>
  );
}

// ─── EmailViewer ──────────────────────────────────────────────────────────────

interface EmailViewerProps {
  email: Email | null;
  onClose: () => void;
  onAction: (id: string, action: BulkAction) => Promise<void>;
  onStarToggle: (id: string, starred: boolean) => void;
  onReply: (email: EmailBodyResponse) => void;
  onReplyAll: (email: EmailBodyResponse) => void;
  onForward: (email: EmailBodyResponse) => void;
}

export function EmailViewer({
  email,
  onClose,
  onAction,
  onStarToggle,
  onReply,
  onReplyAll,
  onForward,
}: EmailViewerProps) {
  const [viewMode, setViewMode] = useState<ViewMode>("body");
  const { body, isLoading: bodyLoading, error: bodyError, refetch } = useEmailBody(email?.id ?? null);
  const { thread, isLoading: threadLoading, error: threadError } = useEmailThread(
    viewMode === "thread" ? email?.id ?? null : null,
  );
  const { success: showSuccess, error: showError } = useToast();
  const [isActionLoading, setIsActionLoading] = useState(false);

  // Reset view mode when email changes
  useEffect(() => {
    setViewMode("body");
  }, [email?.id]);

  const handlePopOut = useCallback(() => {
    if (!body?.body_html) return;
    const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${body.subject ?? "Email"}</title><style>${EMAIL_IFRAME_CSS}</style></head><body>${body.body_html}</body></html>`;
    const blob = new Blob([html], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const w = window.open(url, "_blank");
    if (w) setTimeout(() => URL.revokeObjectURL(url), 5000);
  }, [body]);

  const handleAction = useCallback(
    async (action: BulkAction) => {
      if (!email || isActionLoading) return;
      setIsActionLoading(true);
      try {
        await onAction(email.id, action);
        onClose();
        const labels: Record<string, string> = {
          archive: "Archived",
          trash: "Moved to trash",
          mark_read: "Marked as read",
          mark_unread: "Marked as unread",
          star: "Starred",
          unstar: "Unstarred",
          delete: "Deleted",
          spam: "Marked as spam",
          not_spam: "Moved to inbox",
        };
        if (labels[action]) showSuccess(labels[action]);
      } catch {
        showError("Action failed — please try again.");
      } finally {
        setIsActionLoading(false);
      }
    },
    [email, isActionLoading, onAction, onClose, showSuccess, showError],
  );

  // Keyboard shortcuts
  useEffect(() => {
    if (!email) return;
    const handler = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "IFRAME") return;
      switch (e.key) {
        case "Escape": onClose(); break;
        case "e": handleAction("archive"); break;
        case "#": handleAction("trash"); break;
        case "s": onStarToggle(email.id, !email.is_starred); break;
        case "r": handleAction("mark_read"); break;
        case "u": handleAction("mark_unread"); break;
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [email, onClose, handleAction, onStarToggle]);

  const hasThread = body !== null;
  const isThreaded = (thread?.messages.length ?? 0) > 1;

  return (
    <AnimatePresence>
      {email && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="fixed inset-0 z-40 bg-black/50 backdrop-blur-sm"
            onClick={onClose}
          />

          {/* Panel */}
          <motion.aside
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
            className="fixed right-0 top-0 z-50 flex h-full w-full max-w-[800px] flex-col border-l border-zinc-800 bg-zinc-950 shadow-2xl"
          >
            {/* Top toolbar */}
            <div className="flex h-13 shrink-0 items-center justify-between border-b border-zinc-800 px-4 py-2.5">
              <div className="flex items-center gap-0.5">
                <button
                  onClick={() => handleAction("archive")}
                  disabled={isActionLoading}
                  className="rounded-lg p-2 text-zinc-500 transition-colors hover:bg-zinc-800/80 hover:text-zinc-200 disabled:cursor-not-allowed disabled:opacity-40"
                  title="Archive (e)"
                >
                  {isActionLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Archive className="h-4 w-4" />}
                </button>
                <button
                  onClick={() => handleAction("trash")}
                  disabled={isActionLoading}
                  className="rounded-lg p-2 text-zinc-500 transition-colors hover:bg-zinc-800/80 hover:text-red-400 disabled:cursor-not-allowed disabled:opacity-40"
                  title="Trash (#)"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
                <button
                  onClick={() => {
                    if (email && !isActionLoading) onStarToggle(email.id, !email.is_starred);
                  }}
                  disabled={isActionLoading}
                  className="rounded-lg p-2 text-zinc-500 transition-colors hover:bg-zinc-800/80 hover:text-amber-400 disabled:cursor-not-allowed disabled:opacity-40"
                  title={email?.is_starred ? "Unstar (s)" : "Star (s)"}
                >
                  <Star
                    className="h-4 w-4"
                    fill={email?.is_starred ? "#f59e0b" : "none"}
                    color={email?.is_starred ? "#f59e0b" : undefined}
                    strokeWidth={email?.is_starred ? 0 : 2}
                  />
                </button>
                <button
                  onClick={() =>
                    handleAction(email?.is_read ? "mark_unread" : "mark_read")
                  }
                  disabled={isActionLoading}
                  className="rounded-lg p-2 text-zinc-500 transition-colors hover:bg-zinc-800/80 hover:text-zinc-200 disabled:cursor-not-allowed disabled:opacity-40"
                  title={email?.is_read ? "Mark unread (u)" : "Mark read (r)"}
                >
                  {email?.is_read ? (
                    <MailOpen className="h-4 w-4" />
                  ) : (
                    <Mail className="h-4 w-4" />
                  )}
                </button>
                {email?.label_ids?.includes("SPAM") ? (
                  <button
                    onClick={() => handleAction("not_spam")}
                    disabled={isActionLoading}
                    className="rounded-lg p-2 text-zinc-500 transition-colors hover:bg-zinc-800/80 hover:text-green-400 disabled:cursor-not-allowed disabled:opacity-40"
                    title="Not spam — move to inbox"
                  >
                    <ShieldCheck className="h-4 w-4" />
                  </button>
                ) : (
                  <button
                    onClick={() => handleAction("spam")}
                    disabled={isActionLoading}
                    className="rounded-lg p-2 text-zinc-500 transition-colors hover:bg-zinc-800/80 hover:text-amber-400 disabled:cursor-not-allowed disabled:opacity-40"
                    title="Report spam"
                  >
                    <ShieldAlert className="h-4 w-4" />
                  </button>
                )}
                {body && (
                  <>
                    <div className="mx-2 h-4 w-px bg-zinc-800" />
                    <button
                      onClick={() => onReply(body)}
                      className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:bg-indigo-500/10 hover:text-indigo-400"
                      title="Reply (r)"
                    >
                      <Reply className="h-3.5 w-3.5" />
                      Reply
                    </button>
                    {(body.to.length > 0 || body.cc.length > 0) && (
                      <button
                        onClick={() => onReplyAll(body)}
                        className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:bg-indigo-500/10 hover:text-indigo-400"
                        title="Reply All"
                      >
                        <ReplyAll className="h-3.5 w-3.5" />
                        Reply All
                      </button>
                    )}
                    <button
                      onClick={() => onForward(body)}
                      className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:bg-indigo-500/10 hover:text-indigo-400"
                      title="Forward"
                    >
                      <Forward className="h-3.5 w-3.5" />
                      Forward
                    </button>
                  </>
                )}
              </div>
              <div className="flex items-center gap-1">
                {body?.body_html && (
                  <button
                    onClick={handlePopOut}
                    className="rounded-lg p-2 text-zinc-600 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
                    title="Pop out email"
                  >
                    <Maximize2 className="h-4 w-4" />
                  </button>
                )}
                {email?.gmail_account_id && (
                  <a
                    href={`https://mail.google.com/mail/u/0/#inbox/${email.gmail_message_id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-lg p-2 text-zinc-600 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
                    title="Open in Gmail"
                  >
                    <ExternalLink className="h-4 w-4" />
                  </a>
                )}
                {email?.outlook_account_id && (
                  <a
                    href="https://outlook.live.com/mail/inbox"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-lg p-2 text-zinc-600 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
                    title="Open in Outlook"
                  >
                    <ExternalLink className="h-4 w-4" />
                  </a>
                )}
                <button
                  onClick={onClose}
                  className="rounded-lg p-2 text-zinc-600 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
                  aria-label="Close (Esc)"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Subject + view mode tabs */}
            <div className="border-b border-zinc-800 px-6 pt-4 pb-0">
              <h2 className="mb-3 text-base font-semibold leading-snug text-white">
                {email?.subject || "(no subject)"}
              </h2>

              {hasThread && (
                <div className="flex gap-0">
                  <button
                    onClick={() => setViewMode("body")}
                    className={cn(
                      "border-b-2 pb-2.5 pr-4 text-xs font-medium transition-colors",
                      viewMode === "body"
                        ? "border-indigo-500 text-indigo-400"
                        : "border-transparent text-zinc-500 hover:text-zinc-300",
                    )}
                  >
                    Email
                  </button>
                  <button
                    onClick={() => setViewMode("thread")}
                    className={cn(
                      "flex items-center gap-1.5 border-b-2 pb-2.5 pl-4 text-xs font-medium transition-colors",
                      viewMode === "thread"
                        ? "border-indigo-500 text-indigo-400"
                        : "border-transparent text-zinc-500 hover:text-zinc-300",
                    )}
                  >
                    <MessageSquare className="h-3 w-3" />
                    Thread
                    {isThreaded && (
                      <span className="rounded-full bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-500">
                        {thread?.messages.length}
                      </span>
                    )}
                  </button>
                </div>
              )}
            </div>

            {/* Content */}
            <div className="flex-1 overflow-y-auto px-6 py-5">
              {viewMode === "body" && (
                <>
                  {bodyLoading && <BodySkeleton />}

                  {bodyError && !bodyLoading && (
                    <div className="flex flex-col items-center gap-3 rounded-xl border border-red-500/20 bg-red-500/5 p-6 text-center">
                      <AlertCircle className="h-8 w-8 text-red-400/70" />
                      <div>
                        <p className="text-sm font-medium text-red-400">Failed to load email</p>
                        <p className="mt-0.5 text-xs text-red-400/70">{bodyError}</p>
                      </div>
                      <button
                        onClick={refetch}
                        className="flex items-center gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-1.5 text-xs font-medium text-red-400 transition-colors hover:bg-red-500/20"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Try again
                      </button>
                    </div>
                  )}

                  {body && !bodyLoading && (
                    <EmailBody
                      body={body}
                      onReply={onReply}
                      onReplyAll={onReplyAll}
                      onForward={onForward}
                    />
                  )}
                </>
              )}

              {viewMode === "thread" && (
                <ThreadViewer
                  thread={thread}
                  isLoading={threadLoading}
                  error={threadError}
                  currentMessageId={email?.gmail_message_id ?? null}
                />
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
