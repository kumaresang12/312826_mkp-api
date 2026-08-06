from schemas.graphql.fetchTenantAssetCountSchema import FetchTenantAssetCountOutputSchema
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _as_list(value):
    return value if isinstance(value, list) else []


def _normalize_count_summary(summary):
    summary = _as_dict(summary)
    return {
        "Agents": summary.get("Agents", summary.get("agents", 0)),
        "MCPs": summary.get("MCPs", summary.get("mcps", 0)),
        "total_count": summary.get("total_count", summary.get("totalCount", 0)),
    }


def _normalize_catalog_row(row):
    row = _as_dict(row)
    return {
        "id": row.get("id"),
        "level": row.get("level"),
        "name": row.get("name"),
        "Agents": row.get("Agents", row.get("agents", 0)),
        "MCPs": row.get("MCPs", row.get("mcps", 0)),
        "total_count": row.get("total_count", row.get("totalCount", 0)),
        "subcatalogs": [_normalize_catalog_row(subcatalog) for subcatalog in _as_list(row.get("subcatalogs"))],
    }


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
            grand_total=_normalize_count_summary(payload.get("grand_total")),
            catalogs=[_normalize_catalog_row(catalog) for catalog in _as_list(payload.get("catalogs"))],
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
