import os
import json
from typing import Any

from fastmcp import Client


def _required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"{name} is not configured")

    return value


SECRET_STORE_MCP_URL = _required_env("SECRET_STORE_MCP_URL")


def parse_mcp_result(result: Any) -> dict:
    """
    Parse FastMCP call_tool response into a Python dict.

    Supports:
    - raw dict
    - list with text item
    - object with .content[0].text
    - object with .data
    """
    try:
        if isinstance(result, dict):
            return result

        if isinstance(result, list) and result:
            first = result[0]

            if hasattr(first, "text"):
                text = first.text
            elif isinstance(first, dict):
                text = first.get("text")
            else:
                text = str(first)

            if not text:
                raise ValueError("MCP response text is empty")

            return json.loads(text)

        if hasattr(result, "data") and isinstance(result.data, dict):
            return result.data

        if hasattr(result, "content") and result.content:
            first = result.content[0]
            text = first.text if hasattr(first, "text") else str(first)

            if not text:
                raise ValueError("MCP response content text is empty")

            return json.loads(text)

    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON from MCP response: {exc}") from exc

    raise ValueError(f"Unexpected MCP response format: {result}")


async def create_secret_in_store(name: str, key_pairs: dict) -> dict:
    """
    Create a secret in external secret store.

    key_pairs can contain any dynamic key-value pairs.
    """
    if not name or not name.strip():
        raise ValueError("Secret name must not be empty")

    if not isinstance(key_pairs, dict) or not key_pairs:
        raise ValueError("key_pairs must be a non-empty dictionary")

    payload = {
        "name": name.strip(),
        "key_pairs": key_pairs,
    }

    async with Client(SECRET_STORE_MCP_URL) as client:
        result = await client.call_tool("create_secret", payload)

    data = parse_mcp_result(result)

    if int(data.get("status_code", 500)) >= 400:
        raise RuntimeError(data.get("message") or "Secret creation failed")

    return data


async def fetch_secret_from_store(name: str) -> dict:
    """
    Fetch secret values from external secret store.
    """
    if not name or not name.strip():
        raise ValueError("Secret name must not be empty")

    payload = {
        "name": name.strip(),
    }
    print("========================payload=========================")
    print(payload)

    async with Client(SECRET_STORE_MCP_URL) as client:
        result = await client.call_tool("fetch_secrets", payload)
        print("========================fetch_secrets++========================")
        print(result)

    data = parse_mcp_result(result)
    print("========================parse_mcp_result========================")
    print(data)

    if int(data.get("status_code", 500)) >= 400:
        raise RuntimeError(data.get("message") or "Secret fetch failed")

    return data


async def update_secret_in_store(
    name: str,
    updates: dict,
    replace_all: bool = False,
) -> dict:
    """
    Update an existing secret in external secret store.

    If replace_all=False:
      Merge updates into the existing secret.

    If replace_all=True:
      Replace the entire secret with updates.
    """
    if not name or not name.strip():
        raise ValueError("Secret name must not be empty")

    if not isinstance(updates, dict) or not updates:
        raise ValueError("updates must be a non-empty dictionary")

    payload = {
        "name": name.strip(),
        "updates": updates,
        "replace_all": replace_all,
    }

    async with Client(SECRET_STORE_MCP_URL) as client:
        result = await client.call_tool("update_secret", payload)

    data = parse_mcp_result(result)

    if int(data.get("status_code", 500)) >= 400:
        raise RuntimeError(data.get("message") or "Secret update failed")

    return data
