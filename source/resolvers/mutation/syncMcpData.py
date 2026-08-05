import graphene

from schemas.graphql.syncMcpDataSchema import SyncMcpDataOutput, SyncMcpDataPayload
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.auth.contribution_authorization import require_roles_with_response
from services.syncMcpDataService import sync_mcp_data_service


class SyncMcpDataMutation(graphene.Mutation):
    class Arguments:
        federated_tenant_id = graphene.Int(required=False)
        catalog_id = graphene.List(graphene.Int, required=False)
        server_url = graphene.String(required=True)
        user_id = graphene.String(required=True)

    Output = SyncMcpDataOutput

    @require_roles_with_response(
        SyncMcpDataOutput,
        ADMIN,
        CONTRIBUTOR,
        unauthorized_kwargs={
            "statusCode": 401,
            "statusMessage": "Unauthorized",
            "data": SyncMcpDataPayload(mcps=[]),
        },
    )
    async def mutate(self, info, **kwargs):
        try:
            response = await sync_mcp_data_service(
                federated_tenant_id=kwargs.get("federated_tenant_id"),
                catalog_id=kwargs.get("catalog_id"),
                server_url=kwargs.get("server_url"),
                user_id=kwargs.get("user_id"),
            )

            return SyncMcpDataOutput(
                statusCode=response.get("statusCode", 500),
                statusMessage=response.get("statusMessage", "Failed"),
                data=SyncMcpDataPayload(mcps=response.get("mcps", [])),
            )
        except Exception as exc:
            return SyncMcpDataOutput(
                statusCode=500,
                statusMessage=f"Failed to sync MCP data: {str(exc)}",
                data=SyncMcpDataPayload(mcps=[]),
            )
