"""
Integration tests for rules endpoints.

All tests operate against the in-memory SQLite DB via the test client.
Gmail API calls are not made — rules CRUD and condition evaluation are tested
without live credentials.
"""

from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import GmailAccount, OAuthToken, User
from app.emails.models import Email
from app.rules.models import Rule  # noqa: F401 — imported to ensure model is registered
from app.rules.service import matches_rule

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _make_user(db: AsyncSession) -> User:
    from datetime import UTC, datetime

    user = User(
        email=f"test-{uuid.uuid4()}@example.com",
        google_id=str(uuid.uuid4()),
        display_name="Test User",
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    await db.flush()
    return user


async def _make_account(db: AsyncSession, user: User) -> GmailAccount:
    from datetime import UTC, datetime

    from cryptography.fernet import Fernet

    account = GmailAccount(
        user_id=user.id,
        email=f"gmail-{uuid.uuid4()}@gmail.com",
        google_id=str(uuid.uuid4()),
        display_name="Test Gmail",
        is_active=True,
    )
    db.add(account)
    await db.flush()

    key = Fernet.generate_key()
    token = OAuthToken(
        gmail_account_id=account.id,
        access_token_enc=Fernet(key).encrypt(b"fake-access"),
        refresh_token_enc=Fernet(key).encrypt(b"fake-refresh"),
        token_expiry=datetime(2099, 1, 1, tzinfo=UTC),
        scopes=["https://www.googleapis.com/auth/gmail.modify"],
        is_valid=True,
    )
    db.add(token)
    await db.commit()
    return account


async def _make_email(
    db: AsyncSession,
    account: GmailAccount,
    **kwargs,
) -> Email:
    defaults = {
        "gmail_message_id": str(uuid.uuid4())[:16],
        "thread_id": str(uuid.uuid4())[:16],
        "subject": "Hello world",
        "sender_name": "Alice",
        "sender_email": "alice@example.com",
        "snippet": "Check this out",
        "label_ids": ["INBOX", "UNREAD"],
        "is_read": False,
        "is_starred": False,
        "is_inbox": True,
        "is_important": False,
    }
    defaults.update(kwargs)
    email = Email(gmail_account_id=account.id, **defaults)
    db.add(email)
    await db.commit()
    return email


def _auth_headers(client: AsyncClient, user: User) -> dict:
    """Return auth headers by calling the JWT helper directly."""
    from app.core.security import create_access_token

    token = create_access_token(str(user.id))
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Unit tests — matches_rule (no DB needed)
# ---------------------------------------------------------------------------


class TestMatchesRule:
    def _email(self, **kwargs) -> Email:
        defaults = dict(
            id=uuid.uuid4(),
            gmail_account_id=uuid.uuid4(),
            gmail_message_id="abc",
            thread_id="t1",
            subject="Meeting notes",
            sender_name="Bob",
            sender_email="bob@newsletter.com",
            snippet="Here is the weekly digest",
            label_ids=["INBOX", "UNREAD"],
            is_read=False,
            is_starred=False,
            is_inbox=True,
            is_important=False,
        )
        defaults.update(kwargs)
        return Email(**defaults)

    def _cond(self, field, operator, value):
        return [{"field": field, "operator": operator, "value": value}]

    def test_sender_contains(self):
        assert matches_rule(self._email(), self._cond("sender", "contains", "newsletter"), "all")

    def test_sender_not_contains(self):
        assert matches_rule(self._email(), self._cond("sender", "not_contains", "google"), "all")

    def test_domain_equals(self):
        assert matches_rule(self._email(), self._cond("domain", "equals", "newsletter.com"), "all")

    def test_subject_contains(self):
        assert matches_rule(self._email(), self._cond("subject", "contains", "meeting"), "all")

    def test_subject_regex(self):
        assert matches_rule(
            self._email(), self._cond("subject", "matches_regex", "meet.*notes"), "all"
        )

    def test_invalid_regex_returns_false(self):
        assert not matches_rule(
            self._email(), self._cond("subject", "matches_regex", "[invalid"), "all"
        )

    def test_match_mode_any(self):
        email = self._email()
        conditions = [
            {"field": "subject", "operator": "contains", "value": "xyz"},  # no match
            {"field": "sender", "operator": "contains", "value": "bob"},  # match
        ]
        assert matches_rule(email, conditions, "any")

    def test_match_mode_all_requires_all(self):
        email = self._email()
        conditions = [
            {"field": "subject", "operator": "contains", "value": "meeting"},
            {"field": "subject", "operator": "contains", "value": "xyz"},  # no match
        ]
        assert not matches_rule(email, conditions, "all")

    def test_empty_conditions_returns_false(self):
        assert not matches_rule(self._email(), [], "all")

    def test_label_contains(self):
        assert matches_rule(self._email(), self._cond("label", "contains", "inbox"), "all")


# ---------------------------------------------------------------------------
# Integration tests — rules API
# ---------------------------------------------------------------------------


class TestRulesCRUD:
    _RULE_PAYLOAD = {
        "name": "Archive newsletters",
        "description": "Auto-archive newsletter emails",
        "match_mode": "any",
        "conditions": [
            {"field": "sender", "operator": "contains", "value": "newsletter"},
            {"field": "subject", "operator": "contains", "value": "unsubscribe"},
        ],
        "actions": [{"type": "archive"}],
    }

    async def test_create_rule(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        resp = await client.post("/api/v1/rules", json=self._RULE_PAYLOAD, headers=headers)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["name"] == "Archive newsletters"
        assert data["match_mode"] == "any"
        assert len(data["conditions"]) == 2
        assert len(data["actions"]) == 1
        assert data["is_enabled"] is True
        assert data["run_count"] == 0

    async def test_list_rules(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        await client.post("/api/v1/rules", json=self._RULE_PAYLOAD, headers=headers)
        resp = await client.get("/api/v1/rules", headers=headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    async def test_get_rule(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        create_resp = await client.post("/api/v1/rules", json=self._RULE_PAYLOAD, headers=headers)
        rule_id = create_resp.json()["id"]

        resp = await client.get(f"/api/v1/rules/{rule_id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == rule_id

    async def test_get_rule_not_found(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        resp = await client.get(f"/api/v1/rules/{uuid.uuid4()}", headers=headers)
        assert resp.status_code == 404

    async def test_update_rule(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        create_resp = await client.post("/api/v1/rules", json=self._RULE_PAYLOAD, headers=headers)
        rule_id = create_resp.json()["id"]

        resp = await client.put(
            f"/api/v1/rules/{rule_id}",
            json={"name": "Updated name", "is_enabled": False},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated name"
        assert data["is_enabled"] is False

    async def test_delete_rule(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        create_resp = await client.post("/api/v1/rules", json=self._RULE_PAYLOAD, headers=headers)
        rule_id = create_resp.json()["id"]

        resp = await client.delete(f"/api/v1/rules/{rule_id}", headers=headers)
        assert resp.status_code == 204

        resp = await client.get(f"/api/v1/rules/{rule_id}", headers=headers)
        assert resp.status_code == 404

    async def test_create_rule_requires_auth(self, client):
        resp = await client.post("/api/v1/rules", json=self._RULE_PAYLOAD)
        assert resp.status_code == 401

    async def test_simulate_returns_matching_emails(self, client, db_session):
        user = await _make_user(db_session)
        account = await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        # Seed two emails — one matching, one not
        await _make_email(db_session, account, sender_email="news@newsletter.com")
        await _make_email(db_session, account, sender_email="friend@gmail.com", subject="Lunch?")

        resp = await client.post(
            "/api/v1/rules/simulate",
            json={
                "conditions": [{"field": "sender", "operator": "contains", "value": "newsletter"}],
                "match_mode": "all",
                "limit": 10,
            },
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_matches"] == 1
        assert len(data["emails"]) == 1
        assert "newsletter" in data["emails"][0]["sender_email"]

    async def test_simulate_empty_conditions_rejected(self, client, db_session):
        user = await _make_user(db_session)
        await _make_account(db_session, user)
        headers = _auth_headers(client, user)

        resp = await client.post(
            "/api/v1/rules/simulate",
            json={"conditions": [], "match_mode": "all"},
            headers=headers,
        )
        assert resp.status_code == 422
