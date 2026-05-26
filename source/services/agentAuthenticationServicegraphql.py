from asyncpg import Pool

from services.awsAgentAuthentication import (
    build_agent_auth_secret_name,
    extract_secret_fields_by_auth_type,
    remove_all_secret_fields,
    store_agent_auth_secret,
    retrieve_agent_auth_secret,
    get_secret_name_from_row,
    apply_secret_reference_to_db_data,
)


async def _hydrate_secret_fields(result: dict) -> dict:
    secret_name = get_secret_name_from_row(result)

    if not secret_name:
        return result

    secret_result = await retrieve_agent_auth_secret(secret_name)

    if secret_result["success"]:
        result.update(secret_result["data"])

    return result


async def get_all_agent_authentications(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT agent_authentication_id,
                   agent_type,
                   agent_id,
                   agent_name,
                   auth_type,
                   username,
                   password,
                   client_id,
                   client_secret,
                   token_endpoint,
                   token,
                   client_scope,
                   headers,
                   agentcard_endpoint,
                   created_at,
                   updated_at
            FROM neump.agent_authentication
            ORDER BY agent_authentication_id
        """)

        results = []

        for row in rows:
            result = dict(row)
            result = await _hydrate_secret_fields(result)
            results.append(result)

        return results


async def get_agent_authentication_by_id(pool: Pool, agent_authentication_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT agent_authentication_id,
                   agent_type,
                   agent_id,
                   agent_name,
                   auth_type,
                   username,
                   password,
                   client_id,
                   client_secret,
                   token_endpoint,
                   token,
                   client_scope,
                   headers,
                   agentcard_endpoint,
                   created_at,
                   updated_at
            FROM neump.agent_authentication
            WHERE agent_authentication_id = $1
        """, agent_authentication_id)

        if not row:
            return None

        result = dict(row)
        return await _hydrate_secret_fields(result)


async def create_agent_authentication(pool: Pool, data: dict):
    auth_type = data["auth_type"]
    secret_fields = extract_secret_fields_by_auth_type(data)
    db_data = remove_all_secret_fields(data)

    async with pool.acquire() as conn:
        async with conn.transaction():
            agent_authentication_id = await conn.fetchval("""
                INSERT INTO neump.agent_authentication
                (
                    agent_type,
                    agent_id,
                    agent_name,
                    auth_type,
                    username,
                    password,
                    client_id,
                    client_secret,
                    token_endpoint,
                    token,
                    client_scope,
                    headers,
                    agentcard_endpoint
                )
                VALUES
                (
                    $1, $2, $3, $4, $5, $6, $7,
                    $8, $9, $10, $11, $12, $13
                )
                RETURNING agent_authentication_id
            """,
            db_data["agent_type"],
            db_data.get("agent_id"),
            db_data.get("agent_name"),
            db_data["auth_type"],
            db_data.get("username"),
            db_data.get("password"),
            db_data.get("client_id"),
            db_data.get("client_secret"),
            db_data.get("token_endpoint"),
            db_data.get("token"),
            db_data.get("client_scope"),
            db_data.get("headers"),
            db_data.get("agentcard_endpoint"),
            )

            secret_name = build_agent_auth_secret_name(agent_authentication_id)

            secret_result = await store_agent_auth_secret(
                secret_name=secret_name,
                secret_data=secret_fields,
            )

            if not secret_result["success"]:
                raise Exception(f"Failed to store AWS secret: {secret_result['message']}")

            reference_data = {}
            apply_secret_reference_to_db_data(reference_data, auth_type, secret_name)

            update_fields = []
            values = []
            param_index = 1

            for field, value in reference_data.items():
                update_fields.append(f"{field} = ${param_index}")
                values.append(value)
                param_index += 1

            values.append(agent_authentication_id)

            query = f"""
                UPDATE neump.agent_authentication
                SET {', '.join(update_fields)}, updated_at = CURRENT_TIMESTAMP
                WHERE agent_authentication_id = ${param_index}
            """

            await conn.execute(query, *values)

            return agent_authentication_id


async def update_agent_authentication(pool: Pool, agent_authentication_id: int, data: dict):
    db_data = remove_all_secret_fields(data)

    async with pool.acquire() as conn:
        async with conn.transaction():
            current = await conn.fetchrow("""
                SELECT agent_authentication_id,
                       auth_type,
                       username,
                       password,
                       client_id,
                       client_secret,
                       token
                FROM neump.agent_authentication
                WHERE agent_authentication_id = $1
            """, agent_authentication_id)

            if not current:
                return None

            current_dict = dict(current)

            effective_auth_type = data.get("auth_type") or current_dict["auth_type"]

            secret_fields = extract_secret_fields_by_auth_type(
                data,
                auth_type=effective_auth_type,
            )

            update_fields = []
            values = []
            param_index = 1

            allowed_db_fields = [
                "agent_type",
                "agent_id",
                "agent_name",
                "auth_type",
                "username",
                "password",
                "client_id",
                "client_secret",
                "token_endpoint",
                "token",
                "client_scope",
                "headers",
                "agentcard_endpoint",
            ]

            for field in allowed_db_fields:
                if field in db_data:
                    update_fields.append(f"{field} = ${param_index}")
                    values.append(db_data[field])
                    param_index += 1

            existing_secret_name = get_secret_name_from_row({
                **current_dict,
                "auth_type": effective_auth_type,
            })

            if secret_fields:
                secret_name = existing_secret_name or build_agent_auth_secret_name(agent_authentication_id)

                secret_result = await store_agent_auth_secret(
                    secret_name=secret_name,
                    secret_data=secret_fields,
                )

                if not secret_result["success"]:
                    raise Exception(f"Failed to update AWS secret: {secret_result['message']}")

                reference_data = {}
                apply_secret_reference_to_db_data(reference_data, effective_auth_type, secret_name)

                for field, value in reference_data.items():
                    update_fields.append(f"{field} = ${param_index}")
                    values.append(value)
                    param_index += 1

            if update_fields:
                query = f"""
                    UPDATE neump.agent_authentication
                    SET {', '.join(update_fields)}, updated_at = CURRENT_TIMESTAMP
                    WHERE agent_authentication_id = ${param_index}
                    RETURNING agent_authentication_id
                """
                values.append(agent_authentication_id)
                return await conn.fetchval(query, *values)

            return agent_authentication_id


async def delete_agent_authentication(pool: Pool, agent_authentication_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.agent_authentication WHERE agent_authentication_id = $1",
            agent_authentication_id,
        )


async def get_auth_by_agent_name(db_pool, agent_name):
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT agent_authentication_id,
                   agent_type,
                   agent_id,
                   agent_name,
                   auth_type,
                   username,
                   password,
                   client_id,
                   client_secret,
                   token_endpoint,
                   token,
                   client_scope,
                   headers,
                   agentcard_endpoint,
                   created_at,
                   updated_at
            FROM neump.agent_authentication
            WHERE agent_name = $1
            ORDER BY updated_at DESC
            LIMIT 1
        """, agent_name)

        if not row:
            return None

        result = dict(row)
        return await _hydrate_secret_fields(result)
