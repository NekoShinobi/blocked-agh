"""Isolate application startup and upstream HTTP calls."""

import logging
import runpy
from unittest.mock import MagicMock

import aiohttp
import pytest


@pytest.fixture
def upstream(monkeypatch):
    client = MagicMock(spec=aiohttp.ClientSession)
    client.__aenter__.return_value = client
    monkeypatch.setattr(aiohttp, "ClientSession", MagicMock(return_value=client))
    return client


@pytest.fixture
def load_app(monkeypatch):
    monkeypatch.setenv("ADGUARDHOME_URL", "https://adguard.test")
    monkeypatch.setenv("ADGUARDHOME_USER", "test_admin")
    monkeypatch.setenv("ADGUARDHOME_PASS", "test_password")
    monkeypatch.setenv("NTFY_URL", "https://ntfy.test")
    monkeypatch.setenv("NTFY_TOKEN", "test_token")
    monkeypatch.setenv("NTFY_TOPIC", "TestTopic")
    monkeypatch.setenv("BLOCKED_AGH_URL", "https://blocked.test")
    monkeypatch.setenv("BACKGROUND_IMAGE_URL", "https://blocked.test/image.jpg")
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    monkeypatch.delenv("BLOCKED_AGH_DEBUG", raising=False)

    # Startup configures the root logger and reads the environment on import.
    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", root.handlers.copy())
    level = root.level
    try:
        yield lambda: runpy.run_module("blocked_agh.web")["app"]
    finally:
        root.setLevel(level)
