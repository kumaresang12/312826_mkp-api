from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN
from schemas.graphql.fetchFederatedTenantsSchema import FetchFederatedTenantsOutputSchema
from connector.database.postgresConnector import get_db_pool, DBConnectionError

@check_roles_data_list(FetchFederatedTenantsOutputSchema, ADMIN)
async def fetch_federated_tenants_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        async with db_pool.acquire() as connection:
            query = "SELECT federated_tenant_id, federated_tenant_name, description, is_active, created_at, updated_at, mcp_endpoint FROM neump.federated_tenant"
            result = await connection.fetch(query)
            data = [dict(record) for record in result]

            asset_tables = ["neump.agent", "neump.mcp"]
            asset_counts = {}
            for table in asset_tables:
                counts_query = f"SELECT federated_tenant_id, COUNT(*) AS count FROM {table} WHERE federated_tenant_id IS NOT NULL GROUP BY federated_tenant_id"
                counts_result = await connection.fetch(counts_query)
                for row in counts_result:
                    asset_counts[row['federated_tenant_id']] = asset_counts.get(row['federated_tenant_id'], 0) + row['count']

            for record in data:
                record['asset_count'] = asset_counts.get(record['federated_tenant_id'], 0)

            return FetchFederatedTenantsOutputSchema(
                status_code=200,
                status_message="Federated tenants fetched successfully",
                data=data
            )
            
    except Exception as e:
        print(f"Error fetching federated tenants: {e}")
        return FetchFederatedTenantsOutputSchema(
            status_code=500,
            status_message="error fetching federated tenants",
            data=[]
        )
