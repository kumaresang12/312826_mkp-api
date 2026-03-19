from asyncpg import Pool
import json


async def create_app_config(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            INSERT INTO neump.app_configurations
            (config_type, config_name, config_data, is_active)
            VALUES ($1, $2, $3::jsonb, $4)
            RETURNING id
        """,
        data["config_type"],
        data["config_name"],
        json.dumps(data["config_data"]),
        data.get("is_active", True)
        )


async def get_config_by_type_and_name(pool: Pool, config_type: str, config_name: str):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT *
            FROM neump.app_configurations
            WHERE config_type = $1
              AND config_name = $2
              AND is_active = TRUE
        """, config_type, config_name)

        return dict(row) if row else None


async def get_config_by_id(pool: Pool, config_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT *
            FROM neump.app_configurations
            WHERE id = $1
        """, config_id)

        return dict(row) if row else None


async def get_all_configs_by_type(pool: Pool, config_type: str):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT *
            FROM neump.app_configurations
            WHERE config_type = $1
            ORDER BY id
        """, config_type)

        return [dict(row) for row in rows]


async def update_app_config(pool: Pool, config_id: int, data: dict):
    async with pool.acquire() as conn:

        fields = []
        values = []
        index = 1

        for key, value in data.items():
            if value is not None:
                if key == "config_data":
                    fields.append(f"{key} = ${index}::jsonb")
                    values.append(json.dumps(value))
                else:
                    fields.append(f"{key} = ${index}")
                    values.append(value)
                index += 1

        if not fields:
            return None

        fields.append("updated_at = CURRENT_TIMESTAMP")

        query = f"""
            UPDATE neump.app_configurations
            SET {', '.join(fields)}
            WHERE id = ${index}
            RETURNING id
        """

        values.append(config_id)

        return await conn.fetchval(query, *values)


async def delete_app_config(pool: Pool, config_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.app_configurations WHERE id = $1",
            config_id
        )
