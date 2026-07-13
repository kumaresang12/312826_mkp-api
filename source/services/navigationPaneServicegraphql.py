from asyncpg import Pool


async def get_all_navigation_panes(pool: Pool):

    async with pool.acquire() as conn:

        rows = await conn.fetch("""

            SELECT navigation_pane_id,
                   navigation_pane_name,
                   navigation_pane_description,
                   is_active
            FROM neump.navigation_pane_configuration
            ORDER BY navigation_pane_id

        """)

        return [dict(row) for row in rows]


async def get_active_navigation_panes(pool: Pool):

    async with pool.acquire() as conn:

        rows = await conn.fetch("""

            SELECT navigation_pane_id,
                   navigation_pane_name,
                   navigation_pane_description,
                   is_active
            FROM neump.navigation_pane_configuration
            WHERE is_active = TRUE
            ORDER BY navigation_pane_id

        """)

        return [dict(row) for row in rows]


async def get_navigation_pane_by_id(pool: Pool, navigation_pane_id: int):

    async with pool.acquire() as conn:

        row = await conn.fetchrow("""

            SELECT navigation_pane_id,
                   navigation_pane_name,
                   navigation_pane_description,
                   is_active
            FROM neump.navigation_pane_configuration
            WHERE navigation_pane_id = $1

        """, navigation_pane_id)

        return dict(row) if row else None


async def create_navigation_pane(pool: Pool, data: dict):

    async with pool.acquire() as conn:

        return await conn.fetchval("""

            INSERT INTO neump.navigation_pane_configuration
            (navigation_pane_name,
             navigation_pane_description,
             is_active)

            VALUES ($1,$2,$3)

            RETURNING navigation_pane_id

        """,

        data["navigation_pane_name"],
        data.get("navigation_pane_description"),
        data.get("is_active", True)
        )


async def update_navigation_pane(pool: Pool, navigation_pane_id: int, data: dict):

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

            UPDATE neump.navigation_pane_configuration
            SET {', '.join(fields)}
            WHERE navigation_pane_id = ${index}
            RETURNING navigation_pane_id

        """

        values.append(navigation_pane_id)

        return await conn.fetchval(query, *values)


async def delete_navigation_pane(pool: Pool, navigation_pane_id: int):

    async with pool.acquire() as conn:

        return await conn.execute(
            """
            DELETE FROM neump.navigation_pane_configuration
            WHERE navigation_pane_id = $1
            """,
            navigation_pane_id
        )


async def save_navigation_pane_config(pool: Pool, panes: list):

    async with pool.acquire() as conn:

        async with conn.transaction():

            values = [
                (
                    pane["is_active"],
                    pane["navigation_pane_id"]
                )
                for pane in panes
            ]

            await conn.executemany("""

                UPDATE neump.navigation_pane_configuration
                SET is_active = $1
                WHERE navigation_pane_id = $2

            """, values)

        return len(values)
