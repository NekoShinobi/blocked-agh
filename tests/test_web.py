from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["shop.example.com", "home.example.com", "portal.example.com", "test.example.com"])
@pytest.mark.parametrize(
    "prefix, suffix", [("", ""), ("http://", ""), ("https://", ""), ("https://", ":8443/path?q=1#top")]
)
async def test_check_url_preserves_hostname(load_app, monkeypatch, host, prefix, suffix):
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
        monkeypatch.setenv("ADGUARDHOME_URL", str(server.make_url("/")).rstrip("/"))
        async with AsyncClient(transport=ASGITransport(app=load_app()), base_url="http://test") as client:
            response = await client.post("/api/checkurl", json={"url": prefix + host + suffix})

    assert response.status_code == 200
    assert queries == [{"name": host, "qtype": "A"}]
    assert response.json()["url"] == host


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [None, "", "https://", "http://[invalid"])
async def test_check_url_rejects_missing_or_invalid_hostname(load_app, upstream, url):
    async with AsyncClient(transport=ASGITransport(app=load_app()), base_url="http://test") as client:
        response = await client.post("/api/checkurl", json={"url": url})

    assert response.status_code == 400
    upstream.post.assert_not_called()


def test_homepage(load_app, upstream):
    with TestClient(load_app()) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<h1>URL Checker</h1>" in response.text
    assert "https://blocked.test/image.jpg" in response.text


@pytest.mark.parametrize("variable", ["ADGUARDHOME_URL", "ADGUARDHOME_PASS", "NTFY_TOKEN"])
def test_startup_rejects_missing_configuration(load_app, monkeypatch, variable):
    monkeypatch.delenv(variable)
    with pytest.raises(ValueError, match="required environment variables are missing"):
        load_app()


@pytest.mark.parametrize("route", ["/api/checkurl", "/api/unblock_url"])
def test_adguard_login_failure(load_app, upstream, route):
    login = upstream.post.return_value.__aenter__.return_value
    login.status = 401
    login.text = AsyncMock(return_value="Invalid credentials")

    with TestClient(load_app()) as client:
        response = client.post(route, json={"url": "example.test"})

    assert response.status_code == 500
    assert response.json() == {"error": "Failed to authenticate with AdGuard Home"}
    upstream.post.assert_called_once_with(
        "https://adguard.test/control/login",
        json={"name": "test_admin", "password": "test_password"},
    )
    upstream.get.assert_not_called()


@pytest.mark.parametrize(
    "ntfy_url, expected",
    [
        ("https://ntfy.example.com", "https://ntfy.example.com/"),
        ("https://ntfy.example.com/", "https://ntfy.example.com/"),
        (None, "https://ntfy.sh/"),
    ],
)
def test_request_unblock_posts_to_configured_ntfy_url(load_app, upstream, monkeypatch, ntfy_url, expected):
    if ntfy_url is None:
        monkeypatch.delenv("NTFY_URL")
    else:
        monkeypatch.setenv("NTFY_URL", ntfy_url)
    upstream.post.return_value.__aenter__.return_value.status = 200

    with TestClient(load_app()) as client:
        response = client.post("/api/request_unblock", json={"url": "example.test"})

    assert response.status_code == 200
    upstream.post.assert_called_once()
    assert upstream.post.call_args.args == (expected,)
    assert upstream.post.call_args.kwargs["headers"] == {"Authorization": "Bearer test_token"}
