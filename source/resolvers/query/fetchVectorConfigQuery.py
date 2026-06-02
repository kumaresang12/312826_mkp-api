from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchVectorConfigSchema import (
    VectorConfigModel,
    fetchVectorConfigOutputSchema
)
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER

@check_roles_data_list(fetchVectorConfigOutputSchema, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_vectorConfig(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        query = """
            SELECT
                vector_config_id,
                vector_type,
                url,
                port,
                username,
                is_active
            FROM neump.vector_config;
        """

        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)

            vectorDetails = [
                {
                    "vector_config_id": r["vector_config_id"],
                    "vector_type": r["vector_type"],
                    "url": r["url"],
                    "port": r["port"],
                    "username": r["username"],
                    "is_active": r["is_active"],
                }
                for r in records
            ]

            translating_fields = ["vector_type"]
            translated_data = await get_agents(vectorDetails, kwargs.get("lang", "en-English"), translating_fields)

        return fetchVectorConfigOutputSchema(
            status_code=200,
            status_message="Success",
            data=translated_data
        )

    except Exception as e:
        print(f"ERROR while Fetching Vector Config Data: {str(e)}")
        return fetchVectorConfigOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )
