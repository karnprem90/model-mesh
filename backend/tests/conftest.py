"""
Test Configuration
==================

Shared fixtures for all tests.
Sets up test database sessions, test clients, etc.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    """
    Async test client for API testing.

    Uses httpx.AsyncClient with ASGITransport — this calls the FastAPI app
    directly in-process without starting a real HTTP server.
    Faster than TestClient and supports async.
    """
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac
