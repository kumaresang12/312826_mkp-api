import base64
from asyncpg import Pool


def encode_password(password: str) -> str:
    return base64.b64encode(password.encode("utf-8")).decode("utf-8")


async def is_username_exists(pool: Pool, username: str) -> bool:

    async with pool.acquire() as connection:

        query = """
            SELECT 1
            FROM neump.vector_config
            WHERE username = $1
            AND is_active = true
        """

        return await connection.fetchval(query, username) is not None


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

            if await is_username_exists(pool, username):
                return False, None, None, "Username already exists"

            encoded_password = encode_password(password)

            query = """
                INSERT INTO neump.vector_config (
                    vector_type,
                    url,
                    port,
                    username,
                    password,
                    is_active
                )
                VALUES ($1, $2, $3, $4, $5, TRUE)
                RETURNING vector_config_id, username
            """

            result = await connection.fetchrow(
                query,
                vector_type,
                url,
                port,
                username,
                encoded_password
            )

            return True, result["vector_config_id"], result["username"], None
