from asyncpg import Pool

async def get_compliance_checks_by_asset_and_contribution(
    pool: Pool,
    asset_type: str,
    contribution_type: str
):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT compliance_check_id,
                   compliance_check_name,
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
                   compliance_check_type
            FROM neump.compliance_check
            WHERE is_active = TRUE
              AND $1 = ANY(asset_type)
              AND $2 = ANY(contribution_type)
            ORDER BY compliance_check_id
        """, asset_type, contribution_type)

        return [dict(row) for row in rows]


async def get_all_compliance_checks(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT compliance_check_id,
                   compliance_check_name,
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
                   compliance_check_type
            FROM neump.compliance_check
            WHERE is_active = TRUE
            ORDER BY compliance_check_id
        """)
        return [dict(row) for row in rows]


async def get_all_compliance_checks_setting(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT compliance_check_id,
                   compliance_check_name,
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
                   compliance_check_type
            FROM neump.compliance_check
            ORDER BY compliance_check_id
        """)
        return [dict(row) for row in rows]


async def get_compliance_check_by_id(pool: Pool, compliance_check_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT compliance_check_id,
                   compliance_check_name,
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
                   compliance_check_type
            FROM neump.compliance_check
            WHERE compliance_check_id = $1
              AND is_active = TRUE
        """, compliance_check_id)

        return dict(row) if row else None


async def create_compliance_check(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            INSERT INTO neump.compliance_check
            (compliance_check_name,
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
             compliance_check_type)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
            RETURNING compliance_check_id
        """,
        data["compliance_check_name"],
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
        data.get("compliance_check_type"),
        )


async def update_compliance_check(pool: Pool, compliance_check_id: int, data: dict):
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
            UPDATE neump.compliance_check
            SET {', '.join(fields)}
            WHERE compliance_check_id = ${index}
            RETURNING compliance_check_id
        """

        values.append(compliance_check_id)

        return await conn.fetchval(query, *values)


async def delete_compliance_check(pool: Pool, compliance_check_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.compliance_check WHERE compliance_check_id = $1",
            compliance_check_id
        )

async def save_compliance_check_config(pool: Pool, checks: list):
    async with pool.acquire() as conn:
        async with conn.transaction():

            values = [
                (
                    check["is_active"],
                    check["is_mandatory"],
                    check["compliance_check_id"],
                )
                for check in checks
            ]

            await conn.executemany("""
                UPDATE neump.compliance_check
                SET is_active = $1,
                    is_mandatory = $2
                WHERE compliance_check_id = $3
            """, values)

        return len(values)
