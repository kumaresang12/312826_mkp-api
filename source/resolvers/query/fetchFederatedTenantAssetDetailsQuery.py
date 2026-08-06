from schemas.graphql.fetchFederatedTenantAssetDetailsSchema import (
    FetchFederatedTenantAssetDetailsOutputSchema,
)
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _as_list(value):
    return value if isinstance(value, list) else []


def _normalize_asset_detail(row):
    row = _as_dict(row)
    return {
        "assets_id": row.get("assetsId", row.get("assets_id")),
        "asset_name": row.get("assetName", row.get("asset_name")),
        "description": row.get("description"),
        "price": row.get("price"),
        "image": row.get("image"),
        "agent_protocol": row.get("agentProtocol", row.get("agent_protocol")),
        "provider": row.get("provider"),
    }


def _normalize_industry_detail(row):
    row = _as_dict(row)
    return {
        "industry_id": row.get("industryId", row.get("industry_id")),
        "industry_name": row.get("industryName", row.get("industry_name")),
        "asset_details": [_normalize_asset_detail(asset) for asset in _as_list(row.get("assetDetails", row.get("asset_details")))],
    }


def _normalize_catalog_group(row):
    row = _as_dict(row)
    return {
        "solution_id": row.get("solutionId", row.get("solution_id")),
        "solution_name": row.get("solutionName", row.get("solution_name")),
        "industry_details": [_normalize_industry_detail(industry) for industry in _as_list(row.get("industryDetails", row.get("industry_details")))],
    }


def _normalize_subcatalog(row):
    row = _as_dict(row)
    return {
        "catalog_id": row.get("catalogId", row.get("catalog_id")),
        "catalog_name": row.get("catalogName", row.get("catalog_name")),
        "catalog_data_id": row.get("catalogDataId", row.get("catalog_data_id")),
        "catalog_data_name": row.get("catalogDataName", row.get("catalog_data_name")),
        "is_active": row.get("isActive", row.get("is_active")),
        "icon": row.get("icon"),
    }


def _normalize_authentication(row):
    row = _as_dict(row)
    return {
        "agent_authentication_id": row.get("agentAuthenticationId", row.get("agent_authentication_id")),
        "agent_type": row.get("agentType", row.get("agent_type")),
        "agent_id": row.get("agentId", row.get("agent_id")),
        "agent_name": row.get("agentName", row.get("agent_name")),
        "auth_type": row.get("authType", row.get("auth_type")),
        "username": row.get("username"),
        "password": row.get("password"),
        "client_id": row.get("clientId", row.get("client_id")),
        "client_secret": row.get("clientSecret", row.get("client_secret")),
        "client_scope": row.get("clientScope", row.get("client_scope")),
        "token_endpoint": row.get("tokenEndpoint", row.get("token_endpoint")),
        "token": row.get("token"),
        "headers": row.get("headers"),
        "agentcard_endpoint": row.get("agentcardEndpoint", row.get("agentcard_endpoint")),
        "created_at": row.get("createdAt", row.get("created_at")),
        "updated_at": row.get("updatedAt", row.get("updated_at")),
    }


def _normalize_agent(row):
    row = _as_dict(row)
    return {
        "agent_id": row.get("agentId", row.get("agent_id")),
        "asset_id": row.get("assetId", row.get("asset_id")),
        "agent_type": row.get("agentType", row.get("agent_type")),
        "contribution_id": row.get("contributionId", row.get("contribution_id")),
        "name": row.get("agentName", row.get("name", row.get("agent_name"))),
        "description": row.get("description"),
        "audience": row.get("audience"),
        "version": row.get("version"),
        "capabilities": row.get("capabilities"),
        "domain_ids": row.get("domainIds", row.get("domain_ids")),
        "department_id": row.get("departmentId", row.get("department_id")),
        "repo_url": row.get("repoUrl", row.get("repo_url")),
        "ecr_url": row.get("ecrUrl", row.get("ecr_url")),
        "branch": row.get("branch"),
        "agent_endpoint": row.get("agentEndpoint", row.get("agent_endpoint")),
        "validation_status": row.get("validationStatus", row.get("validation_status")),
        "is_publish": row.get("isPublish", row.get("is_publish")),
        "is_active": row.get("isActive", row.get("is_active")),
        "a2a_compliant": row.get("a2aCompliant", row.get("a2a_compliant")),
        "mcp_compliant": row.get("mcpCompliant", row.get("mcp_compliant")),
        "time_saved_per_exec": row.get("timeSavedPerExec", row.get("time_saved_per_exec")),
        "cost_per_exec": row.get("costPerExec", row.get("cost_per_exec")),
        "est_roi": row.get("estRoi", row.get("est_roi")),
        "est_time_per_month": row.get("estTimePerMonth", row.get("est_time_per_month")),
        "est_net_val_per_month": row.get("estNetValPerMonth", row.get("est_net_val_per_month")),
        "created_by": row.get("createdBy", row.get("created_by")),
        "created_at": row.get("createdAt", row.get("created_at")),
        "updated_at": row.get("updatedAt", row.get("updated_at")),
        "catalog_id": row.get("catalogId", row.get("catalog_id")),
        "catalog_data_id": row.get("catalogDataId", row.get("catalog_data_id")),
        "catalog_data_names": row.get("catalogDataNames", row.get("catalog_data_names")),
        "provider": row.get("provider"),
        "image": row.get("image"),
        "price": row.get("price"),
        "agent_protocol": row.get("agentProtocol", row.get("agent_protocol")),
        "federated_tenant_id": row.get("federatedTenantId", row.get("federated_tenant_id")),
        "agent_authentications": [_normalize_authentication(auth) for auth in _as_list(row.get("agent_authentications"))],
    }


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
            catalogdata=payload.get("catalogdata") or [],
            subcatalogdata=payload.get("subcatalogdata") or [],
            Agentdata=payload.get("Agentdata") or [],
            catalog_data=[_normalize_catalog_group(catalog) for catalog in _as_list(payload.get("catalog_data") or payload.get("catalogdata"))],
            subcatalog_data=[_normalize_subcatalog(subcatalog) for subcatalog in _as_list(payload.get("subcatalog_data") or payload.get("subcatalogdata"))],
            agent_data=[_normalize_agent(agent) for agent in _as_list(payload.get("agent_data") or payload.get("Agentdata"))],
        )
    except ReauthRequiredError as exc:
        return FetchFederatedTenantAssetDetailsOutputSchema(
            status_code=401,
            status_message=str(exc),
            catalogdata=[],
            subcatalogdata=[],
            Agentdata=[],
        )
    except Exception as exc:
        return FetchFederatedTenantAssetDetailsOutputSchema(
            status_code=500,
            status_message=str(exc),
            catalogdata=[],
            subcatalogdata=[],
            Agentdata=[],
        )
