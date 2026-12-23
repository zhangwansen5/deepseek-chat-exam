"""DeepSeek Chat Completions streaming client.

Builds upstream requests (thinking mode, web tools, multi-turn history) and
translates the upstream SSE stream into application level events:

    reasoning -> {"delta": str}
    content   -> {"delta": str}
    tool      -> upstream ``server_tool_event`` object, passed through as-is
    sources   -> {"sources": [...]} cumulative, de-duplicated by URL
"""

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..config import get_settings
from ..models import Message

logger = logging.getLogger(__name__)

WEB_SEARCH_TOOLS: list[dict[str, str]] = [
    {"type": "deepseek_web_search"},
    {"type": "deepseek_read_url"},
]

SOURCE_FIELDS = ("url", "title", "site_name", "snippet", "published_at", "site_icon")


class UpstreamError(Exception):
    """A failure talking to DeepSeek, already mapped to a user-facing message."""

    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def create_http_client() -> httpx.AsyncClient:
    settings = get_settings()
    timeout = httpx.Timeout(
        connect=15.0,
        read=settings.deepseek_timeout_seconds,
        write=30.0,
        pool=15.0,
    )
    return httpx.AsyncClient(timeout=timeout)


def _extract_error_detail(body: str) -> str:
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return " ".join(body.split())[:200]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or "")[:200]
        if isinstance(error, str):
            return error[:200]
        if data.get("message"):
            return str(data["message"])[:200]
    return ""


def map_http_error(status_code: int, body: str) -> tuple[str, str]:
    """Map an upstream HTTP error to ``(code, friendly_message)``."""
    detail = _extract_error_detail(body)
    if status_code in (400, 422):
        message = "请求参数有误，请调整后重试"
        if detail:
            message = f"{message}（{detail}）"
        return "bad_request", message
    if status_code == 401:
        return "invalid_api_key", "DeepSeek API Key 无效，请检查服务端配置"
    if status_code == 402:
        return "insufficient_balance", "DeepSeek 账户余额不足，请充值后重试"
    if status_code == 429:
        return "rate_limited", "请求过于频繁，请稍后重试"
    if status_code >= 500:
        return "upstream_error", "DeepSeek 服务暂时不可用，请稍后重试"
    return "upstream_error", "DeepSeek 服务返回异常，请稍后重试"


def _normalize_source(raw: dict[str, Any]) -> dict[str, str | None] | None:
    url = raw.get("url")
    if not isinstance(url, str) or not url.strip():
        return None
    source: dict[str, str | None] = {"url": url.strip()}
    for key in SOURCE_FIELDS[1:]:
        value = raw.get(key)
        source[key] = value if isinstance(value, str) else None
    return source


@dataclass
class StreamAccumulator:
    """Collects everything needed to persist an assistant message."""

    content: str = ""
    reasoning: str = ""
    sources: list[dict[str, str | None]] = field(default_factory=list)
    annotations: list | None = None
    server_tool_calls: list | None = None
    finish_reason: str | None = None
    usage: dict | None = None
    _source_urls: set[str] = field(default_factory=set, repr=False)

    def add_sources(self, items: Any) -> bool:
        added = False
        if not isinstance(items, list):
            return False
        for item in items:
            if not isinstance(item, dict):
                continue
            source = _normalize_source(item)
            if source is None:
                continue
            url = source["url"]
            assert url is not None
            if url in self._source_urls:
                continue
            self._source_urls.add(url)
            self.sources.append(source)
            added = True
        return added

    def add_call(self, call: dict[str, Any]) -> bool:
        added = self.add_sources(call.get("sources"))
        page = call.get("page")
        if isinstance(page, dict) and isinstance(page.get("url"), str):
            added = (
                self.add_sources(
                    [
                        {
                            "url": page["url"],
                            "title": page.get("title"),
                            "published_at": page.get("published_at"),
                        }
                    ]
                )
                or added
            )
        return added

    def add_tool_call_steps(self, steps: Any) -> bool:
        added = False
        if not isinstance(steps, list):
            return False
        for step in steps:
            if not isinstance(step, dict):
                continue
            calls = step.get("calls")
            if not isinstance(calls, list):
                continue
            for call in calls:
                if isinstance(call, dict):
                    added = self.add_call(call) or added
        return added


def build_messages(history: list[Message], include_tools: bool) -> list[dict[str, Any]]:
    """Convert stored history into DeepSeek chat messages.

    When the request declares web tools, previous assistant turns must carry
    ``reasoning_content`` and ``server_tool_calls`` unchanged so pages read
    earlier stay in context. Without tools only ``content`` is sent.
    """
    messages: list[dict[str, Any]] = []
    for message in history:
        if message.role == "user":
            messages.append({"role": "user", "content": message.content})
        elif message.role == "assistant":
            if not message.content and message.status != "completed":
                # Failed or interrupted turn without any answer text.
                continue
            item: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
            if include_tools:
                if message.reasoning_content:
                    item["reasoning_content"] = message.reasoning_content
                if message.server_tool_calls:
                    item["server_tool_calls"] = message.server_tool_calls
            messages.append(item)
    return messages


def build_payload(
    model: str,
    history: list[Message],
    thinking: bool,
    web_search: bool,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": build_messages(history, include_tools=web_search),
        "stream": True,
        "thinking": {"type": "enabled" if thinking else "disabled"},
    }
    if thinking:
        payload["reasoning_effort"] = "high"
    if web_search:
        payload["tools"] = WEB_SEARCH_TOOLS
    return payload


def process_chunk(chunk: Any, accumulator: StreamAccumulator) -> list[tuple[str, dict[str, Any]]]:
    """Translate one upstream chunk into zero or more application events."""
    events: list[tuple[str, dict[str, Any]]] = []
    if not isinstance(chunk, dict):
        return events

    usage = chunk.get("usage")
    if isinstance(usage, dict):
        accumulator.usage = usage

    choices = chunk.get("choices")
    if not isinstance(choices, list) or not choices:
        return events
    choice = choices[0] if isinstance(choices[0], dict) else {}
    delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}

    reasoning = delta.get("reasoning_content")
    if isinstance(reasoning, str) and reasoning:
        accumulator.reasoning += reasoning
        events.append(("reasoning", {"delta": reasoning}))

    content = delta.get("content")
    if isinstance(content, str) and content:
        accumulator.content += content
        events.append(("content", {"delta": content}))

    tool_event = choice.get("server_tool_event")
    if isinstance(tool_event, dict):
        events.append(("tool", tool_event))
        call = tool_event.get("call")
        if tool_event.get("type") == "call_completed" and isinstance(call, dict):
            if accumulator.add_call(call):
                events.append(("sources", {"sources": list(accumulator.sources)}))

    annotations = delta.get("annotations")
    if isinstance(annotations, list) and annotations:
        accumulator.annotations = annotations
    server_tool_calls = delta.get("server_tool_calls")
    if isinstance(server_tool_calls, list) and server_tool_calls:
        accumulator.server_tool_calls = server_tool_calls
    finish_reason = choice.get("finish_reason")
    if isinstance(finish_reason, str) and finish_reason:
        accumulator.finish_reason = finish_reason

    return events


async def stream_chat(
    payload: dict[str, Any],
    accumulator: StreamAccumulator,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Call DeepSeek and yield application events while filling ``accumulator``."""
    settings = get_settings()
    url = f"{settings.deepseek_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }

    try:
        async with create_http_client() as client:
            async with client.stream("POST", url, headers=headers, json=payload) as response:
                if response.status_code != 200:
                    body = (await response.aread()).decode("utf-8", errors="replace")
                    logger.error(
                        "DeepSeek upstream returned %s: %s",
                        response.status_code,
                        body[:1000],
                    )
                    code, message = map_http_error(response.status_code, body)
                    raise UpstreamError(code, message, response.status_code)

                async for raw_line in response.aiter_lines():
                    line = raw_line.strip()
                    if not line or line.startswith(":") or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed DeepSeek chunk: %s", data_str[:200])
                        continue
                    for event in process_chunk(chunk, accumulator):
                        yield event
    except UpstreamError:
        raise
    except httpx.TimeoutException as exc:
        logger.error("DeepSeek request timed out: %s", exc)
        raise UpstreamError("upstream_timeout", "DeepSeek 响应超时，请稍后重试") from exc
    except httpx.HTTPError as exc:
        logger.error("DeepSeek connection failed: %s", exc)
        raise UpstreamError(
            "upstream_unreachable", "无法连接 DeepSeek 服务，请检查网络后重试"
        ) from exc

    # Some sources may only be present in the final ``server_tool_calls`` payload.
    if accumulator.add_tool_call_steps(accumulator.server_tool_calls):
        yield ("sources", {"sources": list(accumulator.sources)})
