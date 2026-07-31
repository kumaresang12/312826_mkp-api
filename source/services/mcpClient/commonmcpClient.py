"""
Call this function like below to invoke MCP tools:

    from mcpconnect.client import call_mcp_tool, list_mcp_tools, ReauthRequiredError

    result = await call_mcp_tool(
        user_id="u123",
        server_url="https://remote.example.com/mcp",
        tool_name="search",
        arguments={"query": "hello"},
    )
"""
from __future__ import annotations
from fastmcp import Client
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from services.mcpClient.oauthUtils import (
    ReauthRequiredError,
    ensure_valid_token,
    force_refresh_token,
    normalize_server_url,
)
from connector.database.redisConnector import redis_client


__all__ = ["call_mcp_tool", "list_mcp_tools", "ToolCallResult", "ReauthRequiredError"]


@dataclass
class ToolCallResult:
    """Normalized, JSON-serializable tool result (plus the raw object for advanced use)."""

    is_error: bool
    content: List[Dict[str, Any]] = field(default_factory=list)  # e.g. [{"type": "text", "text": "..."}]
    data: Any = None                                             # structured output, if the tool returned any
    raw: Any = None                                              # underlying FastMCP result; not JSON-serializable


class _BearerAuth(httpx.Auth):
    """Injects `Authorization: Bearer <token>`"""

    def __init__(self, token: str):
        self._token = token

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self._token}"
        yield request


def _looks_like_auth_error(exc: Exception) -> bool:
    """Best-effort detection of a 401/403 surfaced through FastMCP's transport."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (401, 403)
    text = str(exc).lower()
    return "401" in text or "403" in text or "unauthorized" in text or "forbidden" in text


def _normalize(result: Any) -> ToolCallResult:
    """Reduce a FastMCP call_tool result to a predictable, serializable shape.
    Defensive across FastMCP versions (result object vs. bare content list)."""
    blocks = getattr(result, "content", None)
    if blocks is None and isinstance(result, list):
        blocks = result
    blocks = blocks or []

    normalized: List[Dict[str, Any]] = []
    for b in blocks:
        btype = getattr(b, "type", None)
        if hasattr(b, "text"):
            normalized.append({"type": btype or "text", "text": b.text})
        elif hasattr(b, "data"):
            normalized.append({"type": btype or "blob", "data": getattr(b, "data")})
        else:
            normalized.append({"type": btype or "unknown", "repr": str(b)[:1000]})

    data = getattr(result, "data", None)
    if data is None:
        data = getattr(result, "structured_content", None)

    return ToolCallResult(
        is_error=bool(getattr(result, "is_error", False)),
        content=normalized,
        data=data,
        raw=result,
    )


async def _invoke_tool(server_url: str, access_token: str, tool_name: str,
                       arguments: Optional[Dict[str, Any]]) -> ToolCallResult:

    async with Client(server_url, auth=_BearerAuth(access_token)) as client:
        result = await client.call_tool(tool_name, arguments or {})
    return _normalize(result)


async def call_mcp_tool(
    *,
    user_id: str,
    server_url: str,
    tool_name: str,
    arguments: Optional[Dict[str, Any]] = None,
) -> ToolCallResult:

    if not user_id or not tool_name:
        raise ValueError("user_id and tool_name are required.")
    server_url = normalize_server_url(server_url)

    record = await ensure_valid_token(redis_client, user_id, server_url)
    try:
        return await _invoke_tool(server_url, record.access_token, tool_name, arguments)
    except Exception as exc:  # noqa: BLE001
        if _looks_like_auth_error(exc):
            print("Auth error on tool call; forcing refresh and retrying once.")
            record = await force_refresh_token(redis_client, user_id, server_url)
            return await _invoke_tool(server_url, record.access_token, tool_name, arguments)
        raise


async def list_mcp_tools(*, user_id: str, server_url: str) -> List[Dict[str, Any]]:
    """List the tools a user's connected server exposes (same auth/refresh path)."""
    if not user_id:
        raise ValueError("user_id is required.")
    server_url = normalize_server_url(server_url)

    record = await ensure_valid_token(redis_client, user_id, server_url)

    async def _list(access_token: str) -> List[Dict[str, Any]]:


        async with Client(server_url, auth=_BearerAuth(access_token)) as client:
            tools = await client.list_tools()
        out: List[Dict[str, Any]] = []
        for t in tools:
            out.append(
                {
                    "name": getattr(t, "name", None),
                    "description": getattr(t, "description", None),
                    "input_schema": getattr(t, "inputSchema", None) or getattr(t, "input_schema", None),
                }
            )
        return out

    try:
        return await _list(record.access_token)
    except Exception as exc:  # noqa: BLE001
        if _looks_like_auth_error(exc):
            record = await force_refresh_token(redis_client, user_id, server_url)
            return await _list(record.access_token)
        raise