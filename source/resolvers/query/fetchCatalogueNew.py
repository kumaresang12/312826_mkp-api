from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchCatalogueNewSchema import FetchCatalogueNewOutput

@check_roles_data_list(FetchCatalogueNewOutput, ADMIN)
async def fetch_catalogue_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()

        federated_tenant_id = kwargs.get("federated_tenant_id")

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        async with db_pool.acquire() as connection:
            if federated_tenant_id:
                query = "SELECT * FROM neump.catalog WHERE federated_tenant_id = $1"
                result = await connection.fetch(query, federated_tenant_id)
            else:
                query = "SELECT * FROM neump.catalog"
                result = await connection.fetch(query)
            data = [dict(record) for record in result]

            return FetchCatalogueNewOutput(
                status_code=200,
                status_message="Catalogue fetched successfully",
                data=data
            )
    except Exception as e:
        return FetchCatalogueNewOutput(
            status_code=500,
            status_message=f"Error fetching catalogue: {str(e)}",
            data=[]
        )