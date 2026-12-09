"""Shared pytest fixtures."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Settings isolated from any local `.env` file."""
    return Settings(_env_file=None, env="test")


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    """HTTP client for an app built with test settings."""
    with TestClient(create_app(test_settings)) as test_client:
        yield test_client
