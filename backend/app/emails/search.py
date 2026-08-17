"""
Gmail-style search operator parsing for InboxOS.

Supported operators:
  from:addr       sender_email ILIKE
  to:addr         recipients JSON contains (substring match)
  subject:text    subject ILIKE
  is:unread       is_read = False
  is:read         is_read = True
  is:starred      is_starred = True
  is:inbox        is_inbox = True
  label:NAME      label_ids @> [NAME]  (case-insensitive via upper())
  before:YYYY/MM/DD   date < epoch_ms
  after:YYYY/MM/DD    date > epoch_ms
  has:attachment  not yet supported (no attachment flag in schema)
  <plain text>    ILIKE on subject + snippet + sender_email
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import cast, or_
from sqlalchemy.dialects.postgresql import JSONB as _JSONB

from app.emails.models import Email

# Regex to extract key:value tokens (value may be quoted)
_TOKEN_RE = re.compile(
    r'(\w+):"([^"]+)"|(\w+):(\S+)|("(?:[^"]|"")+")|((?!\w+:)\S+)',
)

_DATE_FMTS = ("%Y/%m/%d", "%Y-%m-%d")


def _parse_date_ms(value: str) -> int | None:
    """Parse YYYY/MM/DD or YYYY-MM-DD to Unix milliseconds. Returns None on failure."""
    for fmt in _DATE_FMTS:
        try:
            dt = datetime.strptime(value, fmt).replace(tzinfo=UTC)
            return int(dt.timestamp() * 1000)
        except ValueError:
            continue
    return None


@dataclass
class ParsedQuery:
    text: str = ""
    from_addr: str | None = None
    to_addr: str | None = None
    subject: str | None = None
    is_read: bool | None = None
    is_starred: bool | None = None
    is_inbox: bool | None = None
    labels: list[str] = field(default_factory=list)
    before_ms: int | None = None
    after_ms: int | None = None


def parse_query(raw: str) -> ParsedQuery:
    """Parse Gmail-style search operators from a raw query string."""
    pq = ParsedQuery()
    plain_parts: list[str] = []

    for m in _TOKEN_RE.finditer(raw.strip()):
        # Group 1+2: key:"quoted value"
        # Group 3+4: key:value
        # Group 5: "quoted plain text"
        # Group 6: plain word
        if m.group(1) is not None:
            key, val = m.group(1).lower(), m.group(2)
        elif m.group(3) is not None:
            key, val = m.group(3).lower(), m.group(4)
        elif m.group(5) is not None:
            plain_parts.append(m.group(5).strip('"'))
            continue
        else:
            plain_parts.append(m.group(6))
            continue

        if not val:
            continue

        if key == "from":
            pq.from_addr = val
        elif key == "to":
            pq.to_addr = val
        elif key == "subject":
            pq.subject = val
        elif key == "label":
            pq.labels.append(val.upper())
        elif key == "is":
            v = val.lower()
            if v == "unread":
                pq.is_read = False
            elif v == "read":
                pq.is_read = True
            elif v == "starred":
                pq.is_starred = True
            elif v == "inbox":
                pq.is_inbox = True
        elif key == "before":
            ms = _parse_date_ms(val)
            if ms is not None:
                pq.before_ms = ms
            else:
                plain_parts.append(f"{key}:{val}")
        elif key == "after":
            ms = _parse_date_ms(val)
            if ms is not None:
                pq.after_ms = ms
            else:
                plain_parts.append(f"{key}:{val}")
        elif key == "has":
            # has:attachment not yet indexed — silently ignored
            pass
        else:
            # Unknown operator — treat as plain text
            plain_parts.append(f"{key}:{val}")

    pq.text = " ".join(plain_parts).strip()
    return pq


def build_search_filter(pq: ParsedQuery, gmail_account_id: uuid.UUID, provider: str = "gmail"):
    """
    Build a SQLAlchemy WHERE clause from a ParsedQuery.
    gmail_account_id is already applied by the caller; this returns additional filters.
    """
    clauses = []

    if pq.text:
        pattern = f"%{pq.text}%"
        clauses.append(
            or_(
                Email.subject.ilike(pattern),
                Email.sender_email.ilike(pattern),
                Email.sender_name.ilike(pattern),
                Email.snippet.ilike(pattern),
            )
        )
    if pq.from_addr:
        clauses.append(Email.sender_email.ilike(f"%{pq.from_addr}%"))
    if pq.to_addr:
        # recipients is a JSON array of strings; cast to JSONB for contains check
        clauses.append(cast(Email.recipients, _JSONB).astext.ilike(f"%{pq.to_addr}%"))
    if pq.subject:
        clauses.append(Email.subject.ilike(f"%{pq.subject}%"))
    if pq.is_read is not None:
        clauses.append(Email.is_read == pq.is_read)
    if pq.is_starred is not None:
        clauses.append(Email.is_starred == pq.is_starred)
    if pq.is_inbox is not None:
        clauses.append(Email.is_inbox == pq.is_inbox)
    for label in pq.labels:
        clauses.append(cast(Email.label_ids, _JSONB).contains([label]))
    if pq.before_ms is not None:
        clauses.append(Email.date < pq.before_ms)
    if pq.after_ms is not None:
        clauses.append(Email.date > pq.after_ms)

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    from sqlalchemy import and_

    return and_(*clauses)
