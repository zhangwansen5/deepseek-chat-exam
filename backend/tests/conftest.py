"""Shared pytest fixtures.

Environment variables are forced *before* importing the application so tests
always run against the dedicated test database and never call the real
DeepSeek API.
"""

import os
from collections.abc import AsyncGenerator, Callable

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "mysql+aiomysql://deepseek:deepseek@127.0.0.1:3306/deepseek_chat_test?charset=utf8mb4",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["JWT_SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789"
os.environ["DEEPSEEK_API_KEY"] = "test-deepseek-key"
os.environ["DEEPSEEK_BASE_URL"] = "https://deepseek.test"
os.environ["DB_CONNECT_RETRIES"] = "1"

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _prepare_database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _clean_tables():
    yield
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest_asyncio.fixture
def register(
    client: AsyncClient,
) -> Callable[..., "asyncio.Future[tuple[dict, dict]]"]:
    """Return an async helper that registers a user and returns (headers, user)."""

    async def _register(username: str = "alice", password: str = "secret123"):
        response = await client.post(
            "/api/auth/register",
            json={"username": username, "password": password},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]

    return _register
