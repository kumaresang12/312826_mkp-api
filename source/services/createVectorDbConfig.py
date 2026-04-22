from asyncpg import Pool
from services.encryption.encryptionData import encrypt_key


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

            # Encrypting password before pushing to db
            encrypted_password, ok = encrypt_key(password)
            if not ok:
                return False, None, None, f"Encryption failed: {encrypted_password}"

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
                encrypted_password
            )

            return True, result["vector_config_id"], result["username"], None
