import json
import os
import re
from typing import Any

from services.encryption.encryptionData import encrypt_key, decrypt_key
from services.secretStore.secretStoreClient import (
    create_secret_in_store,
    fetch_secret_from_store,
    update_secret_in_store,
)


def _normalize_secret_name_part(value: str) -> str:
    """
    Normalize config_type/config_name for safe secret-store paths.

    Examples:
      "AZURE OPENAI" -> "AZURE-OPENAI"
      "github/main" -> "github-main"
    """
    if not value or not value.strip():
        raise ValueError("Secret name part must not be empty")

    normalized = value.strip()
    normalized = re.sub(r"[^A-Za-z0-9_.-]+", "-", normalized)
    normalized = normalized.strip("-")

    if not normalized:
        raise ValueError("Secret name part must contain at least one valid character")

    return normalized


def build_app_config_secret_name(config_type: str, config_name: str) -> str:
    """
    Build secret-store name using environment prefix.

    Format:
      riaimkp/{ENVIRONMENT}/{config_type}/{config_name}

    Example:
      riaimkp/dev/llm/AZUREOPENAI
    """
    environment = os.getenv("ENVIRONMENT")

    if not environment or not environment.strip():
        raise RuntimeError("ENVIRONMENT variable is not configured")

    safe_config_type = _normalize_secret_name_part(config_type)
    safe_config_name = _normalize_secret_name_part(config_name)

    return f"riaimkp/{environment.strip()}/{safe_config_type}/{safe_config_name}"


def encrypt_config_data(config_data: dict) -> dict:
    """
    Encrypt all values in config_data.
    Keys remain plain.
    """
    encrypted = {}

    for key, value in config_data.items():
        val_str = str(value)
        encrypted_val, ok = encrypt_key(val_str)

        if not ok:
            raise ValueError(f"Encryption failed for key '{key}': {encrypted_val}")

        encrypted[key] = encrypted_val

    return encrypted


def decrypt_config_data(config_data: dict) -> dict:
    """
    Decrypt all values in config_data.
    """
    if not config_data:
        return config_data

    decrypted = {}

    for key, value in config_data.items():
        decrypted_val, ok = decrypt_key(str(value))

        if not ok:
            raise ValueError(f"Decryption failed for key '{key}': {decrypted_val}")

        decrypted[key] = decrypted_val

    return decrypted


async def enrich_row_with_secret_data(row_dict: dict[str, Any]) -> dict[str, Any]:
    """
    Fetch secret_data from external secret store using secret_name stored in DB.
    """
    secret_name = row_dict.get("secret_name")

    if not secret_name:
        row_dict["secret_data"] = None
        return row_dict

    try:
        secret_response = await fetch_secret_from_store(secret_name)
        print("++++++++++++SECRET RESPONSE++++++++++")
        print(secret_response)
        row_dict["secret_data"] = secret_response.get("data")
    except Exception as e:
        print("+++++++++======SECRET ERROR ++++++=======")
        print(str(e))
        row_dict["secret_data"] = None

    return row_dict


async def _row_to_dict(row, include_secret_data: bool = True) -> dict:
    """
    Convert asyncpg Record to plain dict.
    Decrypt config_data values.
    Attach secret_data from external secret store.
    """
    data = dict(row)

    if data.get("config_data"):
        raw = data["config_data"]

        if isinstance(raw, str):
            raw = json.loads(raw)

        data["config_data"] = decrypt_config_data(raw)

    if data.get("created_at"):
        data["created_at"] = str(data["created_at"])

    if data.get("updated_at"):
        data["updated_at"] = str(data["updated_at"])

    if include_secret_data:
        data = await enrich_row_with_secret_data(data)
        print("============data after enrich================")
        print(data)
    else:
        data["secret_data"] = None

    return data


async def create_app_config(pool, data: dict) -> int:
    """
    Create app config.

    config_data:
      Stored in Postgres after encryption.

    secret_data:
      Stored in external MCP secret store.
      Generated secret_name is stored in Postgres.
    """
    secret_data = data.pop("secret_data", None)

    if "config_data" not in data or not data["config_data"]:
        raise ValueError("config_data must be provided")

    if not isinstance(data["config_data"], dict):
        raise ValueError("config_data must be a dictionary")

    data["config_data"] = encrypt_config_data(data["config_data"])

    if secret_data is not None:
        if not isinstance(secret_data, dict) or not secret_data:
            raise ValueError("secret_data must be a non-empty dictionary")

    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                INSERT INTO neump.app_configurations (
                    config_type,
                    config_name,
                    config_data,
                    is_active
                )
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                data["config_type"],
                data["config_name"],
                json.dumps(data["config_data"]),
                data.get("is_active", True),
            )

            config_id = row["id"]

            if secret_data is not None:
                secret_name = build_app_config_secret_name(
                    data["config_type"],
                    data["config_name"],
                )

                await create_secret_in_store(secret_name, secret_data)

                await conn.execute(
                    """
                    UPDATE neump.app_configurations
                    SET secret_name = $1
                    WHERE id = $2
                    """,
                    secret_name,
                    config_id,
                )

    return config_id


async def update_app_config(pool, config_id: int, data: dict):
    """
    Update app config.

    config_data:
      - encrypted and updated in Postgres.

    secret_data:
      - if secret_name already exists in DB, update existing secret in secret store.
      - if secret_name does not exist, create a new secret and store secret_name in DB.

    Existing secret key behavior:
      - replace_all=False means merge behavior.
      - Existing keys provided in secret_data are overwritten.
      - Existing keys not provided remain unchanged.
      - New keys are added.
    """
    secret_data = data.pop("secret_data", None)

    async with pool.acquire() as conn:
        async with conn.transaction():
            existing = await conn.fetchrow(
                """
                SELECT *
                FROM neump.app_configurations
                WHERE id = $1
                """,
                config_id,
            )

            if not existing:
                return None

            existing_dict = dict(existing)

            if secret_data is not None:
                if not isinstance(secret_data, dict) or not secret_data:
                    raise ValueError("secret_data must be a non-empty dictionary")

                secret_name = existing_dict.get("secret_name")

                if secret_name:
                    await update_secret_in_store(
                        name=secret_name,
                        updates=secret_data,
                        replace_all=False,
                    )
                else:
                    effective_config_type = data.get(
                        "config_type",
                        existing_dict["config_type"],
                    )

                    effective_config_name = data.get(
                        "config_name",
                        existing_dict["config_name"],
                    )

                    secret_name = build_app_config_secret_name(
                        effective_config_type,
                        effective_config_name,
                    )

                    await create_secret_in_store(
                        name=secret_name,
                        key_pairs=secret_data,
                    )

                    await conn.execute(
                        """
                        UPDATE neump.app_configurations
                        SET secret_name = $1
                        WHERE id = $2
                        """,
                        secret_name,
                        config_id,
                    )

            if "config_data" in data and data["config_data"]:
                if not isinstance(data["config_data"], dict):
                    raise ValueError("config_data must be a dictionary")

                data["config_data"] = encrypt_config_data(data["config_data"])

            fields = []
            values = []
            param_index = 1

            for key in ("config_type", "config_name", "config_data", "is_active"):
                if key in data and data[key] is not None:
                    value = json.dumps(data[key]) if key == "config_data" else data[key]

                    fields.append(f"{key} = ${param_index}")
                    values.append(value)
                    param_index += 1

            if not fields and secret_data is None:
                return None

            if not fields and secret_data is not None:
                return config_id

            values.append(config_id)

            query = f"""
                UPDATE neump.app_configurations
                SET {", ".join(fields)}
                WHERE id = ${param_index}
                RETURNING id
            """

            row = await conn.fetchrow(query, *values)

    return row["id"] if row else None


async def delete_app_config(pool, config_id: int) -> str:
    """
    Delete app config from Postgres.

    Note:
      This does not delete the secret from the external secret store.
      Add delete_secret_from_store() if your MCP supports secret deletion.
    """
    async with pool.acquire() as conn:
        result = await conn.execute(
            """
            DELETE FROM neump.app_configurations
            WHERE id = $1
            """,
            config_id,
        )

    return result


async def get_config_by_type_and_name(
    pool,
    config_type: str,
    config_name: str,
):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT *
            FROM neump.app_configurations
            WHERE config_type = $1
              AND config_name = $2
            """,
            config_type,
            config_name,
        )

    return await _row_to_dict(row) if row else None


async def get_config_by_id(pool, config_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT *
            FROM neump.app_configurations
            WHERE id = $1
            """,
            config_id,
        )

    return await _row_to_dict(row) if row else None


async def get_all_configs_by_type(pool, config_type: str):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT *
            FROM neump.app_configurations
            WHERE config_type = $1
            """,
            config_type,
        )

    if not rows:
        return None

    return [await _row_to_dict(row) for row in rows]
