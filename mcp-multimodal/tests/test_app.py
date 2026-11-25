import httpx
import pytest

from mcp_multimodal.app import create_app
from mcp_multimodal.config import AppConfig


@pytest.mark.asyncio
async def test_health_endpoint() -> None:
    app = create_app(AppConfig())
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "screenshot": False}
