export interface User {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  created_at: string;
}

export interface GmailAccount {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  is_active: boolean;
  gmail_history_id: string | null;
  last_full_sync_at: string | null;
  created_at: string;
}

export interface OutlookAccount {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  is_active: boolean;
  delta_token: string | null;
  last_full_sync_at: string | null;
  created_at: string;
}

export interface ConnectedAccount {
  id: string;
  provider: "gmail" | "outlook";
  email: string;
  display_name: string | null;
}

export interface MeResponse {
  user: User;
  gmail_account: GmailAccount | null;
  outlook_account: OutlookAccount | null;
  accounts: ConnectedAccount[];
}

export interface GmailProfile {
  email_address: string;
  messages_total: number;
  threads_total: number;
  history_id: string;
}

export interface LabelColor {
  backgroundColor: string;
  textColor: string;
}

export interface Label {
  id: string;
  name: string;
  type: "system" | "user";
  color: LabelColor | null;
  count: number;
}

export interface LabelCreateRequest {
  name: string;
  background_color?: string;
  text_color?: string;
}

export interface LabelUpdateRequest {
  name?: string;
  background_color?: string;
  text_color?: string;
}

export interface AuthURLResponse {
  url: string;
}

export interface Email {
  id: string;
  /** Provider message ID — stores Outlook message IDs for Outlook emails despite the field name */
  gmail_message_id: string;
  thread_id: string;
  subject: string | null;
  sender_name: string | null;
  sender_email: string | null;
  recipients: string[];
  snippet: string;
  label_ids: string[];
  date: number | null;  // Unix ms
  is_read: boolean;
  is_starred: boolean;
  is_inbox: boolean;
  is_important: boolean;
  gmail_account_id: string | null;
  outlook_account_id: string | null;
  provider: "gmail" | "outlook";
}

export interface EmailListResponse {
  emails: Email[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface EmailStats {
  total: number;
  unread: number;
  starred: number;
  inbox: number;
  important: number;
  promotions: number;
  social: number;
  updates: number;
  spam: number;
  trash: number;
  // Smart categories
  jobs: number;
  finance: number;
  travel: number;
  newsletters: number;
}

export interface SyncJob {
  id: string;
  sync_type: string;
  status: "pending" | "running" | "completed" | "failed";
  total_messages: number | null;
  processed_messages: number;
  progress_pct: number;
  started_at: number | null;
  completed_at: number | null;
  error_message: string | null;
}

export interface SyncStatusResponse {
  job: SyncJob | null;
}

export interface StartSyncResponse {
  job_id: string;
  status: string;
  message: string;
}

export type SyncStatus = "synced" | "syncing" | "error" | "idle";

export type BulkAction =
  | "archive"
  | "unarchive"
  | "trash"
  | "restore_trash"
  | "delete"
  | "mark_read"
  | "mark_unread"
  | "star"
  | "unstar"
  | "spam"
  | "not_spam"
  | "apply_label"
  | "remove_label";

export interface BulkActionResponse {
  affected: number;
  action: string;
  failed?: number;
}

// ---------------------------------------------------------------------------
// Rules
// ---------------------------------------------------------------------------

export type ConditionField = "sender" | "domain" | "subject" | "snippet" | "label";
export type ConditionOperator =
  | "contains"
  | "not_contains"
  | "equals"
  | "not_equals"
  | "starts_with"
  | "ends_with"
  | "matches_regex";
export type RuleActionType =
  | "archive"
  | "unarchive"
  | "trash"
  | "mark_read"
  | "mark_unread"
  | "star"
  | "unstar"
  | "label"
  | "unlabel";

export interface RuleCondition {
  field: ConditionField;
  operator: ConditionOperator;
  value: string;
}

export interface RuleAction {
  type: RuleActionType;
  params?: Record<string, string>;
}

export interface Rule {
  id: string;
  name: string;
  description: string | null;
  is_enabled: boolean;
  match_mode: "all" | "any";
  conditions: RuleCondition[];
  actions: RuleAction[];
  priority: number;
  run_count: number;
  last_run_at: string | null;
  created_at: string;
}

export interface RuleCreate {
  name: string;
  description?: string;
  match_mode: "all" | "any";
  conditions: RuleCondition[];
  actions: RuleAction[];
  priority?: number;
}

export interface RuleUpdate {
  name?: string;
  description?: string;
  match_mode?: "all" | "any";
  conditions?: RuleCondition[];
  actions?: RuleAction[];
  is_enabled?: boolean;
  priority?: number;
}

export interface RuleSimulateRequest {
  conditions: RuleCondition[];
  match_mode: "all" | "any";
  limit?: number;
}

export interface RuleSimulateResponse {
  emails: Email[];
  total_matches: number;
}

export interface RuleRunResponse {
  rule_id: string;
  matched: number;
  applied: number;
  dry_run: boolean;
}

// ---------------------------------------------------------------------------
// Thread viewer
// ---------------------------------------------------------------------------

export interface ThreadMessageOut {
  gmail_message_id: string;
  thread_id: string;
  subject: string | null;
  sender_name: string | null;
  sender_email: string | null;
  date: number | null;
  snippet: string;
  body_html: string | null;
  body_text: string | null;
  label_ids: string[];
  is_read: boolean;
}

export interface ThreadResponse {
  thread_id: string;
  messages: ThreadMessageOut[];
}

// ---------------------------------------------------------------------------
// Email body / viewer
// ---------------------------------------------------------------------------

export interface AttachmentInfo {
  id: string;
  name: string;
  mime_type: string;
  size: number;
}

export interface EmailBodyResponse {
  id: string;
  gmail_message_id?: string;
  thread_id: string;
  subject: string | null;
  sender_name: string | null;
  sender_email: string | null;
  reply_to: string | null;
  to: string[];
  cc: string[];
  date: number | null;
  label_ids: string[];
  snippet: string;
  body_html: string | null;
  body_text: string | null;
  attachments: AttachmentInfo[];
  message_id_header?: string | null;
}

export interface SendEmailRequest {
  to: string[];
  subject: string;
  body: string;
  cc?: string[];
  bcc?: string[];
  in_reply_to?: string | null;
  thread_id?: string | null;
}

export interface SendEmailResponse {
  id: string;
  thread_id: string;
  label_ids: string[];
}

// ---------------------------------------------------------------------------
// AI
// ---------------------------------------------------------------------------

export interface AIStatusResponse {
  available: boolean;
  provider: string;
  model: string | null;
}

export interface AISummarizeResponse {
  summary: string;
}

export interface AISuggestLabelsResponse {
  labels: string[];
}

export interface AIDraftReplyResponse {
  draft: string;
}

export interface AINLSearchResult {
  id: string;
  subject: string | null;
  sender_name: string | null;
  sender_email: string | null;
  snippet: string | null;
  date: string | null;
  is_read: boolean;
  is_starred: boolean;
}

export interface AINLSearchResponse {
  query: string;
  translated_query: string;
  emails: AINLSearchResult[];
  total: number;
}

export interface AIImproveResponse {
  improved: string;
  tone: string;
}
