import os
import json
import logging

from fastmcp import Client

from schemas.graphql.fetchBulkSecretDetailsSchema import (
    BulkAgentSecretItem,
    BulkSecretOutputSchema,
)
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from config.config import ENVIRONMENT


logger = logging.getLogger(__name__)


async def fetch_bulk_secret_details(root, info, catalogIds, federatedTenantIds=None):
    """
    Fetches secret details for every agent that belongs to the given catalog ids
    and matches the given federated tenant filter.

    Filters:
      - agent.federated_tenant_id filter:
            * federatedTenantIds omitted        -> IS NULL only
            * federatedTenantIds = [1, 2]       -> IN (1, 2)
            * federatedTenantIds = [null, 1, 2] -> IS NULL OR IN (1, 2)
      - agent.catalog_id && catalogIds   -> agent belongs to one of the selected
                                            catalogs

    Response keeps each secret mapped to its owning agent so the caller can
    replay them into the destination cluster.
    """
    if not catalogIds:
        return BulkSecretOutputSchema(
            success=False,
            status_code=500,
            status_message="At least one catalogId must be provided.",
            message="At least one catalogId must be provided.",
            total=0,
            fetched=0,
            failed=0,
            results=[],
        )

    if federatedTenantIds is None:
        include_null = True
        tenant_int_ids = []
    else:
        include_null = None in federatedTenantIds
        tenant_int_ids = [t for t in federatedTenantIds if t is not None]

    tenant_clauses = []
    query_params = [catalogIds]
    if include_null:
        tenant_clauses.append("a.federated_tenant_id IS NULL")
    if tenant_int_ids:
        query_params.append(tenant_int_ids)
        # ANY(...) param index = current length of query_params
        tenant_clauses.append(f"a.federated_tenant_id = ANY(${len(query_params)}::int[])")

    if not tenant_clauses:
        return BulkSecretOutputSchema(
            success=False,
            status_code=500,
            status_message="federatedTenantIds must contain at least one tenant id or null.",
            message="federatedTenantIds must contain at least one tenant id or null.",
            total=0,
            fetched=0,
            failed=0,
            results=[],
        )

    tenant_clause = "(" + " OR ".join(tenant_clauses) + ")"

    results = []
    fetched = 0
    failed = 0
    total = 0

    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception("Database connection failed.")

        async with db_pool.acquire() as conn:
            rows = await conn.fetch(
                f"""
                SELECT
                    a.agent_id,
                    a.asset_id,
                    a.contribution_id,
                    a.name,
                    a.catalog_id,
                    a.federated_tenant_id,
                    aa.agent_authentication_id,
                    aa.auth_type,
                    aa.username,
                    aa.client_id,
                    aa.token_endpoint,
                    aa.token,
                    aa.headers,
                    aa.client_scope,
                    aa.agentcard_endpoint
                FROM neump.agent a
                LEFT JOIN neump.agent_authentication aa
                    ON aa.agent_id = a.agent_id
                WHERE {tenant_clause}
                  AND a.is_active = TRUE
                  AND a.is_publish = TRUE
                  AND a.catalog_id && $1::int[]
                  AND a.runtime IS NOT NULL
                  AND TRIM(a.runtime) <> ''
                  AND a.runtime <> 'Demo Runtime'
                ORDER BY a.agent_id;
                """,
                *query_params,
            )

        if not rows:
            return BulkSecretOutputSchema(
                success=True,
                status_code=200,
                status_message="No matching agents found for the given filters.",
                message="No matching agents found for the given filters.",
                total=0,
                fetched=0,
                failed=0,
                results=[],
            )

        total = len(rows)

        mcp_url = os.getenv("SECRET_STORE_MCP_URL")
        if not mcp_url:
            raise Exception("Secret store MCP is not configured.")

        async with Client(f"{mcp_url}") as client:
            for row in rows:
                agent_id = str(row["agent_id"]) if row["agent_id"] is not None else None
                agent_name = row["name"]
                agent_authentication_id = row["agent_authentication_id"]

                if not agent_authentication_id:
                    failed += 1
                    results.append(
                        BulkAgentSecretItem(
                            agent_id=agent_id,
                            name=agent_name,
                            agent_authentication_id=None,
                            status_code=500,
                            status_message="No authentication record found for this agent.",
                            data=None,
                        )
                    )
                    continue

                secret_name = (
                    f"riaimkp/{ENVIRONMENT}/agent/authentication/{agent_authentication_id}"
                )

                # Per-agent try/except is intentional: one bad agent must not
                # abort the batch. All other failures bubble up to the outer
                # handler below.
                try:
                    response = await client.call_tool(
                        "fetch_secrets",
                        {"name": secret_name},
                    )

                    status_code = response.structured_content.get("status_code")
                    if status_code == 200:
                        raw_data = response.structured_content.get("data") or {}
                        fetched += 1
                        results.append(
                            BulkAgentSecretItem(
                                agent_id=agent_id,
                                name=agent_name,
                                agent_authentication_id=str(agent_authentication_id),
                                status_code=200,
                                status_message="Secret retrieved successfully.",
                                data=raw_data,
                            )
                        )
                    else:
                        raise Exception(
                            f"Secret store MCP returned non-200 for agent {agent_id}: "
                            f"{response.structured_content.get('message')}"
                        )
                except Exception as per_agent_err:
                    logger.error(
                        "Error fetching secret for agent %s: %s",
                        agent_id,
                        per_agent_err,
                        exc_info=True,
                    )
                    failed += 1
                    results.append(
                        BulkAgentSecretItem(
                            agent_id=agent_id,
                            name=agent_name,
                            agent_authentication_id=str(agent_authentication_id),
                            status_code=500,
                            status_message="Failed to retrieve secret from secret store.",
                            data=None,
                        )
                    )
    except Exception as e:
        logger.error("Bulk secret fetch failed: %s", e, exc_info=True)
        return BulkSecretOutputSchema(
            success=False,
            status_code=500,
            status_message=str(e),
            message=str(e),
            total=total,
            fetched=fetched,
            failed=(total - fetched) if total else 0,
            results=results,
        )

    overall_success = failed == 0
    if overall_success:
        message = f"Retrieved secrets for {fetched} agent(s)."
        status_code = 200
        status_message = "Retrieved secrets successfully."
    else:
        message = (
            f"Retrieved secrets for {fetched} agent(s); {failed} agent(s) failed. "
            "See individual results for details."
        )
        status_code = 500
        status_message = "Failed to retrieve secrets for one or more agents."

    return BulkSecretOutputSchema(
        success=overall_success,
        status_code=status_code,
        status_message=status_message,
        message=message,
        total=total,
        fetched=fetched,
        failed=failed,
        results=results,
    )


# Sample GraphQL queries:
#
# # 1. Only untenanted agents (federated_tenant_id IS NULL) in catalogs 3, 4, 5
# query {
#   fetchBulkSecretDetails(catalogIds: [3, 4, 5]) {
#     success statusCode statusMessage message total fetched failed
#     results { agentId name agentAuthenticationId statusCode statusMessage data }
#   }
# }
#
# # 2. Only specific tenants (7, 9) in catalogs 3, 4, 5
# query {
#   fetchBulkSecretDetails(catalogIds: [3, 4, 5], federatedTenantIds: [7, 9]) {
#     success statusCode statusMessage total fetched failed
#     results { agentId name agentAuthenticationId statusCode statusMessage data }
#   }
# }
#
# # 3. Untenanted + specific tenants (null + 7 + 9) in catalogs 3, 4, 5
# query {
#   fetchBulkSecretDetails(catalogIds: [3, 4, 5], federatedTenantIds: [null, 7, 9]) {
#     success statusCode statusMessage total fetched failed
#     results { agentId name agentAuthenticationId statusCode statusMessage data }
#   }
# }
