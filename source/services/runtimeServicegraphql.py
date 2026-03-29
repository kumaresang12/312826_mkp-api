from asyncpg import Pool
import json


def validate_json_field(value):
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value)
    except Exception:
        raise ValueError("Invalid JSON provided")


async def create_runtime(pool: Pool, data: dict):

    runtime_type = data.get("runtime_type")

    if runtime_type not in ["managed", "common"]:
        raise ValueError("runtime_type must be either 'managed' or 'common'")

    # Conditional validation
    if runtime_type == "managed":
        if not data.get("cloud_provider") or not data.get("runtime_service"):
            raise ValueError(
                "cloud_provider and runtime_service are required for managed runtime"
            )

    elif runtime_type == "common":
        if not data.get("namespace") or not data.get("runtime_service"):
            raise ValueError(
                "namespace and runtime_service are required for common runtime"
            )

    # JSON validation
    input_json = validate_json_field(
        data.get("runtime_input_registration_details")
    )

    if input_json is not None:
        input_json = json.dumps(input_json)

    async with pool.acquire() as conn:

        return await conn.fetchval("""
            INSERT INTO neump.runtime_configuration (
                runtime_name,
                description,
                runtime_service,
                runtime_type,
                cloud_provider,
                runtime_input_registration_details,
                namespace,
                status,
                is_active
            )
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            RETURNING runtime_id
        """,
        data["runtime_name"],
        data.get("description"),
        data.get("runtime_service"),
        runtime_type,
        data.get("cloud_provider"),
        input_json,
        data.get("namespace"),
        data.get("status"),
        data.get("is_active", True)
        )


async def update_runtime(pool: Pool, runtime_id: int, data: dict):

    # Fix JSON handling bug
    if "runtime_input_registration_details" in data:
        json_val = validate_json_field(
            data["runtime_input_registration_details"]
        )

        data["runtime_input_registration_details"] = (
            json.dumps(json_val) if json_val is not None else None
        )

    runtime_type = data.get("runtime_type")

    if runtime_type:
        if runtime_type not in ["managed", "common"]:
            raise ValueError("runtime_type must be either 'managed' or 'common'")

        if runtime_type == "managed":
            if "cloud_provider" in data and not data.get("cloud_provider"):
                raise ValueError("cloud_provider is required for managed runtime")

            if "runtime_service" in data and not data.get("runtime_service"):
                raise ValueError("runtime_service is required for managed runtime")

        elif runtime_type == "common":
            if "namespace" in data and not data.get("namespace"):
                raise ValueError("namespace is required for common runtime")

            if "runtime_service" in data and not data.get("runtime_service"):
                raise ValueError("runtime_service is required for common runtime")

    async with pool.acquire() as conn:

        fields = []
        values = []
        index = 1

        for key, value in data.items():
            if value is not None:
                fields.append(f"{key} = ${index}")
                values.append(value)
                index += 1

        fields.append("updated_at = CURRENT_TIMESTAMP")

        if not fields:
            return None

        query = f"""
            UPDATE neump.runtime_configuration
            SET {', '.join(fields)}
            WHERE runtime_id = ${index}
            RETURNING runtime_id
        """

        values.append(runtime_id)

        return await conn.fetchval(query, *values)


async def delete_runtime(pool: Pool, runtime_id: int):

    async with pool.acquire() as conn:

        return await conn.fetchval("""
            UPDATE neump.runtime_configuration
            SET is_active = FALSE,
                updated_at = CURRENT_TIMESTAMP
            WHERE runtime_id = $1
            RETURNING runtime_id
        """, runtime_id)


async def get_all_runtimes(pool: Pool):

    async with pool.acquire() as conn:

        rows = await conn.fetch("""
            SELECT 
                runtime_id,
                runtime_name,
                description,
                runtime_service,
                runtime_type,
                cloud_provider,
                runtime_input_registration_details,
                runtime_output_registration_details,
                namespace,
                status,
                is_active,
                created_at,
                updated_at
            FROM neump.runtime_configuration
            WHERE is_active = TRUE
            ORDER BY runtime_id
        """)

        return [dict(row) for row in rows]
