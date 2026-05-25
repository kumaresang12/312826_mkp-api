from asyncpg import Pool


async def get_users(pool: Pool):
    async with pool.acquire() as connection:
        query = """
            SELECT
                user_id,
                kc_user_id,
                user_name,
                is_active,
                created_at,
                updated_at
            FROM neump.users
            ORDER BY user_id
        """
        rows = await connection.fetch(query)
        return [dict(row) for row in rows]


async def get_user_by_id(pool: Pool, user_id: int):
    async with pool.acquire() as connection:
        query = """
            SELECT
                user_id,
                kc_user_id,
                user_name,
                is_active,
                created_at,
                updated_at
            FROM neump.users
            WHERE user_id = $1
        """
        row = await connection.fetchrow(query, user_id)
        return dict(row) if row else None


async def create_user(pool: Pool, input):
    async with pool.acquire() as connection:
        query = """
            INSERT INTO neump.users (
                kc_user_id,
                user_name
            )
            VALUES ($1, $2)
        """
        return await connection.execute(
            query,
            input.kc_user_id,
            input.user_name
        )


async def update_user(pool: Pool, user_id: int, input):
    async with pool.acquire() as connection:
        query = """
            UPDATE neump.users
            SET
                kc_user_id = $1,
                user_name = $2,
                is_active = $3,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = $4
        """
        return await connection.execute(
            query,
            input.kc_user_id,
            input.user_name,
            input.is_active,
            user_id
        )


async def delete_user(pool: Pool, user_id: int):
    async with pool.acquire() as connection:
        query = """
            DELETE FROM neump.users
            WHERE user_id = $1
        """
        return await connection.execute(query, user_id)
