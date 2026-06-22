import json
from services.encryption.encryptionData import encrypt_key, decrypt_key


def encrypt_config_secretstore_data(config_data: dict) -> dict:
    """Encrypt all values in config_data, keys remain plain."""
    encrypted = {}

    for k, v in config_data.items():
        val_str = str(v)
        encrypted_val, ok = encrypt_key(val_str)

        if not ok:
            raise ValueError(f"Encryption failed for key '{k}': {encrypted_val}")

        encrypted[k] = encrypted_val

    return encrypted


def decrypt_config_secretstore_data(config_data: dict) -> dict:
    """Decrypt all values in config_data."""
    if not config_data:
        return config_data

    decrypted = {}

    for k, v in config_data.items():
        decrypted_val, ok = decrypt_key(str(v))

        if not ok:
            raise ValueError(f"Decryption failed for key '{k}': {decrypted_val}")

        decrypted[k] = decrypted_val

    return decrypted


def _row_to_dict(row) -> dict:
    """Convert asyncpg Record to plain dict, decrypt config_data values."""
    d = dict(row)

    if d.get("config_data"):
        raw = d["config_data"]

        if isinstance(raw, str):
            raw = json.loads(raw)

        d["config_data"] = decrypt_config_secretstore_data(raw)

    if d.get("created_at"):
        d["created_at"] = str(d["created_at"])

    if d.get("updated_at"):
        d["updated_at"] = str(d["updated_at"])

    return d


async def create_app_config_secretstore(pool, data: dict) -> int:
    if "config_data" in data and data["config_data"]:
        data["config_data"] = encrypt_config_secretstore_data(data["config_data"])

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO neump.app_configurations 
                (config_type, config_name, config_data, is_active)
            VALUES 
                ($1, $2, $3, $4)
            RETURNING id
            """,
            data["config_type"],
            data["config_name"],
            json.dumps(data["config_data"]),
            data.get("is_active", True),
        )

    return row["id"]


async def update_app_config_secretstore(pool, config_id: int, data: dict):
    if "config_data" in data and data["config_data"]:
        data["config_data"] = encrypt_config_secretstore_data(data["config_data"])

    fields = []
    values = []
    i = 1

    for key in ("config_type", "config_name", "config_data", "is_active"):
        if key in data and data[key] is not None:
            val = json.dumps(data[key]) if key == "config_data" else data[key]
            fields.append(f"{key} = ${i}")
            values.append(val)
            i += 1

    if not fields:
        return None

    values.append(config_id)

    query = f"""
        UPDATE neump.app_configurations
        SET {', '.join(fields)}
        WHERE id = ${i}
        RETURNING id
    """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, *values)

    return row["id"] if row else None


async def delete_app_config_secretstore(pool, config_id: int) -> str:
    async with pool.acquire() as conn:
        result = await conn.execute(
            """
            DELETE FROM neump.app_configurations
            WHERE id = $1
            """,
            config_id
        )

    return result


async def get_config_secretstore_by_type_and_name(
    pool,
    config_type: str,
    config_name: str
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
            config_name
        )

    return _row_to_dict(row) if row else None


async def get_config_secretstore_by_id(pool, config_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT *
            FROM neump.app_configurations
            WHERE id = $1
            """,
            config_id
        )

    return _row_to_dict(row) if row else None


async def get_all_config_secretstores_by_type(pool, config_type: str):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT *
            FROM neump.app_configurations
            WHERE config_type = $1
            """,
            config_type
        )

    return [_row_to_dict(r) for r in rows] if rows else None
