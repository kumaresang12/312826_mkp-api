from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchSectionsSchema import CatalogDataModel, CatalogModel, FetchCatalogOutput


async def fetch_sections(root, info):

    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        query = """
        SELECT
            c.catalog_id,
            c.catalog_name,
            c.catalog_description,
            cd.catalog_data_id,
            cd.catalog_data_name,
            cd.icon
        FROM neump.catalog c
        LEFT JOIN neump.catalog_data cd
        ON c.catalog_id = cd.catalog_id
        WHERE c.is_active = TRUE
        ORDER BY c.catalog_id, cd.catalog_data_id
        """

        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)

        catalog_dict = {}

        for r in records:

            catalog_id = r["catalog_id"]

            if catalog_id not in catalog_dict:

                catalog_dict[catalog_id] = CatalogModel(
                    catalog_id=r["catalog_id"],
                    catalog_name=r["catalog_name"],
                    catalog_description=r["catalog_description"],
                    catalog_data=[]
                )

            if r["catalog_data_id"]:

                catalog_dict[catalog_id].catalog_data.append(
                    CatalogDataModel(
                        catalog_data_id=r["catalog_data_id"],
                        catalog_data_name=r["catalog_data_name"],
                        icon = r["icon"]
                    )
                )

        return FetchCatalogOutput(
            status_code=200,
            status_message="Success",
            data=list(catalog_dict.values())
        )

    except Exception as e:

        print(f"ERROR while Fetching Catalog Data: {str(e)}")

        return FetchCatalogOutput(
            status_code=500,
            status_message="Failed",
            data=[]
        )
