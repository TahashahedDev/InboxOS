"""
Unit tests for app/core/security.py.

Covers:
- TokenEncryptor round-trip (encrypt → decrypt)
- PKCE pair correctness (S256 method)
- State cookie encode/decode
- Access token encode/decode
- Refresh token hashing
"""

import base64
import hashlib
import re

import pytest

from app.core.exceptions import AuthError
from app.core.security import (
    TokenEncryptor,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_oauth_state_cookie,
    encode_oauth_state_cookie,
    generate_pkce_pair,
    generate_state_token,
    get_oauth_encryptor,
    hash_token,
)

# Valid 44-char Fernet key: base64url(b"a" * 32)
TEST_FERNET_KEY = "YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE="


class TestTokenEncryptor:
    def test_encrypt_decrypt_roundtrip(self):
        enc = TokenEncryptor(TEST_FERNET_KEY)
        plaintext = "my-super-secret-token"
        ciphertext = enc.encrypt(plaintext)
        assert isinstance(ciphertext, bytes)
        assert enc.decrypt(ciphertext) == plaintext

    def test_ciphertext_differs_from_plaintext(self):
        enc = TokenEncryptor(TEST_FERNET_KEY)
        ciphertext = enc.encrypt("hello")
        assert ciphertext != b"hello"

    def test_two_encryptions_produce_different_ciphertext(self):
        """Fernet uses random IVs, so same plaintext → different ciphertext each time."""
        enc = TokenEncryptor(TEST_FERNET_KEY)
        ct1 = enc.encrypt("same")
        ct2 = enc.encrypt("same")
        assert ct1 != ct2

    def test_decrypt_wrong_key_raises(self):
        other_key = "YmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmI="
        enc1 = TokenEncryptor(TEST_FERNET_KEY)
        enc2 = TokenEncryptor(other_key)
        ciphertext = enc1.encrypt("secret")
        with pytest.raises(ValueError):
            enc2.decrypt(ciphertext)

    def test_get_oauth_encryptor_returns_encryptor(self):
        enc = get_oauth_encryptor()
        assert isinstance(enc, TokenEncryptor)


class TestPKCE:
    def test_generate_pkce_pair_returns_tuple(self):
        verifier, challenge = generate_pkce_pair()
        assert isinstance(verifier, str)
        assert isinstance(challenge, str)

    def test_verifier_is_url_safe_base64(self):
        verifier, _ = generate_pkce_pair()
        # URL-safe base64: only A-Z a-z 0-9 - _
        assert re.match(r"^[A-Za-z0-9\-_]+$", verifier)

    def test_challenge_is_s256_of_verifier(self):
        """S256: challenge = base64url(SHA256(verifier_bytes)) with no padding."""
        verifier, challenge = generate_pkce_pair()
        expected_digest = hashlib.sha256(verifier.encode("ascii")).digest()
        expected_challenge = base64.urlsafe_b64encode(expected_digest).rstrip(b"=").decode()
        assert challenge == expected_challenge

    def test_two_calls_produce_different_pairs(self):
        v1, c1 = generate_pkce_pair()
        v2, c2 = generate_pkce_pair()
        assert v1 != v2
        assert c1 != c2

    def test_state_token_is_random_urlsafe(self):
        s1 = generate_state_token()
        s2 = generate_state_token()
        assert s1 != s2
        assert len(s1) > 20
        assert re.match(r"^[A-Za-z0-9\-_]+$", s1)


class TestStateCookie:
    def test_encode_decode_roundtrip(self):
        state = "abc123"
        verifier = "myverifier"
        token = encode_oauth_state_cookie(state, verifier)
        data = decode_oauth_state_cookie(token)
        assert data.state == state
        assert data.code_verifier == verifier

    def test_tampered_token_raises_auth_error(self):
        token = encode_oauth_state_cookie("s", "v")
        tampered = token[:-5] + "XXXXX"
        with pytest.raises(AuthError):
            decode_oauth_state_cookie(tampered)

    def test_garbage_token_raises_auth_error(self):
        with pytest.raises(AuthError):
            decode_oauth_state_cookie("not.a.valid.jwt")


class TestSessionTokens:
    def test_create_access_token_decodes(self):
        user_id = "00000000-0000-0000-0000-000000000001"
        token = create_access_token(user_id)
        decoded = decode_access_token(token)
        assert decoded == user_id

    def test_invalid_access_token_raises(self):
        with pytest.raises(AuthError) as exc_info:
            decode_access_token("invalid.token.here")
        assert exc_info.value.error_code == "INVALID_TOKEN"

    def test_refresh_token_returns_raw_and_hash(self):
        raw, hashed = create_refresh_token()
        assert isinstance(raw, str)
        assert isinstance(hashed, str)
        assert raw != hashed

    def test_hash_token_is_deterministic(self):
        raw = "my-raw-token"
        assert hash_token(raw) == hash_token(raw)

    def test_hash_token_matches_sha256(self):
        raw = "my-raw-token"
        expected = hashlib.sha256(raw.encode()).hexdigest()
        assert hash_token(raw) == expected
