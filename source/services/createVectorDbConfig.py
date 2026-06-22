import json
from asyncpg import Pool
from services.awsVectorSecretManagerService import store_vector_secret

VECTOR_CONFIG_TYPE = "VECTOR_DB_CONFIG"


async def is_vector_config_exists(
    pool: Pool,
    vector_type: str,
    url: str,
    port: int
) -> bool:
    async with pool.acquire() as connection:
        query = """
            SELECT 1
            FROM neump.app_configurations
            WHERE config_type = $1
              AND config_data->>'vector_type' = $2
              AND config_data->>'url' = $3
              AND (config_data->>'port')::int = $4
              AND is_active = true
        """
        return await connection.fetchval(
            query,
            VECTOR_CONFIG_TYPE,
            vector_type,
            url,
            port
        ) is not None


async def create_vector_config(
    pool: Pool,
    vector_type: str,
    url: str,
    port: int,
    username: str,
    password: str
):
    async with pool.acquire() as connection:
        async with connection.transaction():

            if await is_vector_config_exists(pool, vector_type, url, port):
                return False, None, None, "Vector configuration already exists"

            secret_result = await store_vector_secret(
                vector_type=vector_type,
                url=url,
                port=port,
                username=username,
                password=password,
            )

            if not secret_result["success"]:
                return False, None, None, secret_result["message"]

            secret_name = secret_result["secret_name"]

            config_data = {
                "vector_type": vector_type,
                "url": url,
                "port": port,
                "username": secret_name,
                "password": secret_name,
            }

            query = """
                INSERT INTO neump.app_configurations (
                    config_type,
                    config_name,
                    config_data,
                    is_active
                )
                VALUES ($1, $2, $3::jsonb, TRUE)
                RETURNING id
            """

            result = await connection.fetchrow(
                query,
                VECTOR_CONFIG_TYPE,
                secret_name,
                json.dumps(config_data)
            )

            return True, result["id"], username, None
