from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogueSchemas import Agent, FetchAgentsOutput
from fastapi.encoders import jsonable_encoder
from services.languageTranslationService import get_agents

async def fetch_agents_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        asset_id = kwargs.get("asset_id")
        query = (
            "SELECT * FROM neump.agent WHERE asset_id = $1 AND is_active = TRUE AND is_publish = TRUE"
            if asset_id
            else "SELECT * FROM neump.agent WHERE is_active = TRUE AND is_publish = TRUE"
        )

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
        agents = jsonable_encoder([dict(r) for r in records])

        print("agents data before catalog data name",agents)
        all_catalog_ids = set()
        for agent in agents:
            # assuming agent['catalog_data_id'] is already a list
            all_catalog_ids.update(agent.get('catalog_data_id', []))
        
        print("catalog data ids",all_catalog_ids)

        catalog_query = """
            SELECT catalog_data_id, catalog_data_name 
            FROM neump.catalog_data 
            WHERE catalog_data_id = ANY($1::int[])
        """
        catalog_records = await connection.fetch(catalog_query, list(all_catalog_ids))

        print("catalog records",catalog_records)

        catalog_map = {r['catalog_data_id']: r['catalog_data_name'] for r in catalog_records}
        for agent in agents:
            agent['catalog_data_names'] = [
                catalog_map.get(cid) for cid in agent.get('catalog_data_id', [])
            ]
        agents = jsonable_encoder(agents)

        print("agents",agents)

        translating_fields = ["name", "description", "capabilities", "catalog_data_name"]
        translated_data = get_agents(agents, kwargs.get('lang', "en-English"), translating_fields)

        print("translated_data",translated_data)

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
