"""Fixtures for browser tests: the real app served by uvicorn on a free local port."""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import uvicorn
from fastapi import FastAPI

from app.config import Settings
from app.main import create_app
from app.orchestrator import Orchestrator
from tests.factories import TODAY, good_budget, short_budget
from tests.fakes import FakeLLM, good_script

# Browser tests send many plans from one address; the rate limiter is tested in test_api.py.
E2E_SETTINGS = Settings(_env_file=None, env="test", rate_limit_per_minute=1000)


@contextmanager
def serve(app: FastAPI) -> Iterator[str]:
    """Run `app` in a background thread and yield its base URL."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("test server did not start")
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=15)


@pytest.fixture(scope="session")
def base_url() -> Iterator[str]:
    """The app with no API key, so the offline planner answers instantly and identically."""
    with serve(create_app(E2E_SETTINGS)) as url:
        yield url


@pytest.fixture
def send_back_url() -> Iterator[str]:
    """The app with a scripted model whose first budget is 1,000 short (see T27)."""
    llm = FakeLLM(good_script(budget=[short_budget(), good_budget()]))
    orchestrator = Orchestrator(llm, today=lambda: TODAY)
    with serve(create_app(E2E_SETTINGS, orchestrator)) as url:
        yield url
