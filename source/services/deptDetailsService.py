from asyncpg import Pool

async def get_dept_details(pool: Pool, department_name: str):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT department_id,
                   department_name,
                   description,
                   is_active
            from neump.get_dept_details($1)
        """, department_name)

        if not row:
            return None

        return dict(row)

