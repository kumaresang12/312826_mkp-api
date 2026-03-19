import base64
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchSCMConfigSchema import SCMConfigModel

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

    return [
        SCMConfigModel(
            scm_name=r["scm_name"],
            repo_url=r["repo_url"],
            organization=r["organization"],
            token_name=base64.b64decode(r["token_name"]).decode()
        )
        for r in records
    ]