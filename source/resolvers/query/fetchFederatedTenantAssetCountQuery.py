from schemas.graphql.fetchTenantAssetCountSchema import FetchTenantAssetCountOutputSchema
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError


@check_roles_data_none(FetchTenantAssetCountOutputSchema, ADMIN)
async def fetch_federated_tenant_asset_count(root, info, server_url, user_id=None):
    try:
        user = info.context.get("user") or {}
        resolved_user_id = user_id or user.get("username")

        if not resolved_user_id:
            raise Exception("user_id is required.")

        tool_result = await call_mcp_tool(
            user_id=resolved_user_id,
            server_url=server_url,
            tool_name="get_federated_tenant_asset_count",
            arguments={},
        )

        payload = tool_result.data or {}
        if not isinstance(payload, dict):
            payload = {}

        return FetchTenantAssetCountOutputSchema(
            status_code=payload.get("status_code", 500),
            status_message=payload.get("status_message", "Failed"),
            tenant_name=payload.get("tenant_name"),
            grand_total=payload.get("grand_total"),
            catalogs=payload.get("catalogs") or [],
        )
    except ReauthRequiredError as exc:
        return FetchTenantAssetCountOutputSchema(
            status_code=401,
            status_message=str(exc),
            tenant_name=None,
            grand_total=None,
            catalogs=[],
        )
    except Exception as exc:
        return FetchTenantAssetCountOutputSchema(
            status_code=500,
            status_message=str(exc),
            tenant_name=None,
            grand_total=None,
            catalogs=[],
        )
