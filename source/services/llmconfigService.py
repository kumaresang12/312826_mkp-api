from schemas.llmconfig import LlmconfigCreate, LlmconfigGet
from asyncpg import Pool
from services.encryption.encryptionData import encrypt_key, decrypt_key


async def get_llm_config(pool: Pool):
    async with pool.acquire() as connection:
        query = """
            SELECT llm_id,
                   agent_orchestrator_name,
                   provider,
                   model,
                   model_description,
                   endpoint,
                   token
            FROM neump.llm_config
        """
        rows = await connection.fetch(query)

        result = []
        for row in rows:
            decrypted_token, ok = decrypt_key(row["token"])
            if not ok:
                raise Exception(f"Decryption failed for llm_id {row['llm_id']}")

            result.append(
                LlmconfigGet(
                    llm_id=row["llm_id"],
                    agent_orchestrator_name=row["agent_orchestrator_name"],
                    provider=row["provider"],
                    model=row["model"],
                    model_description=row["model_description"],
                    endpoint=row["endpoint"],
                    token=decrypted_token
                )
            )

        return result


async def create_llm_config(pool: Pool, model: LlmconfigCreate):
    encrypted_token, ok = encrypt_key(model.token)
    if not ok:
        raise Exception(f"Encryption failed: {encrypted_token}")

    async with pool.acquire() as connection:
        query = """
            INSERT INTO neump.llm_config
            (agent_orchestrator_name, provider, model, model_description, endpoint, token)
            VALUES ($1, $2, $3, $4, $5, $6)
        """
        await connection.execute(
            query,
            model.agent_orchestrator_name,
            model.provider,
            model.model,
            model.model_description,
            model.endpoint,
            encrypted_token
        )


async def update_llm_config(pool: Pool, llm_id: int, model: LlmconfigCreate):
    encrypted_token, ok = encrypt_key(model.token)
    if not ok:
        raise Exception(f"Encryption failed: {encrypted_token}")

    async with pool.acquire() as connection:
        async with connection.transaction():
            query = """
                UPDATE neump.llm_config
                SET
                    agent_orchestrator_name = $1,
                    provider = $2,
                    model = $3,
                    model_description = $4,
                    endpoint = $5,
                    token = $6
                WHERE llm_id = $7
            """
            return await connection.execute(
                query,
                model.agent_orchestrator_name,
                model.provider,
                model.model,
                model.model_description,
                model.endpoint,
                encrypted_token,
                llm_id
            )


async def delete_llm_config(pool: Pool, llm_id: int):
    async with pool.acquire() as connection:
        query = "DELETE FROM neump.llm_config WHERE llm_id = $1"
        result = await connection.execute(query, llm_id)
        return result
