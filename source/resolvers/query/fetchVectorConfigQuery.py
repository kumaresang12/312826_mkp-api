import json

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchVectorConfigSchema import fetchVectorConfigOutputSchema
from services.languageTranslationService import get_agents
from services.awsVectorSecretManagerService import retrieve_vector_secret

VECTOR_CONFIG_TYPE = "VECTOR_DB_CONFIG"


async def fetch_vectorConfig(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        query = """
            SELECT
                id,
                config_data,
                is_active
            FROM neump.app_configurations
            WHERE config_type = $1
              AND is_active = true;
        """

        async with db_pool.acquire() as connection:
            records = await connection.fetch(query, VECTOR_CONFIG_TYPE)

        vectorDetails = []

        for r in records:
            config_data = r["config_data"]

            if isinstance(config_data, str):
                config_data = json.loads(config_data)

            actual_username = None
            actual_password = None

            secret_name = config_data.get("username") or config_data.get("password")

            if secret_name:
                secret_result = await retrieve_vector_secret(secret_name)

                if secret_result["success"] and secret_result["data"]:
                    actual_username = secret_result["data"].get("username")
                    actual_password = secret_result["data"].get("password")

            vectorDetails.append({
                "vector_config_id": r["id"],
                "vector_type": config_data.get("vector_type"),
                "url": config_data.get("url"),
                "port": config_data.get("port"),
                "username": actual_username,
                "password": actual_password,
                "is_active": r["is_active"],
            })

        translated_data = await get_agents(
            vectorDetails,
            kwargs.get("lang", "en-English"),
            ["vector_type"]
        )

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
