from graphene import Mutation, String
from connector.database.postgresConnector import get_db_pool
from schemas.graphql.addTenantSchema import AddTenantOutput
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN

class AddTenantMutation(Mutation):
    class Arguments:
        federated_tenant_name = String(required=True)
        description = String()
        mcp_endpoint = String(required=True)

    Output = AddTenantOutput

    @check_roles_data_none(AddTenantOutput, ADMIN)
    async def mutate(self, info, **kwargs):
        federated_tenant_name = kwargs.get("federated_tenant_name")
        description = kwargs.get("description")
        mcp_endpoint = kwargs.get("mcp_endpoint")
        try:
            pool = await get_db_pool()

            # Validate input
            if not federated_tenant_name or federated_tenant_name.strip() == "":
                return AddTenantOutput(
                    status_code="400",
                    status_message="Federated tenant name cannot be empty",
                    data=None
                )
            if not mcp_endpoint or mcp_endpoint.strip() == "":
                return AddTenantOutput(
                    status_code="400",
                    status_message="MCP endpoint cannot be empty",
                    data=None
                )

            # Check for existing tenant with the same name or MCP endpoint
            async with pool.acquire() as connection:
                # existing_tenant_query = """
                #     SELECT federated_tenant_id FROM neump.federated_tenant 
                #     WHERE federated_tenant_name = $1 OR mcp_endpoint = $2
                # """
                # existing_tenant = await connection.fetchrow(existing_tenant_query, federated_tenant_name, mcp_endpoint)
                # if existing_tenant:
                #     return AddTenantOutput(
                #         status_code="400",
                #         status_message="Federated tenant with the same name or MCP endpoint already exists",
                #         data=None
                #     )

                # Insert new tenant
                insert_query = """
                    INSERT INTO neump.federated_tenant (federated_tenant_name, description, mcp_endpoint, is_active, created_at, updated_at)
                    VALUES ($1, $2, $3, FALSE, NOW(), NOW()) RETURNING federated_tenant_id, federated_tenant_name, mcp_endpoint
                """
                new_tenant = await connection.fetchrow(insert_query, federated_tenant_name, description, mcp_endpoint)

                return AddTenantOutput(
                    status_code="200",
                    status_message="Federated tenant added successfully",
                    data=dict(new_tenant)
                )

        except Exception as e:
            return AddTenantOutput(
                status_code="500",
                status_message=f"Unexpected server error: {str(e)}",
                data=None
            )