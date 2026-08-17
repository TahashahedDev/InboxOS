from httpx import AsyncClient


class TestHealthEndpoint:
    async def test_returns_ok(self, client: AsyncClient) -> None:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    async def test_response_has_request_id_header(self, client: AsyncClient) -> None:
        response = await client.get("/health")
        assert "X-Request-ID" in response.headers

    async def test_request_id_is_valid_uuid(self, client: AsyncClient) -> None:
        import uuid

        response = await client.get("/health")
        request_id = response.headers["X-Request-ID"]
        # Should not raise
        uuid.UUID(request_id)

    async def test_each_request_gets_unique_id(self, client: AsyncClient) -> None:
        r1 = await client.get("/health")
        r2 = await client.get("/health")
        assert r1.headers["X-Request-ID"] != r2.headers["X-Request-ID"]


class TestReadyEndpoint:
    async def test_returns_ok_with_healthy_db(self, client: AsyncClient) -> None:
        response = await client.get("/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["checks"]["database"] == "ok"

    async def test_response_has_request_id_header(self, client: AsyncClient) -> None:
        response = await client.get("/ready")
        assert "X-Request-ID" in response.headers


class TestErrorHandling:
    async def test_404_returns_json(self, client: AsyncClient) -> None:
        response = await client.get("/nonexistent-route")
        assert response.status_code == 404
        # FastAPI default 404 — ensure it doesn't crash the app
        assert response.headers["content-type"].startswith("application/json")
