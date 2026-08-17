"""
Security utilities for InboxOS.

- Three-tier Fernet encryption (OAuth tokens / AI summaries / snippets)
- PKCE S256 code verifier + challenge generation
- Stateless OAuth state cookie (signed JWT)
- InboxOS session JWT creation + validation
- Refresh token generation (raw + hashed)
"""

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError
from pydantic import BaseModel

from app.config import get_settings
from app.core.exceptions import AuthError, TokenExpiredError

# ---------------------------------------------------------------------------
# Fernet encryption — three-tier strategy
# ---------------------------------------------------------------------------


class TokenEncryptor:
    """
    Wraps Fernet authenticated encryption.
    Each sensitivity tier uses its own independent key so compromise
    or rotation of one key does not affect the others.
    """

    def __init__(self, key: str) -> None:
        # Fernet expects a URL-safe base64-encoded 32-byte key as bytes.
        self._fernet = Fernet(key.encode())

    def encrypt(self, plaintext: str) -> bytes:
        return self._fernet.encrypt(plaintext.encode())

    def decrypt(self, ciphertext: bytes) -> str:
        try:
            return self._fernet.decrypt(ciphertext).decode()
        except InvalidToken as exc:
            raise ValueError("Decryption failed — invalid or tampered ciphertext") from exc


def get_oauth_encryptor() -> TokenEncryptor:
    """Tier 1: OAuth access + refresh tokens (highest sensitivity)."""
    return TokenEncryptor(get_settings().OAUTH_TOKEN_ENCRYPTION_KEY.get_secret_value())


def get_summary_encryptor() -> TokenEncryptor:
    """Tier 2: AI-generated email summaries stored at rest."""
    return TokenEncryptor(get_settings().AI_SUMMARY_ENCRYPTION_KEY.get_secret_value())


def get_snippet_encryptor() -> TokenEncryptor:
    """Tier 3: Cached email snippets."""
    return TokenEncryptor(get_settings().SNIPPET_ENCRYPTION_KEY.get_secret_value())


# ---------------------------------------------------------------------------
# PKCE (RFC 7636 — S256 method)
# ---------------------------------------------------------------------------


def generate_pkce_pair() -> tuple[str, str]:
    """
    Returns (code_verifier, code_challenge).

    Verifier: 64 URL-safe random bytes (86 chars after urlsafe_b64 — satisfies
    the 43-128 char RFC requirement).
    Challenge: BASE64URL(SHA256(verifier)) without padding.
    """
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def generate_state_token() -> str:
    """32-byte URL-safe random CSRF state token."""
    return secrets.token_urlsafe(32)


# ---------------------------------------------------------------------------
# Stateless OAuth state cookie
# Stores state + code_verifier between /auth/google and /auth/callback
# without needing any server-side session storage.
# ---------------------------------------------------------------------------


class OAuthStateData(BaseModel):
    state: str
    code_verifier: str


def encode_oauth_state_cookie(state: str, code_verifier: str) -> str:
    """
    Pack state + code_verifier into a short-lived signed JWT.
    This is set as an HttpOnly cookie in the /auth/google response
    and validated in /auth/callback.
    """
    settings = get_settings()
    payload = {
        "state": state,
        "cv": code_verifier,  # abbreviated key to keep cookie small
        "exp": (datetime.now(UTC) + timedelta(minutes=10)).timestamp(),
    }
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY.get_secret_value(),
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_oauth_state_cookie(token: str) -> OAuthStateData:
    """Decode and validate the OAuth state cookie. Raises AuthError on any failure."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY.get_secret_value(),
            algorithms=[settings.JWT_ALGORITHM],
        )
        return OAuthStateData(state=payload["state"], code_verifier=payload["cv"])
    except (JWTError, KeyError) as exc:
        raise AuthError(
            "INVALID_OAUTH_STATE",
            "OAuth state is invalid or expired. Please try connecting again.",
        ) from exc


# ---------------------------------------------------------------------------
# InboxOS session tokens (independent of Google OAuth tokens)
# ---------------------------------------------------------------------------


def create_access_token(user_id: str) -> str:
    """Short-lived JWT (15 min by default). Stored as HttpOnly cookie."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "type": "access",
        "iat": now.timestamp(),
        "exp": (now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp(),
    }
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY.get_secret_value(),
        algorithm=settings.JWT_ALGORITHM,
    )


def create_refresh_token() -> tuple[str, str]:
    """
    Returns (raw_token, sha256_hex_hash).
    Send the raw token to the client as an HttpOnly cookie.
    Store only the hash in the database.
    """
    raw = secrets.token_hex(32)
    hashed = hashlib.sha256(raw.encode()).hexdigest()
    return raw, hashed


def hash_token(raw: str) -> str:
    """Hash a raw token for DB lookup."""
    return hashlib.sha256(raw.encode()).hexdigest()


def decode_access_token(token: str) -> str:
    """
    Validate an InboxOS access JWT and return the user_id (sub claim).
    Raises AuthError on expiry or tampering.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY.get_secret_value(),
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") != "access":
            raise AuthError("INVALID_TOKEN", "Invalid token type.")
        return str(payload["sub"])
    except ExpiredSignatureError as exc:
        raise TokenExpiredError() from exc
    except JWTError as exc:
        raise AuthError("INVALID_TOKEN", "Invalid authentication token.") from exc
