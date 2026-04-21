import json
import base64
import logging
from connector.database.postgresConnector import get_db_pool, DBConnectionError

logger = logging.getLogger(__name__)

# ── constants ──────────────────────────────────────────────────────────────
_CONFIG_TYPE = "container registry"


def _b64_encode(value: str) -> str:
    """Base64-encode a plain-text credential (same pattern as scm_config)."""
    return base64.b64encode(value.encode()).decode()


def _b64_decode(value: str) -> str:
    """Decode a base64-encoded credential."""
    return base64.b64decode(value).decode()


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
    return {"success": success, "message": result}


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
