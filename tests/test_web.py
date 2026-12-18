from unittest.mock import AsyncMock

import pytest
from starlette.testclient import TestClient


def test_homepage(load_app):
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
