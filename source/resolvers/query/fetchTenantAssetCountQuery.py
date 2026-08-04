from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchTenantAssetCountSchema import (
    FetchTenantAssetCountOutputSchema,
)
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN


@check_roles_data_none(FetchTenantAssetCountOutputSchema, ADMIN)
async def fetch_tenant_asset_count(root, info, tenant_id=None):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        async with db_pool.acquire() as conn:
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
                    ) AS mcp_count,
                    (
                        SELECT COUNT(DISTINCT s.asset_id)
                        FROM neump.skill s
                        WHERE cd.catalog_data_id = ANY(s.catalog_data)
                          AND s.active = TRUE
                          AND s.published = TRUE
                          AND (
                              ($1::int IS NULL AND s.federated_tenant_id IS NULL)
                              OR ($1::int IS NOT NULL AND s.federated_tenant_id = $1::int)
                          )
                    ) AS skill_count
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
            skill_count = int(item["skill_count"] or 0)
            sub_total = agent_count + mcp_count + skill_count

            if catalog_id not in catalog_map:
                catalog_map[catalog_id] = {
                    "level": "L1",
                    "name": item["catalog_name"],
                    "_agent": 0,
                    "_mcp": 0,
                    "_skill": 0,
                    "total_count": 0,
                    "subcatalogs": [],
                }

            catalog_map[catalog_id]["subcatalogs"].append(
                {
                    "level": "L2",
                    "name": item["catalog_data_name"],
                    "total_count": sub_total,
                }
            )
            catalog_map[catalog_id]["_agent"] += agent_count
            catalog_map[catalog_id]["_mcp"] += mcp_count
            catalog_map[catalog_id]["_skill"] += skill_count
            catalog_map[catalog_id]["total_count"] += sub_total

        grand_total = {
            "agent_count": 0,
            "mcp_count": 0,
            "skill_count": 0,
            "total_count": 0,
        }
        catalogs = []

        for entry in catalog_map.values():
            grand_total["agent_count"] += entry.pop("_agent")
            grand_total["mcp_count"] += entry.pop("_mcp")
            grand_total["skill_count"] += entry.pop("_skill")
            grand_total["total_count"] += entry["total_count"]
            catalogs.append(entry)

        return FetchTenantAssetCountOutputSchema(
            status_code=200,
            status_message="Success",
            grand_total=grand_total,
            catalogs=catalogs,
        )
    except Exception as exc:
        print(f"ERROR while fetching tenant asset count: {str(exc)}")
        return FetchTenantAssetCountOutputSchema(
            status_code=500,
            status_message=str(exc),
            grand_total=None,
            catalogs=[],
        )
