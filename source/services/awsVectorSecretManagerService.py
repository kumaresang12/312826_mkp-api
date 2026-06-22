import os
import json
import base64
import logging

from fastmcp import Client

logger = logging.getLogger(__name__)

_DEFAULT_PREFIX = "vector-db/"
_DEFAULT_REGION = "us-east-1"
_DEFAULT_MCP_URL = "http://secretstoremcp.ethan.svc.cluster.local:9000/secretstoremcp"


def _ensure_sse_url(url: str) -> str:
    return url.rstrip("/")


def _build_secret_name(vector_type: str, url: str, port: int) -> str:
    prefix = os.getenv("AWS_VECTOR_SECRET_NAME_PREFIX", _DEFAULT_PREFIX)
    safe_url = url.replace("://", "_").replace("/", "_").replace(":", "_")
    return f"{prefix}{vector_type}/{safe_url}_{port}"


def _build_credentials() -> str:
    payload = {
        "access_key": os.getenv("AWS_ACCESS_KEY_ID", ""),
        "secret_key": os.getenv("AWS_SECRET_ACCESS_KEY", ""),
        "region": os.getenv("AWS_REGION", _DEFAULT_REGION),
        "kms_key_id": os.getenv("AWS_KMS_KEY_ID", ""),
    }
    return base64.b64encode(json.dumps(payload).encode()).decode()


def _extract_tool_result(response) -> dict:
    if hasattr(response, "structured_content") and isinstance(response.structured_content, dict):
        return response.structured_content

    if hasattr(response, "data") and isinstance(response.data, dict):
        return response.data

    raw = ""

    if hasattr(response, "content") and isinstance(response.content, list) and response.content:
        item = response.content[0]
        raw = item.text if hasattr(item, "text") else str(item)
    elif isinstance(response, list) and response:
        item = response[0]
        raw = item.text if hasattr(item, "text") else str(item)
    elif isinstance(response, dict):
        return response
    else:
        raw = str(response)

    try:
        return json.loads(raw)
    except Exception:
        return {"status_code": 500, "message": raw}


async def store_vector_secret(
    vector_type: str,
    url: str,
    port: int,
    username: str,
    password: str,
) -> dict:
    mcp_url = _ensure_sse_url(os.getenv("SECRET_STORE_MCP_URL", _DEFAULT_MCP_URL))
    secret_name = _build_secret_name(vector_type, url, port)
    credentials = _build_credentials()

    key_pairs = {
        "vector_type": vector_type,
        "url": url,
        "port": str(port),
        "username": username,
        "password": password,
    }

    try:
        async with Client(mcp_url) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "create_secret",
                    {
                        "credentials": credentials,
                        "name": secret_name,
                        "key_pairs": key_pairs,
                    },
                )
            )

            if result.get("status_code") == 400 and "ResourceExistsException" in result.get("message", ""):
                result = _extract_tool_result(
                    await client.call_tool(
                        "update_secret",
                        {
                            "credentials": credentials,
                            "name": secret_name,
                            "updates": key_pairs,
                            "replace_all": True,
                        },
                    )
                )

        if result.get("status_code") == 200:
            return {
                "success": True,
                "message": "Vector DB credentials stored in AWS Secrets Manager.",
                "secret_name": secret_name,
            }

        return {
            "success": False,
            "message": result.get("message", "Unknown Secret Store MCP error"),
            "secret_name": secret_name,
        }

    except Exception as e:
        logger.exception("Failed to store vector secret")
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
        }


async def retrieve_vector_secret(secret_name: str) -> dict:
    mcp_url = _ensure_sse_url(os.getenv("SECRET_STORE_MCP_URL", _DEFAULT_MCP_URL))
    credentials = _build_credentials()

    try:
        async with Client(mcp_url) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "fetch_secrets",
                    {
                        "credentials": credentials,
                        "name": secret_name,
                    },
                )
            )

        if result.get("status_code") == 200:
            return {
                "success": True,
                "message": "Vector DB secret retrieved.",
                "secret_name": secret_name,
                "data": result.get("data"),
            }

        return {
            "success": False,
            "message": result.get("message", "Unknown Secret Store MCP error"),
            "secret_name": secret_name,
            "data": None,
        }

    except Exception as e:
        logger.exception("Failed to retrieve vector secret")
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
            "data": None,
        }


async def update_vector_secret_password(secret_name: str, password: str) -> dict:
    mcp_url = _ensure_sse_url(os.getenv("SECRET_STORE_MCP_URL", _DEFAULT_MCP_URL))
    credentials = _build_credentials()

    try:
        existing_secret = await retrieve_vector_secret(secret_name)

        if not existing_secret["success"] or not existing_secret["data"]:
            return {
                "success": False,
                "message": "Secret not found or could not be retrieved",
                "secret_name": secret_name,
            }

        current_data = existing_secret["data"]
        current_data["password"] = password

        async with Client(mcp_url) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "update_secret",
                    {
                        "credentials": credentials,
                        "name": secret_name,
                        "updates": current_data,
                        "replace_all": True,
                    },
                )
            )

        if result.get("status_code") == 200:
            return {
                "success": True,
                "message": "Vector DB password updated in AWS Secrets Manager.",
                "secret_name": secret_name,
            }

        return {
            "success": False,
            "message": result.get("message", "Unknown Secret Store MCP error"),
            "secret_name": secret_name,
        }

    except Exception as e:
        logger.exception("Failed to update vector secret password")
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
        }
