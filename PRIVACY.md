# Privacy

This document describes what InboxOS — the software in this repository — actually does with data when you run it. Taha Shahed does not operate a hosted version of InboxOS; there is no InboxOS SaaS. If you run this software, you are running your own instance against your own database and your own OAuth applications, and you are responsible for how you configure and secure it.

## What InboxOS connects to

InboxOS connects to **Gmail** and/or **Microsoft Outlook** via OAuth 2.0, using OAuth applications you register yourself (a Google Cloud project and/or an Azure app registration — see [SETUP.md](SETUP.md)). InboxOS never sees your Google or Microsoft password; you authenticate directly with Google/Microsoft, and InboxOS receives only the OAuth tokens they issue.

## What is stored, and where

- **OAuth access/refresh tokens** are encrypted at rest (Fernet, `OAUTH_TOKEN_ENCRYPTION_KEY`) in your configured PostgreSQL database.
- **Email metadata and content** (subject, sender, snippet, labels, body) synced from Gmail/Outlook is stored in that same database so the app can list, search, and filter without re-fetching from the provider on every request. Snippets are separately encrypted at rest (`SNIPPET_ENCRYPTION_KEY`).
- **AI-generated summaries**, if you use the AI features, are stored encrypted at rest (`AI_SUMMARY_ENCRYPTION_KEY`).
- **Session tokens** (JWT access token + rotating refresh token) are set as HttpOnly cookies and used only to authenticate requests to your own InboxOS backend.

All of the above lives in the PostgreSQL instance you point InboxOS at. Nothing is sent to any third-party analytics, telemetry, or storage service by the application itself.

## AI features and Ollama

InboxOS's AI features (summarize, draft reply, improve tone, natural-language search) call a locally-configured [Ollama](https://ollama.com) instance (`OLLAMA_BASE_URL`, default `http://localhost:11434`). Email content sent to the AI model stays within whatever environment you've configured Ollama to run in — typically the same machine or network as the backend. **We do not claim "zero data leaves your machine" as a blanket statement**: Ollama itself can be pointed at a remote host if you choose to configure it that way, and the Gmail/Outlook API calls that power sync are inherently external network calls to Google/Microsoft. What we do claim, and what the code supports: no email content is sent to any third-party AI API (OpenAI, Anthropic, etc.) by InboxOS itself.

Email content is untrusted input. InboxOS does not currently apply any sanitization or prompt-injection mitigation before passing email content to the local LLM — see [ENGINEERING_GUIDE.md](docs/ENGINEERING_GUIDE.md) for the honest accounting of this gap.

## Disconnecting an account

Disconnecting a Gmail or Outlook account marks the stored OAuth token invalid in InboxOS's database and deactivates the account record, so InboxOS stops using it. For Gmail, InboxOS also makes a best-effort call to Google's token revocation endpoint. For Outlook, no equivalent public revocation endpoint is called (Microsoft does not expose a directly comparable one for this flow) — disconnecting still fully stops InboxOS from using the token. In both cases, previously-synced email data already stored in your database is not automatically deleted by a disconnect; delete it directly from your database if you require that.

## What we don't collect

InboxOS does not collect usage analytics, does not phone home, and does not require any account with Taha Shahed to run. There is no third-party tracking script in the frontend.

## Your responsibility as the operator

If you deploy InboxOS, you are the data controller for whatever email data you sync into it. Secure your database, your `.env` secrets, and your OAuth application credentials accordingly — see [SECURITY.md](.github/SECURITY.md).

## Contact

Questions about this document: tahashahed88@gmail.com
