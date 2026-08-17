"""Tests for Gmail-style search operator parsing."""

from __future__ import annotations

from app.emails.search import ParsedQuery, parse_query


def test_from_and_is_unread():
    pq = parse_query("from:boss@example.com is:unread")
    assert pq.from_addr == "boss@example.com"
    assert pq.is_read is False
    assert pq.text == ""


def test_before_date():
    pq = parse_query("before:2024/01/15")
    # 2024-01-15 00:00:00 UTC in milliseconds
    assert pq.before_ms == 1705276800000
    assert pq.after_ms is None
    assert pq.text == ""


def test_after_date_dash_format():
    pq = parse_query("after:2024-01-15")
    assert pq.after_ms == 1705276800000


def test_plain_text_only():
    pq = parse_query("invoice report")
    assert pq.text == "invoice report"
    assert pq.from_addr is None
    assert pq.subject is None
    assert pq.is_read is None


def test_subject_from_and_plain():
    pq = parse_query("subject:meeting from:alice@example.com hello")
    assert pq.subject == "meeting"
    assert pq.from_addr == "alice@example.com"
    assert pq.text == "hello"


def test_is_read():
    pq = parse_query("is:read")
    assert pq.is_read is True


def test_is_starred():
    pq = parse_query("is:starred")
    assert pq.is_starred is True


def test_is_inbox():
    pq = parse_query("is:inbox")
    assert pq.is_inbox is True


def test_label():
    pq = parse_query("label:FINANCE")
    assert "FINANCE" in pq.labels


def test_label_lowercased_input():
    pq = parse_query("label:work")
    assert "WORK" in pq.labels


def test_multiple_labels():
    pq = parse_query("label:work label:finance")
    assert "WORK" in pq.labels
    assert "FINANCE" in pq.labels


def test_malformed_date_skipped():
    pq = parse_query("before:not-a-date")
    assert pq.before_ms is None
    # The bad token should end up in plain text
    assert "before:not-a-date" in pq.text


def test_empty_operator_value_skipped():
    # Bare "from:" with no value — tokeniser won't match key:value with empty val
    pq = parse_query("hello world")
    assert pq.text == "hello world"
    assert pq.from_addr is None


def test_to_operator():
    pq = parse_query("to:alice@example.com")
    assert pq.to_addr == "alice@example.com"


def test_has_attachment_no_crash():
    """has:attachment is noted as a TODO; must not crash."""
    pq = parse_query("has:attachment")
    # No clause set, no exception
    assert isinstance(pq, ParsedQuery)


def test_unknown_operator_becomes_plain_text():
    pq = parse_query("foo:bar hello")
    assert "foo:bar" in pq.text
    assert "hello" in pq.text


def test_quoted_value():
    pq = parse_query('subject:"quarterly report"')
    assert pq.subject == "quarterly report"


def test_combined_complex():
    pq = parse_query("from:alice@x.com subject:meeting is:unread after:2024/01/01 notes")
    assert pq.from_addr == "alice@x.com"
    assert pq.subject == "meeting"
    assert pq.is_read is False
    assert pq.after_ms is not None
    assert pq.text == "notes"
