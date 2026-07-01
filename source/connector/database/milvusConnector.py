import os
from pymilvus import connections
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.appConfigServicegraphql import get_config_by_type_and_name

# Fail fast so an unreachable Milvus doesn't block API workers.
MILVUS_CONNECT_TIMEOUT = float("10")


async def _fetch_milvus_connection_config() -> dict:
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    milvus_config = await get_config_by_type_and_name(db_pool, "VECTOR", "MILVUS")

    if not milvus_config:
        raise ValueError("Milvus config not found")

    config_data = milvus_config.get("config_data") or {}
    secret_data = milvus_config.get("secret_data") or {}

    return {
        "host": config_data.get("host") or config_data.get("url"),
        "port": config_data.get("port"),
        "username": secret_data.get("username"),
        "password": secret_data.get("password"),
        "collection": config_data.get("collection"),
    }


async def connect_to_milvus() -> bool:
    """
    Connect to Milvus server. Returns False on any failure so callers can
    degrade gracefully instead of taking the whole pod down.
    """
    try:
        if connections.has_connection("default"):
            return True

        connection_config = await _fetch_milvus_connection_config()

        if not connection_config.get("host") or not connection_config.get("port"):
            print("Milvus Connection skipped: host/port not configured.")
            return False

        connections.connect(
            alias="default",
            host=connection_config["host"],
            port=connection_config["port"],
            user=connection_config["username"],
            password=connection_config["password"],
            timeout=MILVUS_CONNECT_TIMEOUT,
        )
        return True
    except Exception as e:
        print(f"Milvus Connection failed: {e}")
        try:
            connections.disconnect("default")
        except Exception:
            pass
        return False
