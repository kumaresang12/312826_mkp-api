from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchSCMConfigSchema import SCMConfigModel
from services.encryption.encryptionData import decrypt_key

async def fetch_scm_config():
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    query = """
        SELECT
            scm_name,
            repo_url,
            organization,
            token_name
        FROM neump.scm_config;
    """

    async with db_pool.acquire() as connection:
        records = await connection.fetch(query)

    scm_configs = []
    for r in records:
        decrypted_token = None
        if r["token_name"]:
            decrypted_token, ok = decrypt_key(r["token_name"])
            if not ok:
                raise Exception("Decryption failed for token")

        scm_configs.append(
            SCMConfigModel(
                scm_name=r["scm_name"],
                repo_url=r["repo_url"],
                organization=r["organization"],
                token_name=decrypted_token,
            )
        )

    return scm_configs