from asyncpg import Pool
from services.encryption.encryptionData import decrypt_key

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
            (agent_type, agent_id, agent_name, auth_type, username, password, client_id, client_secret, token_endpoint, token, client_scope, headers, agentcard_endpoint)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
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
        data.get("client_scope"),
        data.get("headers"),
        data.get("agentcard_endpoint"),
        )

async def update_agent_authentication(pool: Pool, agent_authentication_id: int, data: dict):
    async with pool.acquire() as conn:
        update_fields = []
        values = []
        param_index = 1

        for field in ["auth_type", "username", "password", "client_id", "client_secret", "token_endpoint", "token", "agent_id"]:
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

async def get_auth_by_agent_name(db_pool, agent_name):
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT *
            FROM neump.agent_authentication
            WHERE agent_name = $1
            ORDER BY updated_at DESC
            LIMIT 1
        """, agent_name)

        if not row:
            return None

       
        result = dict(row)
        
        fields_to_decrypt = ["username", "password", "client_id", "client_secret", "token"]
        for field in fields_to_decrypt:
            value = result.get(field)
            print("Value: ",value)
            if value is not None and value != "":
                decrypted_value, success = decrypt_key(value)
                print("Decrypted value: ",decrypted_value)
                if success:
                    result[field] = decrypted_value
                else:
                    result[field] = None
        
        return result
