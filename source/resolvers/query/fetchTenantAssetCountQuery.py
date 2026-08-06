from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchTenantAssetCountSchema import (
    FetchTenantAssetCountOutputSchema,
)
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN


async def _resolve_tenant_name(conn, tenant_id):
    if tenant_id is None:
        return ""

    return await conn.fetchval(
        """
        SELECT federated_tenant_name
        FROM neump.federated_tenant
        WHERE federated_tenant_id = $1
          AND is_active = TRUE
        LIMIT 1
        """
        ,
        tenant_id,
    )


@check_roles_data_none(FetchTenantAssetCountOutputSchema, ADMIN)
async def fetch_tenant_asset_count(root, info, tenant_id=None):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        async with db_pool.acquire() as conn:
            tenant_name = await _resolve_tenant_name(conn, tenant_id)
            rows = await conn.fetch(
                """
                SELECT
                    c.catalog_id,
                    c.catalog_name,
                    cd.catalog_data_id,
                    cd.catalog_data_name,
                    (
                        SELECT COUNT(DISTINCT a.asset_id)
                        FROM neump.agent a
                        WHERE cd.catalog_data_id = ANY(a.catalog_data_id)
                          AND a.is_active = TRUE
                          AND a.is_publish = TRUE
                          AND (
                              ($1::int IS NULL AND a.federated_tenant_id IS NULL)
                              OR ($1::int IS NOT NULL AND a.federated_tenant_id = $1::int)
                          )
                    ) AS agent_count,
                    (
                        SELECT COUNT(DISTINCT m.asset_id)
                        FROM neump.mcp m
                        WHERE cd.catalog_data_id = ANY(m.catalog_data)
                          AND m.active = TRUE
                          AND m.published = TRUE
                          AND (
                              ($1::int IS NULL AND m.federated_tenant_id IS NULL)
                              OR ($1::int IS NOT NULL AND m.federated_tenant_id = $1::int)
                          )
                    ) AS mcp_count
                FROM neump.catalog c
                INNER JOIN neump.catalog_data cd
                    ON cd.catalog_id = c.catalog_id AND cd.is_active = TRUE
                WHERE c.is_active = TRUE
                ORDER BY c.catalog_id, cd.catalog_data_id
                """,
                tenant_id,
            )

        catalog_map = {}
        for row in rows:
            item = dict(row)
            catalog_id = item["catalog_id"]
            agent_count = int(item["agent_count"] or 0)
            mcp_count = int(item["mcp_count"] or 0)
            sub_total = agent_count + mcp_count

            if catalog_id not in catalog_map:
                catalog_map[catalog_id] = {
                    "id": catalog_id,
                    "level": "L1",
                    "name": item["catalog_name"],
                    "Agents": 0,
                    "MCPs": 0,
                    "total_count": 0,
                    "subcatalogs": [],
                }

            catalog_map[catalog_id]["subcatalogs"].append(
                {
                    "id": item["catalog_data_id"],
                    "level": "L2",
                    "name": item["catalog_data_name"],
                    "Agents": agent_count,
                    "MCPs": mcp_count,
                    "total_count": sub_total,
                }
            )
            catalog_map[catalog_id]["Agents"] += agent_count
            catalog_map[catalog_id]["MCPs"] += mcp_count
            catalog_map[catalog_id]["total_count"] += sub_total

        grand_total = {
            "Agents": 0,
            "MCPs": 0,
            "total_count": 0,
        }
        catalogs = []

        for entry in catalog_map.values():
            grand_total["Agents"] += entry["Agents"]
            grand_total["MCPs"] += entry["MCPs"]
            grand_total["total_count"] += entry["total_count"]
            catalogs.append(entry)

        return FetchTenantAssetCountOutputSchema(
            status_code=200,
            status_message="Success",
            tenant_name=tenant_name,
            grand_total=grand_total,
            catalogs=catalogs,
        )
    except Exception as exc:
        print(f"ERROR while fetching tenant asset count: {str(exc)}")
        return FetchTenantAssetCountOutputSchema(
            status_code=500,
            status_message=str(exc),
            tenant_name=None,
            grand_total=None,
            catalogs=[],
        )
