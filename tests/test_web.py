import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from httpx import ASGITransport, AsyncClient

from blocked_agh import web as blocked


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["shop.example.com", "home.example.com", "portal.example.com", "test.example.com"])
@pytest.mark.parametrize(
    "prefix, suffix", [("", ""), ("http://", ""), ("https://", ""), ("https://", ":8443/path?q=1#top")]
)
async def test_check_url_preserves_hostname(monkeypatch, host, prefix, suffix):
    queries = []

    async def login(request):  # noqa: RUF029
        response = web.Response()
        response.set_cookie("agh_session", "test-session")
        return response

    async def check_host(request):  # noqa: RUF029
        queries.append(dict(request.query))
        return web.json_response({"reason": "NotFilteredNotFound"})

    adguard = web.Application()
    adguard.router.add_post("/control/login", login)
    adguard.router.add_get("/control/filtering/check_host", check_host)

    async with TestServer(adguard) as server:
        monkeypatch.setattr(blocked, "ADGUARDHOME_URL", str(server.make_url("/")).rstrip("/"))
        async with AsyncClient(transport=ASGITransport(app=blocked.app), base_url="http://test") as client:
            response = await client.post("/api/checkurl", json={"url": prefix + host + suffix})

    assert response.status_code == 200
    assert queries == [{"name": host, "qtype": "A"}]
    assert response.json()["url"] == host


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [None, "", "https://", "http://[invalid"])
async def test_check_url_rejects_missing_or_invalid_hostname(url):
    async with AsyncClient(transport=ASGITransport(app=blocked.app), base_url="http://test") as client:
        response = await client.post("/api/checkurl", json={"url": url})

    assert response.status_code == 400
