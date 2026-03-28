from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogueSchemas import Agent, FetchAgentsOutput
from fastapi.encoders import jsonable_encoder
from services.languageTranslationService import get_agents
import json

async def fetch_agents_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        asset_id = kwargs.get("asset_id")
            query = (
        """
        SELECT
            a.*,
            COALESCE(
                (
                    SELECT json_agg(cd.catalog_data_name)
                    FROM neump.catalog_data cd
                    WHERE cd.catalog_data_id = ANY(a.catalog_data_id)
                ),
                '[]'
            ) AS catalog_data_names
        FROM neump.agent a
        WHERE a.asset_id = $1
        AND a.active = TRUE
        AND a.published = TRUE
        """
        if asset_id
        else
        """
        SELECT
            a.*,
            COALESCE(
                (
                    SELECT json_agg(cd.catalog_data_name)
                    FROM neump.catalog_data cd
                    WHERE cd.catalog_data_id = ANY(a.catalog_data_id)
                ),
                '[]'
            ) AS catalog_data_names
        FROM neump.agent a
        WHERE a.active = TRUE
        AND a.published = TRUE
        """
    )
     #   query = (
     #       "SELECT a.*, cd.catalog_data_name FROM neump.agent a LEFT JOIN neump.catalog_data cd ON a.catalog_data_id = cd.catalog_data_id WHERE a.asset_id = $1 AND a.is_active = TRUE AND a.is_publish = TRUE"
     #       if asset_id
     #       else "SELECT a.*, cd.catalog_data_name FROM neump.agent a LEFT JOIN neump.catalog_data cd ON a.catalog_data_id = cd.catalog_data_id WHERE a.is_active = TRUE AND a.is_publish = TRUE"
     #   )

        #query = (
        #    "SELECT * FROM neump.agent WHERE asset_id = $1 AND is_active = TRUE AND is_publish = TRUE"
        #    if asset_id
        #    else "SELECT * FROM neump.agent WHERE is_active = TRUE AND is_publish = TRUE"
        #)

        async with db_pool.acquire() as connection:
            if asset_id:
                records = await connection.fetch(query, asset_id)
            else:
                records = await connection.fetch(query)

        # ✅ Convert UUID values to string
        agents = jsonable_encoder([{**dict(r), "catalog_data_names": json.loads(dict(r)["catalog_data_names"]) if isinstance(dict(r).get("catalog_data_names"), str) else dict(r).get("catalog_data_names")} for r in records])

        translating_fields = ["name", "description", "capabilities", "catalog_data_name"]
        translated_data = get_agents(agents, kwargs.get('lang', "en-English"), translating_fields)

        return FetchAgentsOutput(
            status_code=200,
            status_message="Success",
            data=translated_data
        )

    except Exception as e:
        print(f"ERROR while Fetching Agents Data: {str(e)}")

        return FetchAgentsOutput(
            status_code=500,
            status_message="Failed",
            data=[]
        )
