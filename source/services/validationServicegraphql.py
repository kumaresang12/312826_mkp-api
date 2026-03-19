from asyncpg import Pool


async def get_validations_by_department(pool: Pool, department_id: int):

    async with pool.acquire() as conn:

        rows = await conn.fetch("""
            SELECT
                validation_id,
                department_id,
                validation_name,
                description,
                fix_suggestion,
                category,
                is_active,
                is_mandatory,
                url,
                audience,
                asset_type,
                severity,
                contribution_type,
                validation_type
            FROM neump.validation
            WHERE department_id = $1
            ORDER BY validation_id
        """, department_id)

        return [dict(row) for row in rows]

async def get_active_validations_by_department(pool: Pool, department_id: int):

    async with pool.acquire() as conn:

        rows = await conn.fetch("""
            SELECT
                validation_id,
                department_id,
                validation_name,
                description,
                fix_suggestion,
                category,
                is_active,
                is_mandatory,
                url,
                audience,
                asset_type,
                severity,
                contribution_type,
                validation_type
            FROM neump.validation
            WHERE department_id = $1
            AND is_active = TRUE
            ORDER BY validation_id
        """, department_id)

        return [dict(row) for row in rows]

async def get_validations_by_department_asset_contribution(
    pool: Pool,
    department_id: int,
    asset_type: str,
    contribution_type: str
):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT
                validation_id,
                department_id,
                validation_name,
                description,
                fix_suggestion,
                category,
                is_active,
                is_mandatory,
                url,
                audience,
                asset_type,
                severity,
                contribution_type,
                validation_type
            FROM neump.validation
            WHERE is_active = TRUE
              AND department_id = $1
              AND $2 = ANY(asset_type)
              AND $3 = ANY(contribution_type)
            ORDER BY validation_id
        """, department_id, asset_type, contribution_type)

        return [dict(row) for row in rows]
    
async def create_validation(pool: Pool, data: dict):

    async with pool.acquire() as conn:

        return await conn.fetchval("""

            INSERT INTO neump.validation
            (
                department_id,
                validation_name,
                description,
                fix_suggestion,
                category,
                is_active,
                is_mandatory,
                url,
                audience,
                asset_type,
                severity,
                contribution_type,
                validation_type
            )

            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)

            RETURNING validation_id
        """,

        data["department_id"],
        data["validation_name"],
        data.get("description"),
        data.get("fix_suggestion"),
        data.get("category"),
        data.get("is_active", True),
        data.get("is_mandatory", False),
        data.get("url"),
        data["audience"],
        data["asset_type"],
        data["severity"],
        data["contribution_type"],
        data.get("validation_type"),
        )


async def update_validation(pool: Pool, validation_id: int, data: dict):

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
            UPDATE neump.validation
            SET {', '.join(fields)}
            WHERE validation_id = ${index}
            RETURNING validation_id
        """

        values.append(validation_id)

        return await conn.fetchval(query, *values)


async def delete_validation(pool: Pool, validation_id: int):

    async with pool.acquire() as conn:

        return await conn.execute(
            "DELETE FROM neump.validation WHERE validation_id = $1",
            validation_id
        )


async def save_validation_config(pool: Pool, department_id: int, checks: list):

    async with pool.acquire() as conn:

        async with conn.transaction():

            values = [
                (
                    check["is_active"],
                    check["is_mandatory"],
                    check["validation_id"],
                    department_id
                )
                for check in checks
            ]

            await conn.executemany("""

                UPDATE neump.validation
                SET is_active = $1,
                    is_mandatory = $2
                WHERE validation_id = $3
                AND department_id = $4

            """, values)

        return len(values)
