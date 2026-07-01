import asyncio
import os
from pymilvus import connections
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.appConfigServicegraphql import get_config_by_type_and_name

# Hard wall-clock cap on connect attempts (seconds). Enforced by asyncio.
MILVUS_CONNECT_TIMEOUT = float(os.getenv("MILVUS_CONNECT_TIMEOUT", "10"))


async def _fetch_milvus_connection_config() -> dict:
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    milvus_config = await get_config_by_type_and_name(db_pool, "VECTOR", "MILVUS")

    if not milvus_config:
        raise ValueError("Milvus config not found")

    config_data = milvus_config.get("config_data") or {}
    secret_data = milvus_config.get("secret_data") or {}
    print(config_data)
    print(secret_data)

    return {
        "host": config_data.get("host") or config_data.get("url"),
        "port": config_data.get("port"),
        "username": secret_data.get("username"),
        "password": secret_data.get("password"),
        "collection": config_data.get("collection"),
    }


def _blocking_connect(cfg: dict) -> None:
    connections.connect(
        alias="default",
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["username"],
        password=cfg["password"],
    )


async def connect_to_milvus() -> bool:
    """
    Connect to Milvus server. Returns False on any failure so callers can
    degrade gracefully instead of taking the whole pod down.
    """
    try:
        if connections.has_connection("default"):
            return True

        cfg = await _fetch_milvus_connection_config()

        if not cfg.get("host") or not cfg.get("port"):
            print("Milvus Connection skipped: host/port not configured.")
            return False

        # asyncio-enforced timeout that always fires, even if pymilvus/DNS/TCP hang.
        await asyncio.wait_for(
            asyncio.to_thread(_blocking_connect, cfg),
            timeout=MILVUS_CONNECT_TIMEOUT,
        )
        return True

    except asyncio.TimeoutError:
        print(f"Milvus Connection timed out after {MILVUS_CONNECT_TIMEOUT}s")
        try:
            connections.disconnect("default")
        except Exception:
            pass
        return False
    except Exception as e:
        print(f"Milvus Connection failed: {e}")
        try:
            connections.disconnect("default")
        except Exception:
            pass
        return False
