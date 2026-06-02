import os
import json
import base64
from typing import Any

from fastmcp import Client


def _required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"{name} is not configured")

    return value


# Important: no trailing comma here.
# A trailing comma will make this a tuple and break FastMCP Client().
SECRET_STORE_MCP_URL = _required_env("SECRET_STORE_MCP_URL")


async def get_encoded_secret_store_credentials() -> str:
    credentials = {
        "access_key": _required_env("SECRET_STORE_ACCESS_KEY"),
        "secret_key": _required_env("SECRET_STORE_SECRET_KEY"),
        "region": _required_env("SECRET_STORE_REGION"),
        "kms_key_id": _required_env("SECRET_STORE_KMS_KEY_ID"),
    }

    json_credentials = json.dumps(credentials)
    return base64.b64encode(json_credentials.encode("utf-8")).decode("utf-8")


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

    Example:
    {
        "token": "actual-token",
        "client_secret": "actual-secret",
        "api_key": "actual-api-key"
    }
    """
    if not name or not name.strip():
        raise ValueError("Secret name must not be empty")

    if not isinstance(key_pairs, dict) or not key_pairs:
        raise ValueError("key_pairs must be a non-empty dictionary")

    payload = {
        "credentials": await get_encoded_secret_store_credentials(),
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
        "credentials": await get_encoded_secret_store_credentials(),
        "name": name.strip(),
    }

    async with Client(SECRET_STORE_MCP_URL) as client:
        result = await client.call_tool("fetch_secrets", payload)

    data = parse_mcp_result(result)

    if int(data.get("status_code", 500)) >= 400:
        raise RuntimeError(data.get("message") or "Secret fetch failed")

    return data
