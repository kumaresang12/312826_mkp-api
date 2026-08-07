from asyncpg import Pool
from typing import List, Optional
import logging

logger = logging.getLogger(__name__)


async def fetch_catalog_data(pool: Pool, federated_tenant_id: Optional[int] = None, catalog_ids: Optional[List[int]] = None):

    async with pool.acquire() as conn:

        try:
            params = []

            if federated_tenant_id is not None:
                params.append(federated_tenant_id)
                tenant_filter = f"c.federated_tenant_id = ${len(params)}"
                subcatalog_tenant_filter = f"cd.federated_tenant_id = ${len(params)}"
            else:
                tenant_filter = "c.federated_tenant_id IS NULL"
                subcatalog_tenant_filter = "cd.federated_tenant_id IS NULL"

            catalog_filter = ""
            if catalog_ids:
                params.append(catalog_ids)
                catalog_filter = f" AND c.catalog_id = ANY(${len(params)}::int[])"

            rows = await conn.fetch(f"""
                SELECT
                    c.catalog_id,
                    c.catalog_name,
                    c.catalog_description,
                    c.is_active AS catalog_active,
                    cd.catalog_data_id,
                    cd.catalog_data_name,
                    cd.is_active AS data_active,
                    cd.icon
                FROM neump.catalog c
                LEFT JOIN neump.catalog_data cd
                ON c.catalog_id = cd.catalog_id
                AND {subcatalog_tenant_filter}
                WHERE {tenant_filter}{catalog_filter}
                ORDER BY c.catalog_id, cd.display_order
            """, *params)

            catalogs = {}

            for row in rows:

                cid = row["catalog_id"]

                if cid not in catalogs:
                    catalogs[cid] = {
                        "catalog_id": cid,
                        "catalog_name": row["catalog_name"],
                        "catalog_description": row["catalog_description"],
                        "is_active": row["catalog_active"],
                        "catalog_items": []
                    }

                if row["catalog_data_id"]:
                    catalogs[cid]["catalog_items"].append({
                        "catalog_data_id": row["catalog_data_id"],
                        "catalog_data_name": row["catalog_data_name"],
                        "is_active": row["data_active"],
                        "icon": row["icon"]
                    })

            return catalogs.values()

        except Exception as e:
            logger.error(f"Error fetching catalog data: {str(e)}")
            return None
