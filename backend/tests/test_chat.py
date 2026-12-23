import asyncio
import json
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.api import chat as chat_module
from app.database import SessionLocal
from app.models import Conversation, Message
from app.services import deepseek
from app.services.deepseek import StreamAccumulator, build_payload


# --------------------------------------------------------------------------- helpers
def sse_body(chunks: list[dict | str]) -> bytes:
    parts = []
    for chunk in chunks:
        data = chunk if isinstance(chunk, str) else json.dumps(chunk, ensure_ascii=False)
        parts.append(f"data: {data}")
    return ("\n\n".join(parts) + "\n\n").encode("utf-8")


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        block = block.strip()
        if not block:
            continue
        name = "message"
        data: Any = None
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        events.append((name, data))
    return events


def install_upstream(monkeypatch, handler) -> None:
    transport = httpx.MockTransport(handler)

    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=transport, timeout=5.0)

    monkeypatch.setattr(deepseek, "create_http_client", factory)


def json_response(chunks: list[dict | str], status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code,
        headers={"content-type": "text/event-stream"},
        content=sse_body(chunks),
    )


def content_chunk(text: str, **extra: Any) -> dict:
    choice: dict[str, Any] = {"index": 0, "delta": {"content": text}, "finish_reason": None}
    choice.update(extra)
    return {"choices": [choice]}


def final_chunk(**choice_extra: Any) -> dict:
    choice: dict[str, Any] = {"index": 0, "delta": {}, "finish_reason": "stop"}
    choice.update(choice_extra)
    return {
        "choices": [choice],
        "usage": {"prompt_tokens": 5, "completion_tokens": 4, "total_tokens": 9},
    }


# ----------------------------------------------------------------------------- tests
async def test_chat_requires_auth(client: AsyncClient):
    response = await client.post("/api/chat/stream", json={"content": "你好"})
    assert response.status_code == 401


async def test_chat_returns_503_without_api_key(client: AsyncClient, register, monkeypatch):
    headers, _ = await register("alice")
    monkeypatch.setattr(chat_module.get_settings(), "deepseek_api_key", "")
    response = await client.post(
        "/api/chat/stream", headers=headers, json={"content": "你好", "model": "deepseek-flash"}
    )
    assert response.status_code == 503
    assert "DEEPSEEK_API_KEY" in response.json()["detail"]


async def test_chat_request_validation(client: AsyncClient, register):
    headers, _ = await register("alice")
    base = {"content": "你好", "model": "deepseek-flash"}
    assert (await client.post("/api/chat/stream", headers=headers, json={**base, "model": "gpt-4"})).status_code == 422
    assert (await client.post("/api/chat/stream", headers=headers, json={**base, "content": ""})).status_code == 422
    assert (await client.post("/api/chat/stream", headers=headers, json={**base, "content": "   "})).status_code == 422
    assert (await client.post("/api/chat/stream", headers=headers, json={**base, "content": "x" * 8001})).status_code == 422
    assert (await client.post("/api/chat/stream", headers=headers, json={**base, "conversation_id": 999})).status_code == 404


async def test_chat_cannot_post_to_another_users_conversation(client: AsyncClient, register):
    alice_headers, _ = await register("alice")
    bob_headers, _ = await register("bob")
    conversation = (await client.post("/api/conversations", headers=alice_headers, json={})).json()
    response = await client.post(
        "/api/chat/stream",
        headers=bob_headers,
        json={"conversation_id": conversation["id"], "content": "hi", "model": "deepseek-flash"},
    )
    assert response.status_code == 404


async def test_stream_basic_content_persists_and_uses_selected_model(
    client: AsyncClient, register, monkeypatch
):
    headers, _ = await register("alice")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(
            [
                {"choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]},
                content_chunk("你"),
                content_chunk("好，**世界**"),
                final_chunk(),
                "[DONE]",
            ]
        )

    install_upstream(monkeypatch, handler)

    response = await client.post(
        "/api/chat/stream",
        headers=headers,
        json={"content": "你好，介绍一下自己", "model": "deepseek-v4-pro", "thinking": False, "web_search": False},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"

    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names == ["meta", "content", "content", "done"]

    meta = events[0][1]
    assert meta["title"] == "你好，介绍一下自己"
    assert meta["model"] == "deepseek-v4-pro"
    assert meta["thinking"] is False
    assert meta["web_search"] is False
    assert meta["conversation_id"] > 0 and meta["user_message_id"] > 0 and meta["assistant_message_id"] > 0

    assert "".join(data["delta"] for name, data in events if name == "content") == "你好，**世界**"
    done = events[-1][1]
    assert done["message_id"] == meta["assistant_message_id"]
    assert done["status"] == "completed"
    assert done["finish_reason"] == "stop"
    assert done["usage"]["total_tokens"] == 9

    # Upstream request assertions
    assert len(captured) == 1
    upstream_request = captured[0]
    assert str(upstream_request.url) == "https://deepseek.test/chat/completions"
    assert upstream_request.headers["authorization"] == "Bearer test-deepseek-key"
    upstream_body = json.loads(upstream_request.content)
    assert upstream_body["model"] == "deepseek-v4-pro"
    assert upstream_body["stream"] is True
    assert upstream_body["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in upstream_body
    assert "tools" not in upstream_body
    assert upstream_body["messages"] == [{"role": "user", "content": "你好，介绍一下自己"}]

    # Persistence assertions
    detail = (await client.get(f"/api/conversations/{meta['conversation_id']}", headers=headers)).json()
    assert detail["title"] == "你好，介绍一下自己"
    assert len(detail["messages"]) == 2
    user_msg, assistant_msg = detail["messages"]
    assert user_msg["role"] == "user" and user_msg["content"] == "你好，介绍一下自己"
    assert user_msg["model"] == "deepseek-v4-pro" and user_msg["status"] == "completed"
    assert assistant_msg["role"] == "assistant"
    assert assistant_msg["content"] == "你好，**世界**"
    assert assistant_msg["reasoning_content"] is None
    assert assistant_msg["status"] == "completed"
    assert assistant_msg["model"] == "deepseek-v4-pro"
    assert assistant_msg["error_message"] is None

    listed = (await client.get("/api/conversations", headers=headers)).json()["items"]
    assert len(listed) == 1
    assert listed[0]["id"] == meta["conversation_id"]
    assert listed[0]["message_count"] == 2


async def test_stream_thinking_mode(client: AsyncClient, register, monkeypatch):
    headers, _ = await register("alice")
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return json_response(
            [
                {"choices": [{"index": 0, "delta": {"reasoning_content": "让我想想"}, "finish_reason": None}]},
                {"choices": [{"index": 0, "delta": {"reasoning_content": "……"}, "finish_reason": None}]},
                content_chunk("答案是 42"),
                final_chunk(),
                "[DONE]",
            ]
        )

    install_upstream(monkeypatch, handler)
    response = await client.post(
        "/api/chat/stream",
        headers=headers,
        json={"content": "6 x 7 等于多少？", "model": "deepseek-flash", "thinking": True},
    )
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["meta", "reasoning", "reasoning", "content", "done"]
    assert "".join(d["delta"] for n, d in events if n == "reasoning") == "让我想想……"
    assert "".join(d["delta"] for n, d in events if n == "content") == "答案是 42"

    assert captured[0]["thinking"] == {"type": "enabled"}
    assert captured[0]["reasoning_effort"] == "high"
    assert "tools" not in captured[0]

    conversation_id = events[0][1]["conversation_id"]
    detail = (await client.get(f"/api/conversations/{conversation_id}", headers=headers)).json()
    assistant = detail["messages"][1]
    assert assistant["reasoning_content"] == "让我想想……"
    assert assistant["content"] == "答案是 42"
    assert assistant["thinking_enabled"] is True


async def test_stream_web_search_events_sources_and_multi_turn_context(
    client: AsyncClient, register, monkeypatch
):
    headers, _ = await register("alice")
    captured: list[dict] = []
    search_chunks = [
        {"choices": [{"index": 0, "delta": {"reasoning_content": "先搜索"}, "finish_reason": None}]},
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "server_tool_event": {"type": "step_reasoning_done", "step": 0},
                    "finish_reason": None,
                }
            ]
        },
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "server_tool_event": {
                        "type": "call_started",
                        "step": 0,
                        "call": {
                            "index": 0,
                            "id": "c1",
                            "type": "deepseek_web_search",
                            "kind": "search",
                            "action": {"type": "search", "queries": ["DeepSeek V4"]},
                            "status": "running",
                        },
                    },
                    "finish_reason": None,
                }
            ]
        },
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "server_tool_event": {
                        "type": "call_completed",
                        "step": 0,
                        "call": {
                            "index": 0,
                            "id": "c1",
                            "type": "deepseek_web_search",
                            "kind": "search",
                            "status": "completed",
                            "sources": [
                                {
                                    "type": "url",
                                    "url": "https://example.com/a",
                                    "title": "A",
                                    "site_name": "Example",
                                    "snippet": "snippet A",
                                    "published_at": None,
                                    "site_icon": None,
                                },
                                {
                                    "type": "url",
                                    "url": "https://example.com/a",
                                    "title": "duplicate",
                                    "site_name": "Example",
                                },
                            ],
                        },
                    },
                    "finish_reason": None,
                }
            ]
        },
        {"choices": [{"index": 0, "delta": {"reasoning_content": "再读页面"}, "finish_reason": None}]},
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "server_tool_event": {
                        "type": "call_completed",
                        "step": 1,
                        "call": {
                            "index": 0,
                            "id": "c2",
                            "type": "deepseek_read_url",
                            "kind": "read_link",
                            "status": "completed",
                            "page": {
                                "url": "https://example.com/b",
                                "title": "B",
                                "published_at": "2026-01-02",
                            },
                        },
                    },
                    "finish_reason": None,
                }
            ]
        },
        content_chunk("根据搜索，"),
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {
                        "content": "结论如下[1]。",
                        "server_tool_calls": [
                            {
                                "index": 0,
                                "reasoning_content": "先搜索",
                                "calls": [
                                    {
                                        "index": 0,
                                        "id": "c1",
                                        "type": "deepseek_web_search",
                                        "kind": "search",
                                        "action": {"type": "search", "queries": ["DeepSeek V4"]},
                                        "status": "completed",
                                        "sources": [
                                            {
                                                "type": "url",
                                                "url": "https://example.com/a",
                                                "title": "A",
                                                "site_name": "Example",
                                                "snippet": "snippet A",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                        "annotations": [
                            {
                                "type": "url_citation",
                                "url_citation": {
                                    "url": "https://example.com/a",
                                    "title": "A",
                                    "start_index": 0,
                                    "end_index": 5,
                                },
                            }
                        ],
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        },
        "[DONE]",
    ]
    plain_chunks = [content_chunk("第二轮回答"), final_chunk(), "[DONE]"]

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        if len(captured) == 1:
            return json_response(search_chunks)
        return json_response(plain_chunks)

    install_upstream(monkeypatch, handler)

    # ---- Turn 1: web search + thinking
    response = await client.post(
        "/api/chat/stream",
        headers=headers,
        json={"content": "DeepSeek V4 有什么新特性？", "model": "deepseek-flash", "thinking": True, "web_search": True},
    )
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names == [
        "meta",
        "reasoning",
        "tool",
        "tool",
        "tool",
        "sources",
        "reasoning",
        "tool",
        "sources",
        "content",
        "content",
        "done",
    ]
    assert events[2][1] == {"type": "step_reasoning_done", "step": 0}
    assert events[3][1]["type"] == "call_started"
    assert events[3][1]["call"]["action"]["queries"] == ["DeepSeek V4"]
    first_sources = events[5][1]["sources"]
    assert [s["url"] for s in first_sources] == ["https://example.com/a"]
    assert first_sources[0]["title"] == "A"  # duplicate URL ignored
    final_sources = events[8][1]["sources"]
    assert [s["url"] for s in final_sources] == ["https://example.com/a", "https://example.com/b"]
    assert final_sources[1] == {
        "url": "https://example.com/b",
        "title": "B",
        "site_name": None,
        "snippet": None,
        "published_at": "2026-01-02",
        "site_icon": None,
    }
    assert "".join(d["delta"] for n, d in events if n == "content") == "根据搜索，结论如下[1]。"

    first_upstream = captured[0]
    assert first_upstream["tools"] == [
        {"type": "deepseek_web_search"},
        {"type": "deepseek_read_url"},
    ]
    assert first_upstream["thinking"] == {"type": "enabled"}
    assert first_upstream["reasoning_effort"] == "high"

    conversation_id = events[0][1]["conversation_id"]
    detail = (await client.get(f"/api/conversations/{conversation_id}", headers=headers)).json()
    assistant = detail["messages"][1]
    assert assistant["content"] == "根据搜索，结论如下[1]。"
    assert assistant["reasoning_content"] == "先搜索再读页面"
    assert [s["url"] for s in assistant["sources"]] == ["https://example.com/a", "https://example.com/b"]
    assert assistant["annotations"][0]["url_citation"]["url"] == "https://example.com/a"
    assert assistant["web_search_enabled"] is True
    assert assistant["status"] == "completed"

    # Verify server_tool_calls were stored (not exposed in API response).
    async with SessionLocal() as session:
        row = await session.get(Message, assistant["id"])
        assert row is not None and row.server_tool_calls
        assert row.server_tool_calls[0]["calls"][0]["id"] == "c1"

    # ---- Turn 2: with tools, previous assistant turn passes reasoning + server_tool_calls
    response2 = await client.post(
        "/api/chat/stream",
        headers=headers,
        json={"conversation_id": conversation_id, "content": "继续说说", "model": "deepseek-flash", "thinking": True, "web_search": True},
    )
    assert [n for n, _ in parse_sse(response2.text)] == ["meta", "content", "done"]
    turn2_messages = captured[1]["messages"]
    assert turn2_messages[0] == {"role": "user", "content": "DeepSeek V4 有什么新特性？"}
    assert turn2_messages[1]["role"] == "assistant"
    assert turn2_messages[1]["content"] == "根据搜索，结论如下[1]。"
    assert turn2_messages[1]["reasoning_content"] == "先搜索再读页面"
    assert turn2_messages[1]["server_tool_calls"][0]["calls"][0]["id"] == "c1"
    assert turn2_messages[2] == {"role": "user", "content": "继续说说"}

    # ---- Turn 3: without tools, only content is sent back
    response3 = await client.post(
        "/api/chat/stream",
        headers=headers,
        json={"conversation_id": conversation_id, "content": "不用搜索了", "model": "deepseek-v4-pro", "thinking": False, "web_search": False},
    )
    assert [n for n, _ in parse_sse(response3.text)] == ["meta", "content", "done"]
    turn3_messages = captured[2]["messages"]
    assert "tools" not in captured[2]
    assistant_turns = [m for m in turn3_messages if m["role"] == "assistant"]
    assert len(assistant_turns) == 2
    for turn in assistant_turns:
        assert set(turn.keys()) == {"role", "content"}
    assert turn3_messages[-1] == {"role": "user", "content": "不用搜索了"}


@pytest.mark.parametrize(
    ("status_code", "expected_code"),
    [
        (400, "bad_request"),
        (401, "invalid_api_key"),
        (402, "insufficient_balance"),
        (429, "rate_limited"),
        (500, "upstream_error"),
    ],
)
async def test_upstream_http_errors_become_sse_error_events(
    client: AsyncClient, register, monkeypatch, status_code: int, expected_code: str
):
    headers, _ = await register("alice")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"error": {"message": "upstream says no", "type": "test_error"}},
        )

    install_upstream(monkeypatch, handler)
    response = await client.post(
        "/api/chat/stream", headers=headers, json={"content": "hello", "model": "deepseek-flash"}
    )
    assert response.status_code == 200
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names == ["meta", "error"]
    error = events[-1][1]
    assert error["code"] == expected_code
    assert error["message"]
    if expected_code == "bad_request":
        assert "upstream says no" in error["message"]
    else:
        assert "upstream says no" not in error["message"]

    conversation_id = events[0][1]["conversation_id"]
    detail = (await client.get(f"/api/conversations/{conversation_id}", headers=headers)).json()
    assistant = detail["messages"][1]
    assert assistant["status"] == "error"
    assert assistant["content"] == ""
    assert assistant["error_message"] == error["message"]


async def test_upstream_connection_error_becomes_sse_error(client: AsyncClient, register, monkeypatch):
    headers, _ = await register("alice")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    install_upstream(monkeypatch, handler)
    response = await client.post(
        "/api/chat/stream", headers=headers, json={"content": "hello", "model": "deepseek-flash"}
    )
    events = parse_sse(response.text)
    assert [n for n, _ in events] == ["meta", "error"]
    assert events[-1][1]["code"] == "upstream_unreachable"

    conversation_id = events[0][1]["conversation_id"]
    detail = (await client.get(f"/api/conversations/{conversation_id}", headers=headers)).json()
    assert detail["messages"][1]["status"] == "error"


async def test_auto_title_rules(client: AsyncClient, register, monkeypatch):
    headers, _ = await register("alice")

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response([content_chunk("ok"), final_chunk(), "[DONE]"])

    install_upstream(monkeypatch, handler)

    conversation = (await client.post("/api/conversations", headers=headers, json={})).json()
    long_question = "请详细解释一下 TCP 三次握手和四次挥手的过程以及每一步的状态变化"

    first = parse_sse(
        (
            await client.post(
                "/api/chat/stream",
                headers=headers,
                json={"conversation_id": conversation["id"], "content": long_question, "model": "deepseek-flash"},
            )
        ).text
    )
    title = first[0][1]["title"]
    assert title == long_question[:30] + "…"
    assert len(title) == 31

    second = parse_sse(
        (
            await client.post(
                "/api/chat/stream",
                headers=headers,
                json={"conversation_id": conversation["id"], "content": "再详细一点", "model": "deepseek-flash"},
            )
        ).text
    )
    assert second[0][1]["title"] == title  # unchanged after first message

    renamed = await client.patch(
        f"/api/conversations/{conversation['id']}", headers=headers, json={"title": "自定义标题"}
    )
    assert renamed.json()["title"] == "自定义标题"
    third = parse_sse(
        (
            await client.post(
                "/api/chat/stream",
                headers=headers,
                json={"conversation_id": conversation["id"], "content": "第三条", "model": "deepseek-flash"},
            )
        ).text
    )
    assert third[0][1]["title"] == "自定义标题"


class HangingStream(httpx.AsyncByteStream):
    """Yields one SSE event, then blocks forever to simulate a slow upstream."""

    def __init__(self, first: bytes) -> None:
        self._first = first

    async def __aiter__(self):
        yield self._first
        await asyncio.sleep(3600)

    async def aclose(self) -> None:
        return None


async def test_client_disconnect_persists_partial_answer_as_stopped(client: AsyncClient, register, monkeypatch):
    _, user = await register("alice")

    async with SessionLocal() as session:
        conversation = Conversation(user_id=user["id"], title="中断测试")
        session.add(conversation)
        await session.flush()
        user_message = Message(
            conversation_id=conversation.id, role="user", content="讲个故事", status="completed"
        )
        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content="",
            model="deepseek-flash",
            status="streaming",
        )
        session.add_all([user_message, assistant_message])
        await session.commit()
        conversation_id = conversation.id
        assistant_id = assistant_message.id
        history = [user_message]

    def handler(request: httpx.Request) -> httpx.Response:
        first = sse_body([content_chunk("从前有座山，")])
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=HangingStream(first)
        )

    install_upstream(monkeypatch, handler)

    meta = {
        "conversation_id": conversation_id,
        "title": "中断测试",
        "user_message_id": history[0].id,
        "assistant_message_id": assistant_id,
        "model": "deepseek-flash",
        "thinking": False,
        "web_search": False,
    }
    payload = build_payload("deepseek-flash", history, thinking=False, web_search=False)
    generator = chat_module._event_stream(meta, payload, assistant_id, conversation_id)

    first_event = await asyncio.wait_for(anext(generator), timeout=5)
    second_event = await asyncio.wait_for(anext(generator), timeout=5)
    assert first_event.startswith("event: meta")
    assert json.loads(second_event.split("data: ", 1)[1])["delta"] == "从前有座山，"

    # Simulate the browser aborting the request: Starlette closes the generator.
    await asyncio.wait_for(generator.aclose(), timeout=5)

    async with SessionLocal() as session:
        row = await session.get(Message, assistant_id)
        assert row is not None
        assert row.status == "stopped"
        assert row.content == "从前有座山，"
        assert row.error_message is None


def test_build_messages_skips_empty_failed_assistant_turns():
    history = [
        Message(role="user", content="q1", status="completed"),
        Message(role="assistant", content="", status="error"),
        Message(role="assistant", content="", status="streaming"),
        Message(role="assistant", content="partial", status="stopped"),
        Message(role="user", content="q2", status="completed"),
    ]
    messages = deepseek.build_messages(history, include_tools=False)
    assert messages == [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "partial"},
        {"role": "user", "content": "q2"},
    ]


def test_accumulator_dedupes_sources_and_extracts_pages():
    acc = StreamAccumulator()
    assert acc.add_sources([{"url": "https://a.test", "title": "A"}, {"url": "https://a.test", "title": "A2"}])
    assert not acc.add_sources([{"url": "https://a.test"}])
    assert acc.add_call({"page": {"url": "https://b.test", "title": "B", "published_at": "2026-01-01"}})
    assert [s["url"] for s in acc.sources] == ["https://a.test", "https://b.test"]
    assert acc.sources[0]["title"] == "A"
