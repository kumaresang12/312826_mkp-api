import os
import json
import base64
from typing import Any

from fastmcp import Client

from connector.database.postgresConnector import get_db_pool

# Change this import path if your file has a different name.
# This service should contain get_config_secretstore_by_type_and_name().
from services.appConfigSecretstoreServicegraphql import get_config_secretstore_by_type_and_name


SECRETSTORE_CONFIG_TYPE = "SECRETSTORE"
SECRETSTORE_CONFIG_NAME = "AWS"


def _required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"{name} is not configured")

    return value


# MCP URL stays in environment variable.
# Important: no trailing comma here.
SECRET_STORE_MCP_URL = _required_env("SECRET_STORE_MCP_URL")


async def get_secretstore_config() -> dict:
    """
    Fetch Secret Store AWS configuration from app_configurations.

    Expected DB AppConfig:
      config_type = SECRETSTORE
      config_name = AWS

    Expected decrypted config_data:
    {
        "access_key": "actual-access-key",
        "secret_key": "actual-secret-key",
        "region": "ap-south-1",
        "kms_key_id": "actual-kms-key-id"
    }
    """
    pool = await get_db_pool()

    app_config = await get_config_secretstore_by_type_and_name(
        pool,
        SECRETSTORE_CONFIG_TYPE,
        SECRETSTORE_CONFIG_NAME,
    )

    if not app_config:
        raise RuntimeError(
            "Secret store config is not configured in app_configurations "
            "for config_type='SECRETSTORE' and config_name='AWS'"
        )

    config_data = app_config.get("config_data")

    if not isinstance(config_data, dict) or not config_data:
        raise RuntimeError("Secret store config_data must be a non-empty dictionary")

    return config_data


def _required_config(config: dict, name: str) -> str:
    value = config.get(name)

    if not value:
        raise RuntimeError(f"Secret store config value '{name}' is not configured")

    return str(value)


async def get_encoded_secret_store_credentials() -> str:
    """
    Fetch Secret Store AWS credentials from AppConfig instead of environment variables.

    MCP URL still comes from:
      SECRET_STORE_MCP_URL

    AppConfig source:
      config_type = SECRETSTORE
      config_name = AWS
    """
    config = await get_secretstore_config()

    credentials = {
        "access_key": _required_config(config, "access_key"),
        "secret_key": _required_config(config, "secret_key"),
        "region": _required_config(config, "region"),
        "kms_key_id": _required_config(config, "kms_key"),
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
        "credentials": await get_encoded_secret_store_credentials(),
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
