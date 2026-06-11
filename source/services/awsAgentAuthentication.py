import os
import json
import base64
import logging
from fastmcp import Client
from services.appConfigServicegraphql import get_config_by_type_and_name

logger = logging.getLogger(__name__)

_DEFAULT_PREFIX = "agent-authentication/"
_DEFAULT_REGION = "us-east-1"
_DEFAULT_MCP_URL = "http://secretstoremcp.ethan.svc.cluster.local:9000/secretstoremcp"
SECRETSTORE_CONFIG_TYPE = "SECRETSTORE"
SECRETSTORE_CONFIG_NAME = "AWS"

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


async def _build_credentials(pool) -> str:
    config = await get_config_by_type_and_name(pool, SECRETSTORE_CONFIG_TYPE, SECRETSTORE_CONFIG_NAME)
    
    logger.info(f"Config retrieved: {config}")
    
    if not config:
        raise ValueError(f"Secret store configuration not found for {SECRETSTORE_CONFIG_TYPE}/{SECRETSTORE_CONFIG_NAME}")
    
    # appConfigServicegraphql.py returns decrypted config_data
    config_data = config.get("config_data")
    
    if not config_data:
        raise ValueError(f"config_data not found for {SECRETSTORE_CONFIG_TYPE}/{SECRETSTORE_CONFIG_NAME}")
    
    # config_data should already be a dict (decrypted by _row_to_dict)
    if isinstance(config_data, str):
        try:
            config_data = json.loads(config_data)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in config_data: {e}")
    
    logger.info(f"Config data keys: {list(config_data.keys())}")
    
    payload = {
        "access_key": config_data.get("access_key", ""),
        "secret_key": config_data.get("secret_key", ""),
        "region": config_data.get("region", _DEFAULT_REGION),
        "kms_key_id": config_data.get("kms_key", ""),
    }
    
    logger.info(f"Built payload successfully")
    
    return base64.b64encode(json.dumps(payload).encode()).decode()

def normalize_auth_type(auth_type: str) -> str:
    if not auth_type:
        raise ValueError("auth_type is required")
    return auth_type.strip().lower()


def build_agent_auth_secret_name(agent_authentication_id: int) -> str:
    prefix = os.getenv("AWS_SECRET_NAME_PREFIX", _DEFAULT_PREFIX)
    return f"{prefix}{agent_authentication_id}"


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
    print("auth_type:", resolved_auth_type)
    print("secret_fields:", secret_fields)
    print("incoming_data:", data)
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
    logger.info(
        "store_agent_auth_secret called. secret_name=%s, keys=%s",
        secret_name,
        list(secret_data.keys()) if secret_data else [],
    )

    if not secret_data:
        logger.error("No secret_data provided for secret_name=%s", secret_name)
        return {
            "success": False,
            "message": "No secret fields provided.",
            "secret_name": secret_name,
        }

    credentials = await _build_credentials(pool)

    try:
        async with Client(_mcp_url()) as client:
            logger.info("Calling create_secret MCP tool. secret_name=%s", secret_name)

            result = _extract_tool_result(
                await client.call_tool(
                    "create_secret",
                    {
                        "credentials": credentials,
                        "name": secret_name,
                        "key_pairs": secret_data,
                    },
                )
            )

            logger.info(
                "create_secret MCP response. secret_name=%s, status_code=%s, message=%s",
                secret_name,
                result.get("status_code"),
                result.get("message"),
            )

            if result.get("status_code") == 400 and "ResourceExistsException" in result.get("message", ""):
                logger.info("Secret already exists. Calling update_secret. secret_name=%s", secret_name)

                result = _extract_tool_result(
                    await client.call_tool(
                        "update_secret",
                        {
                            "credentials": credentials,
                            "name": secret_name,
                            "updates": secret_data,
                            "replace_all": False,
                        },
                    )
                )

                logger.info(
                    "update_secret MCP response. secret_name=%s, status_code=%s, message=%s",
                    secret_name,
                    result.get("status_code"),
                    result.get("message"),
                )

        if result.get("status_code") == 200:
            verify_result = await retrieve_agent_auth_secret(pool, secret_name)

            logger.info(
                "Post-store fetch verification. secret_name=%s, success=%s, keys=%s, message=%s",
                secret_name,
                verify_result.get("success"),
                list((verify_result.get("data") or {}).keys()),
                verify_result.get("message"),
            )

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
        logger.exception("Failed to store agent auth secret. secret_name=%s", secret_name)
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
        }


async def retrieve_agent_auth_secret(pool, secret_name: str) -> dict:
    credentials = await _build_credentials(pool)

    logger.info("retrieve_agent_auth_secret called. secret_name=%s", secret_name)

    try:
        async with Client(_mcp_url()) as client:
            logger.info("Calling fetch_secrets MCP tool. secret_name=%s", secret_name)

            result = _extract_tool_result(
                await client.call_tool(
                    "fetch_secrets",
                    {
                        "credentials": credentials,
                        "name": secret_name,
                    },
                )
            )

        logger.info(
            "fetch_secrets MCP response. secret_name=%s, status_code=%s, message=%s, keys=%s",
            secret_name,
            result.get("status_code"),
            result.get("message"),
            list((result.get("data") or {}).keys()),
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
        logger.exception("Failed to retrieve agent auth secret. secret_name=%s", secret_name)
        return {
            "success": False,
            "message": str(e),
            "secret_name": secret_name,
            "data": {},
        }
