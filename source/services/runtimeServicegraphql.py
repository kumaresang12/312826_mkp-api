from asyncpg import Pool


async def create_runtime(pool: Pool, data: dict):

    async with pool.acquire() as conn:

        return await conn.fetchval("""
            INSERT INTO neump.runtime_configuration (
                runtime_name,
                endpoint,
                description,
                runtime_framework_name,
                cloud_provider,
                region,
                status,
                is_active
            )
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
            RETURNING runtime_id
        """,
        data["runtime_name"],
        data.get("endpoint"),
        data.get("description"),
        data.get("runtime_framework_name"),
        data.get("cloud_provider"),
        data.get("region"),
        data.get("status"),
        data.get("is_active", True)
        )


async def update_runtime(pool: Pool, runtime_id: int, data: dict):

    async with pool.acquire() as conn:

        fields = []
        values = []
        index = 1

        for key, value in data.items():
            if value is not None:
                fields.append(f"{key} = ${index}")
                values.append(value)
                index += 1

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


async def get_all_runtimes(pool: Pool):

    async with pool.acquire() as conn:

        rows = await conn.fetch("""
            SELECT 
                runtime_id,
                runtime_name,
                endpoint,
                description,
                runtime_framework_name,
                cloud_provider,
                region,
                status,
                is_active,
                created_at,
                updated_at
            FROM neump.runtime_configuration
            WHERE is_active = TRUE
            ORDER BY runtime_id
        """)

        return [dict(row) for row in rows]
