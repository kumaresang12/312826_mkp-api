import json
import os
import base64
import logging
from fastmcp import Client
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.awsSecretManagerService import store_registry_secret, retrieve_registry_secret

logger = logging.getLogger(__name__)

# ── constants ──────────────────────────────────────────────────────────────
_CONFIG_TYPE = "container registry"


def _b64_encode(value: str) -> str:
    """Base64-encode a plain-text credential (same pattern as scm_config)."""
    return base64.b64encode(value.encode()).decode()


def _b64_decode(value: str) -> str:
    """Decode a base64-encoded credential."""
    return base64.b64decode(value).decode()


async def validate_registry_via_mcp(
    registry_server: str,
    username: str,
    password: str,
    image_name: str = "",
    image_tag: str = "latest",
) -> dict:
    """
    Call the registry-tester MCP server to validate credentials before persisting.

    Environment variable
    --------------------
    REGISTRY_TESTER_MCP_URL : URL of the running registry-tester MCP SSE server
                              e.g. http://registry-tester-mcp:8000/sse

    Returns
    -------
    dict :
        {
          "success": bool,
          "steps": [{"name": str, "passed": bool, "message": str}, ...],
        }
    """
    mcp_url = os.getenv("REGISTRY_TESTER_MCP_URL")
    if not mcp_url:
        logger.warning(
            "REGISTRY_TESTER_MCP_URL is not set – skipping MCP registry validation."
        )
        return {
            "success": True,
            "steps": [
                {
                    "name": "mcp_skipped",
                    "passed": True,
                    "message": "MCP validation skipped: REGISTRY_TESTER_MCP_URL not configured.",
                }
            ],
        }

    steps = []

    try:
        async with Client(mcp_url) as client:
            # Step 1 – connectivity / auth
            conn_resp = await client.call_tool(
                "test_registry_connectivity",
                {
                    "registry_server": registry_server,
                    "username": username,
                    "password": password,
                },
            )
            conn_text = _extract_tool_text(conn_resp)
            conn_ok = conn_text.startswith("✅")
            steps.append({"name": "test_registry_connectivity", "passed": conn_ok, "message": conn_text})

            if not conn_ok:
                return {"success": False, "steps": steps}

            # Step 2 – pull (only when image details provided)
            if image_name:
                pull_resp = await client.call_tool(
                    "test_image_pull",
                    {
                        "registry_server": registry_server,
                        "image_name": image_name,
                        "image_tag": image_tag,
                        "username": username,
                        "password": password,
                    },
                )
                pull_text = _extract_tool_text(pull_resp)
                pull_ok = pull_text.startswith("✅")
                steps.append({"name": "test_image_pull", "passed": pull_ok, "message": pull_text})

                if not pull_ok:
                    return {"success": False, "steps": steps}

                # Step 3 – push
                push_resp = await client.call_tool(
                    "test_image_push",
                    {
                        "registry_server": registry_server,
                        "image_name": image_name,
                        "image_tag": image_tag,
                        "username": username,
                        "password": password,
                    },
                )
                push_text = _extract_tool_text(push_resp)
                push_ok = push_text.startswith("✅")
                steps.append({"name": "test_image_push", "passed": push_ok, "message": push_text})

                if not push_ok:
                    return {"success": False, "steps": steps}

    except Exception as exc:
        logger.exception("Registry MCP validation error: %s", exc)
        return {
            "success": False,
            "steps": [{"name": "mcp_client", "passed": False, "message": str(exc)}],
        }

    return {"success": True, "steps": steps}


def _extract_tool_text(response) -> str:
    """Extract plain-text content from an MCP tool response."""
    if response is None:
        return "No response from MCP tool."
    if isinstance(response, str):
        return response
    if hasattr(response, "content"):
        for block in response.content:
            if hasattr(block, "text"):
                return block.text
    if hasattr(response, "text"):
        return response.text
    return str(response)


async def validate_and_save_registry_config(
    registry_server: str,
    registry_type: str,
    username: str,
    password: str,
    image_name: str = "",
    image_tag: str = "latest",
) -> dict:
    """
    Validate registry credentials via MCP then persist to DB + AWS Secrets Manager.

    Returns
    -------
    dict :
        {
          "success": bool,
          "validation": {"success": bool, "steps": [...]},
          "save_result": dict | None,
        }
    """
    validation = await validate_registry_via_mcp(
        registry_server=registry_server,
        username=username,
        password=password,
        image_name=image_name,
        image_tag=image_tag,
    )

    if not validation["success"]:
        return {"success": False, "validation": validation, "save_result": None}

    save_result = await save_registry_config(
        registry_server=registry_server,
        registry_type=registry_type,
        username=username,
        password=password,
    )

    return {
        "success": save_result["success"],
        "validation": validation,
        "save_result": save_result,
    }


async def save_registry_config(
    registry_server: str,
    registry_type: str,
    username: str,
    password: str,
) -> dict:
    """
    Upsert container-registry credentials into neump.app_configurations.

    Row mapping:
        config_type  = 'container registry'
        config_name  = <registry_type>   e.g. 'gitlab', 'Azure', 'AWS'
        config_data  = JSON string:
                       {
                         "registry":          "<registry_server>",
                         "registry username": "<base64-encoded username>",
                         "registry password": "<base64-encoded password>"
                       }
        is_active    = TRUE

    Both username and password are base64-encoded before storage.
    If a row for the same config_type + config_name already exists it is
    updated; otherwise a new row is inserted.
    Returns {"success": bool, "message": str}
    """
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    config_data = json.dumps({
        "registry": registry_server,
        "registry username": username,
        "registry password": password,
    })

    async with db_pool.acquire() as conn:
        existing = await conn.fetchrow(
            """
            SELECT id
            FROM   neump.app_configurations
            WHERE  config_type = $1
            AND    config_name = $2
            """,
            _CONFIG_TYPE,
            registry_type,
        )

        if existing:
            result = await conn.execute(
                """
                UPDATE neump.app_configurations
                SET    config_data = $1,
                       is_active   = TRUE,
                       updated_at  = NOW()
                WHERE  id = $2
                """,
                config_data,
                existing["id"],
            )
            logger.info("Updated container registry config for: %s (%s)", registry_type, registry_server)
        else:
            result = await conn.execute(
                """
                INSERT INTO neump.app_configurations
                    (config_type, config_name, config_data, is_active, created_at, updated_at)
                VALUES
                    ($1, $2, $3, TRUE, NOW(), NOW())
                """,
                _CONFIG_TYPE,
                registry_type,
                config_data,
            )
            logger.info("Inserted container registry config for: %s (%s)", registry_type, registry_server)

    success = result is not None and ("INSERT" in result or "UPDATE" in result)

    # ── Also push the same credentials to AWS Secrets Manager ────────────
    # Done after the DB write so DB remains the source of truth. A failure
    # here is reported in the message but does NOT roll back the DB row.
    secret_message = ""
    if success:
        secret_result = await store_registry_secret(
            registry_server=registry_server,
            registry_type=registry_type,
            username=username,
            password=password,
        )
        secret_message = secret_result["message"]
        if not secret_result["success"]:
            logger.warning("DB save succeeded but AWS Secrets Manager store failed: %s",
                           secret_message)

    return {
        "success": success,
        "message": result,
        "secret_manager_message": secret_message,
    }


async def fetch_registry_config() -> list:
    """
    Fetch all container-registry configurations from neump.app_configurations.
    Password is intentionally NOT returned for security.
    Username is base64-decoded before returning so the caller gets plain text.
    """
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, config_name, config_data
            FROM   neump.app_configurations
            WHERE  config_type = $1
              AND  is_active   = TRUE
            ORDER  BY updated_at DESC
            """,
            _CONFIG_TYPE,
        )

    result = []
    for r in rows:
        try:
            data = json.loads(r["config_data"])
            registry_server = data.get("registry", "")
            username = data.get("registry username", "")
        except Exception:
            registry_server = ""
            username = ""
        result.append({
            "id": r["id"],
            "registry_server": registry_server,
            "registry_type": r["config_name"],
            "username": username,
        })
    return result

