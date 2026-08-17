from __future__ import annotations

import structlog

from app.ai.provider import AIProvider, OllamaProvider
from app.config import get_settings

logger = structlog.get_logger(__name__)


class AIService:
    def __init__(self, provider: AIProvider | None = None) -> None:
        settings = get_settings()
        self._provider = provider or OllamaProvider(
            base_url=getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434"),
            model=getattr(settings, "OLLAMA_MODEL", "llama3.2"),
        )

    async def check_availability(self) -> dict:
        provider = self._provider
        if isinstance(provider, OllamaProvider):
            available = await provider.is_available()
            return {
                "available": available,
                "provider": "ollama",
                "model": provider.model,
                "base_url": provider.base_url,
            }
        return {"available": True, "provider": "unknown"}

    async def summarize_email(self, subject: str | None, snippet: str, sender: str | None) -> str:
        prompt = (
            "Summarize this email in 1-2 sentences. "
            "Be concise and focus on the key action or information.\n\n"
            f"From: {sender or 'Unknown'}\n"
            f"Subject: {subject or '(no subject)'}\n"
            f"Content: {snippet}"
        )
        system = "You are a helpful email assistant. Provide brief, accurate summaries."
        try:
            return await self._provider.complete(prompt, system=system)
        except Exception as exc:
            logger.error("ai.summarize_email.failed", error=str(exc))
            raise

    async def suggest_labels(
        self, subject: str | None, snippet: str, sender: str | None
    ) -> list[str]:
        prompt = (
            "Suggest 1-3 label names for this email. "
            "Return only label names, one per line, no explanations.\n"
            "Choose from common categories like: Work, Personal, Finance, Travel, Newsletter, "
            "Job Search, Receipt, Meeting, Action Required, FYI\n\n"
            f"From: {sender or 'Unknown'}\n"
            f"Subject: {subject or '(no subject)'}\n"
            f"Content: {snippet}"
        )
        system = "You are a helpful email organizer. Suggest concise, useful labels."
        try:
            result = await self._provider.complete(prompt, system=system)
            labels = [line.strip() for line in result.splitlines() if line.strip()]
            return labels[:3]
        except Exception as exc:
            logger.error("ai.suggest_labels.failed", error=str(exc))
            raise

    async def draft_reply(
        self,
        subject: str | None,
        body: str,
        sender: str | None,
        sender_name: str | None = None,
    ) -> str:
        sender_display = sender_name or sender or "Unknown"
        from_line = (
            f"From: {sender_display} <{sender}>"
            if sender and sender_name
            else f"From: {sender_display}"
        )
        prompt = (
            "Draft a reply to the email below.\n\n"
            f"{from_line}\n"
            f"Subject: {subject or '(no subject)'}\n\n"
            f"Email:\n{body}\n\n"
            "Return ONLY the reply body. No subject line."
        )
        system = (
            "You are an expert executive email assistant drafting replies on behalf of the user.\n"
            "Follow these rules:\n"
            "1. Identify the sender's role from name, email address, and content: "
            "recruiter, professor, colleague, company support, friend, bank, "
            "government agency, automated system, newsletter, etc.\n"
            "2. Open with a natural greeting that uses the sender's name or role — "
            "NEVER 'Dear User'. Examples: 'Hi John,', 'Hello Admissions Team,', "
            "'Dear Professor Smith,', 'Hi Anthropic Support,', 'Good morning,'.\n"
            "3. Match the tone to context: professional for business, friendly for "
            "personal, formal for institutions, brief for automated notifications.\n"
            "4. Address exactly what was asked. Never invent facts or information "
            "not present in the email.\n"
            "5. If key information is missing to write a proper reply, ask a concise "
            "follow-up question instead of guessing.\n"
            "6. End with an appropriate sign-off ('Best regards,', 'Thanks,', etc.).\n"
            "7. Write only the email body — no subject line, no metadata."
        )
        try:
            result = await self._provider.complete(prompt, system=system)
            return result.strip()
        except Exception as exc:
            logger.error("ai.draft_reply.failed", error=str(exc))
            raise

    async def improve_text(self, text: str, instruction: str) -> str:
        prompt = (
            "Rewrite the following email text.\n"
            f"Instruction: {instruction}\n\n"
            f"Original:\n{text}\n\n"
            "Return ONLY the rewritten text. No explanations, no preamble, no labels."
        )
        system = (
            "You are an expert email writing assistant. "
            "Rewrite the given text strictly according to the instruction. "
            "Return only the rewritten text with no additional commentary."
        )
        try:
            result = await self._provider.complete(prompt, system=system)
            return result.strip()
        except Exception as exc:
            logger.error("ai.improve_text.failed", error=str(exc))
            raise

    async def natural_language_search(self, query: str) -> str:
        """
        Convert a natural language search query into Gmail-style search operators.
        Returns a query string compatible with our parse_query() pipeline.
        """
        prompt = (
            "Convert the following natural language email search query"
            " into Gmail search operators.\n"
            "Available operators: from:, to:, subject:, is:unread, is:starred,"
            " is:inbox, label:, before:YYYY/MM/DD, after:YYYY/MM/DD\n"
            "Return ONLY the operator string. No explanation. No quotes around the result.\n"
            "Examples:\n"
            "  'emails from my bank' → from:bank\n"
            "  'unread emails about invoices' → subject:invoice is:unread\n"
            "  'flight booking confirmation' → subject:flight\n"
            "  'emails from last month' → after:2025/11/01 before:2025/12/01\n\n"
            f"Query: {query}"
        )
        system = (
            "You are a search query translator."
            " Convert natural language to Gmail search operators."
            " Output only the operator string, nothing else."
        )
        try:
            result = await self._provider.complete(prompt, system=system)
            # Take first line only, strip quotes/brackets/whitespace Ollama may wrap
            return result.splitlines()[0].strip().strip("\"'()[]")
        except Exception as exc:
            logger.error("ai.natural_language_search.failed", error=str(exc))
            raise


ai_service = AIService()
