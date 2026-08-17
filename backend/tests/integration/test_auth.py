"""
Integration tests for auth endpoints.

Uses the async test client with an in-memory SQLite DB.
Google OAuth calls are NOT made — we test the endpoints that don't
require live Google credentials.

Covered:
- GET /api/v1/auth/google → 200, returns auth_url, sets oauth_state cookie
- GET /api/v1/auth/me    → 401 when unauthenticated
- POST /api/v1/auth/refresh → 401 when no refresh cookie
- POST /api/v1/auth/logout  → 200, clears cookies (even without a session)
"""


class TestGetAuthURL:
    async def test_returns_auth_url(self, client):
        resp = await client.get("/api/v1/auth/google")
        assert resp.status_code == 200
        data = resp.json()
        assert "url" in data
        assert "accounts.google.com" in data["url"]

    async def test_sets_oauth_state_cookie(self, client):
        resp = await client.get("/api/v1/auth/google")
        assert resp.status_code == 200
        assert "oauth_state" in resp.cookies

    async def test_url_contains_pkce_params(self, client):
        resp = await client.get("/api/v1/auth/google")
        url = resp.json()["url"]
        assert "code_challenge=" in url
        assert "code_challenge_method=S256" in url

    async def test_url_contains_required_scopes(self, client):
        resp = await client.get("/api/v1/auth/google")
        url = resp.json()["url"]
        assert "gmail.modify" in url
        assert "userinfo.email" in url

    async def test_url_contains_offline_access(self, client):
        resp = await client.get("/api/v1/auth/google")
        url = resp.json()["url"]
        assert "access_type=offline" in url

    async def test_two_calls_produce_different_states(self, client):
        r1 = await client.get("/api/v1/auth/google")
        r2 = await client.get("/api/v1/auth/google")
        assert r1.json()["url"] != r2.json()["url"]


class TestMeEndpointUnauthorized:
    async def test_me_returns_401_without_token(self, client):
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code == 401

    async def test_me_returns_401_with_garbage_token(self, client):
        resp = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not-a-real-token"},
        )
        assert resp.status_code == 401

    async def test_me_error_has_json_body(self, client):
        resp = await client.get("/api/v1/auth/me")
        data = resp.json()
        assert "error" in data or "detail" in data


class TestRefreshEndpoint:
    async def test_refresh_returns_401_without_cookie(self, client):
        resp = await client.post("/api/v1/auth/refresh")
        assert resp.status_code == 401


class TestLogout:
    async def test_logout_succeeds_without_cookie(self, client):
        """Logout should be idempotent — no cookie means nothing to revoke."""
        resp = await client.post("/api/v1/auth/logout")
        assert resp.status_code == 200

    async def test_logout_clears_token_cookies(self, client):
        resp = await client.post("/api/v1/auth/logout")
        assert resp.status_code == 200
        # httpx records Set-Cookie headers that delete cookies as empty values
        set_cookie_headers = resp.headers.get_list("set-cookie")
        deleted = " ".join(set_cookie_headers).lower()
        assert "inboxos_token" in deleted
        assert "inboxos_refresh" in deleted


class TestCallbackMissingState:
    async def test_callback_without_state_cookie_redirects_to_error(self, client):
        """
        Without an oauth_state cookie, the callback cannot validate CSRF.
        It redirects to the frontend error page.
        """
        resp = await client.get(
            "/api/v1/auth/callback",
            params={"code": "fake_code", "state": "fake_state"},
            follow_redirects=False,
        )
        # Expect a redirect (302/307) to the error page
        assert resp.status_code in (302, 307, 308)
        location = resp.headers.get("location", "")
        assert "error" in location or "missing_state" in location

    async def test_callback_with_google_error_redirects(self, client):
        resp = await client.get(
            "/api/v1/auth/callback",
            params={"code": "x", "state": "y", "error": "access_denied"},
            follow_redirects=False,
        )
        assert resp.status_code in (302, 307, 308)
        location = resp.headers.get("location", "")
        assert "access_denied" in location
