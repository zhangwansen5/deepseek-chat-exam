from httpx import AsyncClient
from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Message


async def test_conversation_endpoints_require_auth(client: AsyncClient):
    assert (await client.get("/api/conversations")).status_code == 401
    assert (await client.post("/api/conversations", json={})).status_code == 401
    assert (await client.get("/api/conversations/1")).status_code == 401
    assert (await client.patch("/api/conversations/1", json={"title": "x"})).status_code == 401
    assert (await client.delete("/api/conversations/1")).status_code == 401


async def test_create_list_rename_delete_flow(client: AsyncClient, register):
    headers, _ = await register("alice")

    empty = await client.get("/api/conversations", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"items": []}

    created = await client.post("/api/conversations", headers=headers, json={})
    assert created.status_code == 201
    first = created.json()
    assert first["title"] == "新对话"
    assert first["message_count"] == 0
    assert first["created_at"].endswith("Z")

    created2 = await client.post(
        "/api/conversations", headers=headers, json={"title": "  My   Chat  "}
    )
    assert created2.status_code == 201
    second = created2.json()
    assert second["title"] == "My Chat"

    listed = await client.get("/api/conversations", headers=headers)
    ids = [item["id"] for item in listed.json()["items"]]
    assert ids == [second["id"], first["id"]]

    detail = await client.get(f"/api/conversations/{first['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["messages"] == []
    assert detail.json()["title"] == "新对话"

    renamed = await client.patch(
        f"/api/conversations/{first['id']}", headers=headers, json={"title": "  新标题  "}
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "新标题"
    assert renamed.json()["message_count"] == 0

    deleted = await client.delete(f"/api/conversations/{first['id']}", headers=headers)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert (await client.get(f"/api/conversations/{first['id']}", headers=headers)).status_code == 404
    assert (await client.delete(f"/api/conversations/{first['id']}", headers=headers)).status_code == 404

    remaining = await client.get("/api/conversations", headers=headers)
    assert [item["id"] for item in remaining.json()["items"]] == [second["id"]]


async def test_rename_validation(client: AsyncClient, register):
    headers, _ = await register("alice")
    conversation = (await client.post("/api/conversations", headers=headers, json={})).json()
    url = f"/api/conversations/{conversation['id']}"

    for bad_title in ["", "   ", "x" * 61]:
        response = await client.patch(url, headers=headers, json={"title": bad_title})
        assert response.status_code == 422, bad_title

    missing = await client.patch("/api/conversations/999999", headers=headers, json={"title": "ok"})
    assert missing.status_code == 404


async def test_users_cannot_access_each_others_conversations(client: AsyncClient, register):
    alice_headers, _ = await register("alice")
    bob_headers, _ = await register("bob")

    conversation = (
        await client.post("/api/conversations", headers=alice_headers, json={"title": "Alice 的会话"})
    ).json()
    url = f"/api/conversations/{conversation['id']}"

    assert (await client.get(url, headers=bob_headers)).status_code == 404
    assert (
        await client.patch(url, headers=bob_headers, json={"title": "hacked"})
    ).status_code == 404
    assert (await client.delete(url, headers=bob_headers)).status_code == 404
    assert (await client.get("/api/conversations", headers=bob_headers)).json() == {"items": []}

    still_there = await client.get(url, headers=alice_headers)
    assert still_there.status_code == 200
    assert still_there.json()["title"] == "Alice 的会话"


async def test_deleting_conversation_cascades_messages(client: AsyncClient, register):
    headers, _ = await register("alice")
    conversation = (await client.post("/api/conversations", headers=headers, json={})).json()

    async with SessionLocal() as session:
        session.add_all(
            [
                Message(conversation_id=conversation["id"], role="user", content="hi"),
                Message(conversation_id=conversation["id"], role="assistant", content="hello"),
            ]
        )
        await session.commit()

    detail = await client.get(f"/api/conversations/{conversation['id']}", headers=headers)
    assert [m["role"] for m in detail.json()["messages"]] == ["user", "assistant"]
    listed = await client.get("/api/conversations", headers=headers)
    assert listed.json()["items"][0]["message_count"] == 2

    response = await client.delete(f"/api/conversations/{conversation['id']}", headers=headers)
    assert response.status_code == 204

    async with SessionLocal() as session:
        remaining = await session.scalar(select(func.count(Message.id)))
        assert remaining == 0
