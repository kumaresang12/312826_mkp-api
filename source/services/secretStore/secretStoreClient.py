import os
import json
import asyncio
from typing import Any

from fastmcp import Client


def _required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"{name} is not configured")

    return value


def _positive_int_env(name: str, default: int) -> int:
    """
    Read a positive integer environment variable with fallback.
    """
    raw_value = os.getenv(name)

    if raw_value is None or not raw_value.strip():
        return default

    value = int(raw_value)

    if value <= 0:
        raise RuntimeError(f"{name} must be greater than 0")

    return value


SECRET_STORE_MCP_URL = _required_env("SECRET_STORE_MCP_URL")
SECRET_STORE_MCP_MAX_CONCURRENCY = _positive_int_env("SECRET_STORE_MCP_MAX_CONCURRENCY", 1)
_SECRET_STORE_CLIENT_LOCK = asyncio.Lock()
_SECRET_STORE_CALL_SEMAPHORE = asyncio.Semaphore(SECRET_STORE_MCP_MAX_CONCURRENCY)
_secret_store_client_cm = None
_secret_store_client = None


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


async def _get_secret_store_client() -> Client:
    """
    Lazily initialize and reuse a single FastMCP client for the secret store.

    This avoids opening a new network connection for every secret operation,
    which reduces connection churn and request pile-up under load.
    """
    global _secret_store_client_cm, _secret_store_client

    if _secret_store_client is not None:
        return _secret_store_client

    async with _SECRET_STORE_CLIENT_LOCK:
        if _secret_store_client is not None:
            return _secret_store_client

        client_cm = Client(SECRET_STORE_MCP_URL)
        client = await client_cm.__aenter__()

        _secret_store_client_cm = client_cm
        _secret_store_client = client

    return _secret_store_client


async def close_secret_store_client() -> None:
    """
    Close the shared FastMCP client if it has been initialized.

    This should be called during application shutdown when a cleanup hook is available.
    """
    global _secret_store_client_cm, _secret_store_client

    if _secret_store_client_cm is None:
        return

    async with _SECRET_STORE_CLIENT_LOCK:
        if _secret_store_client_cm is None:
            return

        await _secret_store_client_cm.__aexit__(None, None, None)
        _secret_store_client_cm = None
        _secret_store_client = None


async def _reset_secret_store_client() -> None:
    """
    Drop and close the shared FastMCP client so the next call can reconnect.

    This is used after transport-level failures on the reused client.
    """
    global _secret_store_client_cm, _secret_store_client

    async with _SECRET_STORE_CLIENT_LOCK:
        client_cm = _secret_store_client_cm
        _secret_store_client_cm = None
        _secret_store_client = None

    if client_cm is None:
        return

    await client_cm.__aexit__(None, None, None)


async def call_secret_store_tool(
    tool_name: str,
    payload: dict,
    raise_on_status_error: bool = True,
) -> dict:
    """
    Execute a secret-store MCP tool call using the shared FastMCP client.

    When raise_on_status_error is False, the parsed MCP payload is returned even
    for non-2xx status codes so validation flows can surface the raw failure.
    """
    last_error = None

    async with _SECRET_STORE_CALL_SEMAPHORE:
        for attempt in range(2):
            client = await _get_secret_store_client()

            try:
                result = await client.call_tool(tool_name, payload)
                break
            except Exception as exc:
                last_error = exc

                if attempt == 0:
                    await _reset_secret_store_client()
                    continue

                raise RuntimeError(f"{tool_name} failed after reconnect attempt") from exc

    if last_error is not None and 'result' not in locals():
        raise RuntimeError(f"{tool_name} failed") from last_error

    data = parse_mcp_result(result)

    if raise_on_status_error and int(data.get("status_code", 500)) >= 400:
        raise RuntimeError(data.get("message") or f"{tool_name} failed")

    return data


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

    return await call_secret_store_tool("create_secret", payload)


async def fetch_secret_from_store(name: str) -> dict:
    """
    Fetch secret values from external secret store.
    """
    if not name or not name.strip():
        raise ValueError("Secret name must not be empty")

    payload = {
        "name": name.strip(),
    }

    return await call_secret_store_tool("fetch_secrets", payload)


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

    return await call_secret_store_tool("update_secret", payload)
