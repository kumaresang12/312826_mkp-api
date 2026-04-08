from typing import Any, Dict
from fastmcp import Client


def _parse_result(result: Any) -> Any:
    data = getattr(result, "data", None)
    if data is not None:
        return data

    content = getattr(result, "content", None)
    if content:
        first = content[0]
        text = getattr(first, "text", None)
        if text is not None:
            return text

    return None


class MilvusMCPClient:
    """
    Lightweight wrapper over FastMCP client.
    Responsible only for forwarding tool calls.
    """

    def __init__(self, client: Client):
        self.client = client

    async def call(self, tool: str, params: Dict | None = None) -> Any:
        if params is None:
            params = {}

        try:
            result = await self.client.call_tool(tool, params)
            return _parse_result(result)

        except Exception as exc:
            raise RuntimeError(f"Error calling tool '{tool}': {str(exc)}")

