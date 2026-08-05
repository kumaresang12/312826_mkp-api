from services.auth.check_kcrole_settings import check_roles_status
from services.auth.contibution_roles import ADMIN
from schemas.graphql.validateTenantDetailsSchema import ValidateTenantDetailsOutputSchema
from connector.database.postgresConnector import get_db_pool, DBConnectionError

@check_roles_status(ValidateTenantDetailsOutputSchema, ADMIN)
async def validate_tenant_details_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        tenant_name = kwargs.get("tenant_name")
        mcp_endpoint = kwargs.get("mcp_endpoint")

        async with db_pool.acquire() as connection:
            name_query = "SELECT COUNT(*) FROM neump.federated_tenant WHERE federated_tenant_name = $1"
            mcp_endpoint_query = "SELECT COUNT(*) FROM neump.federated_tenant WHERE mcp_endpoint = $1"
            name_result = await connection.fetchrow(name_query, tenant_name)
            mcp_result = await connection.fetchrow(mcp_endpoint_query, mcp_endpoint)
            name_count = name_result['count'] if name_result else 0
            mcp_count = mcp_result['count'] if mcp_result else 0

            conflicts = []
            if name_count > 0:
                conflicts.append("Tenant name already exists")
            if mcp_count > 0:
                conflicts.append("MCP endpoint already exists")

            if conflicts:
                return ValidateTenantDetailsOutputSchema(
                    status_code=500,
                    status_message=" and ".join(conflicts)
                )

            return ValidateTenantDetailsOutputSchema(
                status_code=200,
                status_message="Tenant details validated successfully"
            )
    except Exception as e:
        return ValidateTenantDetailsOutputSchema(
            status_code=500,
            status_message=str(e)
        )
