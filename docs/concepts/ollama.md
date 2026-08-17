# Ollama (Local AI)

## In simple words

Ollama runs a language model on the same machine as InboxOS — no email
content is sent to a cloud AI provider. InboxOS talks to Ollama the same way
it would talk to any other HTTP API, just pointed at `localhost` instead of
a company's servers.

## Why InboxOS uses it

Email is about as sensitive as personal data gets — financial statements,
medical results, legal correspondence. Sending that content to a third-party
LLM API means trusting another company's data-handling policy for every
summarization or drafting request. Running a model locally with Ollama
removes that trust requirement entirely for the AI features, at the cost of
lower model quality and needing the user's own hardware.

## How it works here

*Verified in code (`backend/app/ai/provider.py`, `backend/app/ai/service.py`, `backend/app/config.py`).*

`OllamaProvider` sends HTTP requests to `OLLAMA_BASE_URL` (default
`http://localhost:11434`) using `OLLAMA_MODEL` (default `llama3.2`). Both are
configurable — any Ollama-compatible model can be swapped in via environment
variable, no code change required.

`AIService.check_availability()` pings Ollama before any feature attempts to
use it; the frontend calls `GET /api/v1/ai/status` on page load and disables
AI action buttons if `available: false`. **Verified in code**: if Ollama is
down mid-request instead of at page load, the AI endpoint's exception
propagates and the request fails (503/500) rather than crashing the app —
only the AI feature is affected, not sync, search, or bulk actions.

Data sent to Ollama is scoped to what the specific feature needs: subject +
snippet + sender for summaries and label suggestions; the full email body
only for draft-reply. There is no background batch process that sends every
email to the model automatically.

## Example

A user clicks "Summarize" on a long email thread. InboxOS sends the subject,
snippet, and sender to `http://localhost:11434/api/generate` running
`llama3.2`, gets back a 1–2 sentence summary, and displays it. If Ollama
isn't running, the button is disabled with a tooltip instead of a silent
failure.

## Interview question

**Why not just use the OpenAI or Anthropic API — wouldn't the summaries be
better?**

## Short answer

They likely would be higher quality, but that trades away the privacy
guarantee that's core to InboxOS's positioning, adds a per-call cost, and
adds network latency and a hard external dependency for every AI action.
Local inference is a deliberate trade: lower ceiling on output quality in
exchange for the email content never leaving the user's machine, no API
key management, and no per-token billing.

## Further reading

- [Ollama — official documentation](https://github.com/ollama/ollama/tree/main/docs)
