from httpx import AsyncClient


async def test_register_returns_token_and_user(client: AsyncClient):
    response = await client.post(
        "/api/auth/register", json={"username": "alice", "password": "secret123"}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["username"] == "alice"
    assert "password" not in body["user"]
    assert body["user"]["created_at"].endswith("Z")


async def test_register_duplicate_username_conflict(client: AsyncClient):
    payload = {"username": "alice", "password": "secret123"}
    assert (await client.post("/api/auth/register", json=payload)).status_code == 201
    response = await client.post("/api/auth/register", json=payload)
    assert response.status_code == 409
    assert "已被注册" in response.json()["detail"]


async def test_register_validation_errors(client: AsyncClient):
    bad_cases = [
        {"username": "a", "password": "secret123"},
        {"username": "has space", "password": "secret123"},
        {"username": "alice", "password": "123"},
        {"username": "a" * 33, "password": "secret123"},
    ]
    for payload in bad_cases:
        response = await client.post("/api/auth/register", json=payload)
        assert response.status_code == 422, payload


async def test_login_success_and_failure(client: AsyncClient):
    await client.post("/api/auth/register", json={"username": "alice", "password": "secret123"})

    ok = await client.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
    assert ok.status_code == 200
    assert ok.json()["user"]["username"] == "alice"

    wrong_password = await client.post(
        "/api/auth/login", json={"username": "alice", "password": "wrong-pass"}
    )
    assert wrong_password.status_code == 401

    unknown_user = await client.post(
        "/api/auth/login", json={"username": "nobody", "password": "secret123"}
    )
    assert unknown_user.status_code == 401


async def test_password_is_hashed_in_database(client: AsyncClient, register):
    await register("bob", "supersecret")
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import User

    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.username == "bob"))
        assert user is not None
        assert user.password_hash != "supersecret"
        assert user.password_hash.startswith("$2")


async def test_me_requires_valid_token(client: AsyncClient, register):
    headers, user = await register("carol", "secret123")

    response = await client.get("/api/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["username"] == "carol"
    assert response.json()["id"] == user["id"]

    assert (await client.get("/api/auth/me")).status_code == 401
    assert (
        await client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-token"})
    ).status_code == 401
    assert (
        await client.get("/api/auth/me", headers={"Authorization": "Basic abc"})
    ).status_code == 401
