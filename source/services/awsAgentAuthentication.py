import os
import json
import base64
import logging
from fastmcp import Client
#from services.appConfigServicegraphql import get_config_by_type_and_name

logger = logging.getLogger(__name__)

_DEFAULT_MCP_URL = "http://secretstoremcp.ethan.svc.cluster.local:9000/secretstoremcp"
# SECRETSTORE_CONFIG_TYPE = "SECRETSTORE"
# SECRETSTORE_CONFIG_NAME = "AWS"

AUTH_SECRET_FIELDS = {
    "jwt": ["token"],
    "bearer": ["token"],
    "oauth": ["client_id", "client_secret"],
    "api_key": ["token"],
}


SECRET_REFERENCE_COLUMNS_BY_AUTH_TYPE = {
    "jwt": ["token"],
    "bearer": ["token"],
    "api_key": ["token"],
    "oauth": ["client_id", "client_secret"],
}


def _mcp_url() -> str:
    return os.getenv("SECRET_STORE_MCP_URL", _DEFAULT_MCP_URL).rstrip("/")


# async def _build_credentials(pool) -> str:
#     config = await get_config_by_type_and_name(
#         pool,
#         SECRETSTORE_CONFIG_TYPE,
#         SECRETSTORE_CONFIG_NAME
#     )

#     if not config:
#         raise ValueError(
#             f"Secret store configuration not found for "
#             f"{SECRETSTORE_CONFIG_TYPE}/{SECRETSTORE_CONFIG_NAME}"
#         )

#     config_data = config.get("config_data") or {}
#     secret_data = config.get("secret_data") or {}

#     merged_config = {
#         **config_data,
#         **secret_data
#     }

#     payload = {
#         "access_key": merged_config.get("access_key", ""),
#         "secret_key": merged_config.get("secret_key", ""),
#         "region": merged_config.get("region"),
#         "kms_key_id": (
#             merged_config.get("kms_key")
#             or merged_config.get("kms_key_id")
#             or ""
#         ),
#     }

#     if not payload["access_key"] or not payload["secret_key"]:
#         raise ValueError(
#             "AWS access_key and secret_key are required but not found in configuration"
#         )

#     return base64.b64encode(
#         json.dumps(payload).encode()
#     ).decode()

def normalize_auth_type(auth_type: str) -> str:
    if not auth_type:
        raise ValueError("auth_type is required")
    return auth_type.strip().lower()


def build_agent_auth_secret_name(
    agent_id: int,
    asset_type: str = "agent"
) -> str:

    env_name = os.getenv("ENVIRONMENT", "test01")

    return (
        f"riaimkp/"
        f"{env_name}/"
        f"{asset_type}/"
        f"authentication/"
        f"{agent_id}"
    )


def get_secret_fields_for_auth_type(auth_type: str) -> list[str]:
    auth_type = normalize_auth_type(auth_type)

    if auth_type not in AUTH_SECRET_FIELDS:
        raise ValueError(f"Unsupported auth_type: {auth_type}")

    return AUTH_SECRET_FIELDS[auth_type]


def get_reference_columns_for_auth_type(auth_type: str) -> list[str]:
    auth_type = normalize_auth_type(auth_type)

    if auth_type not in SECRET_REFERENCE_COLUMNS_BY_AUTH_TYPE:
        raise ValueError(f"Unsupported auth_type: {auth_type}")

    return SECRET_REFERENCE_COLUMNS_BY_AUTH_TYPE[auth_type]


def extract_secret_fields_by_auth_type(data: dict, auth_type: str | None = None) -> dict:
    resolved_auth_type = normalize_auth_type(auth_type or data.get("auth_type"))
    secret_fields = get_secret_fields_for_auth_type(resolved_auth_type)
    return {
        field: data.get(field)
        for field in secret_fields
        if data.get(field) not in (None, "")
    }


def remove_all_secret_fields(data: dict) -> dict:
    all_secret_fields = {
        field
        for fields in AUTH_SECRET_FIELDS.values()
        for field in fields
    }

    return {
        key: value
        for key, value in data.items()
        if key not in all_secret_fields
    }


def get_secret_name_from_row(row: dict) -> str | None:
    auth_type = normalize_auth_type(row.get("auth_type"))
    reference_columns = get_reference_columns_for_auth_type(auth_type)

    for column in reference_columns:
        if row.get(column):
            return row[column]

    return None


def apply_secret_reference_to_db_data(db_data: dict, auth_type: str, secret_name: str) -> dict:
    reference_columns = get_reference_columns_for_auth_type(auth_type)

    for column in reference_columns:
        db_data[column] = secret_name

    return db_data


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
        if "error" in response and "jsonrpc" in response:
            err = response["error"]
            return {
                "status_code": 500,
                "message": f"MCP JSON-RPC error: {err.get('message', str(err))}",
            }
        return response

    else:
        raw = str(response)

    try:
        parsed = json.loads(raw)
    except Exception:
        return {
            "status_code": 500,
            "message": raw,
        }

    if isinstance(parsed, dict) and "error" in parsed and "jsonrpc" in parsed:
        err = parsed["error"]
        return {
            "status_code": 500,
            "message": f"MCP JSON-RPC error: {err.get('message', str(err))}",
        }

    return parsed


async def store_agent_auth_secret(pool, secret_name: str, secret_data: dict) -> dict:
    if not secret_data:
        return {
            "success": False,
            "message": "No secret fields provided.",
            "secret_name": secret_name,
        }

    # credentials = await _build_credentials(pool)

    try:
        async with Client(_mcp_url()) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "create_secret",
                    {
                        # "credentials": credentials,
                        "name": secret_name,
                        "key_pairs": secret_data,
                    },
                )
            )

            if result.get("status_code") == 400 and "ResourceExistsException" in result.get("message", ""):
                result = _extract_tool_result(
                    await client.call_tool(
                        "update_secret",
                        {
                            # "credentials": credentials,
                            "name": secret_name,
                            "updates": secret_data,
                            "replace_all": False,
                        },
                    )
                )

        if result.get("status_code") == 200:
            
            return {
                "success": True,
                "message": "Secret stored successfully.",
                "secret_name": secret_name,
            }

        return {
            "success": False,
            "message": result.get("message", "Unknown Secret Store MCP error"),
            "secret_name": secret_name,
        }

    except Exception as e:
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
        }


async def retrieve_agent_auth_secret(pool, secret_name: str) -> dict:
    # credentials = await _build_credentials(pool)

    try:
        async with Client(_mcp_url()) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "fetch_secrets",
                    {
                        # "credentials": credentials,
                        "name": secret_name,
                    },
                )
            )

        if result.get("status_code") == 200:
            return {
                "success": True,
                "message": "Secret retrieved successfully.",
                "secret_name": secret_name,
                "data": result.get("data") or {},
            }

        return {
            "success": False,
            "message": result.get("message", "Unknown Secret Store MCP error"),
            "secret_name": secret_name,
            "data": {},
        }

    except Exception as e:
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
            "data": {},
        }
