from asyncpg import Pool

async def get_all_agent_authentications(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT agent_authentication_id, agent_type, agent_id, agent_name, auth_type,
                   username, password, client_id, client_secret, token_endpoint, token,
                   created_at, updated_at
            FROM neump.agent_authentication
            ORDER BY agent_authentication_id
        """)
        return [dict(row) for row in rows]

async def get_agent_authentication_by_id(pool: Pool, agent_authentication_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT agent_authentication_id, agent_type, agent_id, agent_name, auth_type,
                   username, password, client_id, client_secret, token_endpoint, token,
                   created_at, updated_at
            FROM neump.agent_authentication
            WHERE agent_authentication_id = $1
        """, agent_authentication_id)
        return dict(row) if row else None

async def create_agent_authentication(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            INSERT INTO neump.agent_authentication
            (agent_type, agent_id, agent_name, auth_type, username, password, client_id, client_secret, token_endpoint, token)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            RETURNING agent_authentication_id
        """,
        data["agent_type"],
        data.get("agent_id"),
        data.get("agent_name"),
        data["auth_type"],
        data.get("username"),
        data.get("password"),
        data.get("client_id"),
        data.get("client_secret"),
        data.get("token_endpoint"),
        data.get("token"),
        )

async def update_agent_authentication(pool: Pool, agent_authentication_id: int, data: dict):
    async with pool.acquire() as conn:
        update_fields = []
        values = []
        param_index = 1

        for field in ["auth_type", "username", "password", "client_id", "client_secret", "token_endpoint", "token"]:
            if field in data:
                update_fields.append(f"{field} = ${param_index}")
                values.append(data[field])
                param_index += 1

        if not update_fields:
            return None

        query = f"""
            UPDATE neump.agent_authentication
            SET {', '.join(update_fields)}, updated_at = CURRENT_TIMESTAMP
            WHERE agent_authentication_id = ${param_index}
            RETURNING agent_authentication_id
        """
        values.append(agent_authentication_id)
        return await conn.fetchval(query, *values)

async def delete_agent_authentication(pool: Pool, agent_authentication_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.agent_authentication WHERE agent_authentication_id = $1",
            agent_authentication_id
        )

async def update_agent_authentication_by_agent_name(pool:Pool, agent_id:int, agent_name:str):
    async with pool.acquire() as connection:
        query = """
                UPDATE neump.agent_authentication
	            SET agent_id = $1
                WHERE agent_name = $2
                RETURNING agent_authentication_id
            """
        agent_authentication_id = await connection.fetchval(
            query,
            agent_id,
            agent_name
        )
        return agent_authentication_id if agent_authentication_id else None      
