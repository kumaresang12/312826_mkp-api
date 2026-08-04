from schemas.graphql.fetchFederatedTenantAssetDetailsSchema import (
    FetchFederatedTenantAssetDetailsOutputSchema,
)
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError


@check_roles_data_none(FetchFederatedTenantAssetDetailsOutputSchema, ADMIN)
async def fetch_federated_tenant_asset_details(root, info, server_url, user_id=None):
    try:
        user = info.context.get("user") or {}
        resolved_user_id = user_id or user.get("username")

        if not resolved_user_id:
            raise Exception("user_id is required.")

        tool_result = await call_mcp_tool(
            user_id=resolved_user_id,
            server_url=server_url,
            tool_name="get_federated_tenant_asset_details",
            arguments={},
        )

        payload = tool_result.data or {}
        if not isinstance(payload, dict):
            payload = {}

        return FetchFederatedTenantAssetDetailsOutputSchema(
            status_code=payload.get("status_code", 500),
            status_message=payload.get("status_message", "Failed"),
            summary=payload.get("summary"),
            agents=payload.get("agents") or [],
            catalogs=payload.get("catalogs") or [],
            subcatalogs=payload.get("subcatalogs") or [],
            agent_authentications=payload.get("agent_authentications") or [],
        )
    except ReauthRequiredError as exc:
        return FetchFederatedTenantAssetDetailsOutputSchema(
            status_code=401,
            status_message=str(exc),
            summary=None,
            agents=[],
            catalogs=[],
            subcatalogs=[],
            agent_authentications=[],
        )
    except Exception as exc:
        return FetchFederatedTenantAssetDetailsOutputSchema(
            status_code=500,
            status_message=str(exc),
            summary=None,
            agents=[],
            catalogs=[],
            subcatalogs=[],
            agent_authentications=[],
        )
