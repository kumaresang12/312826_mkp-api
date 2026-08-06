from asyncpg import Pool
from typing import Optional
import logging

logger = logging.getLogger(__name__)


async def fetch_catalog_data(pool: Pool, federated_tenant_id: Optional[int] = None):

    async with pool.acquire() as conn:

        try:
            if federated_tenant_id is not None:
                rows = await conn.fetch("""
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
                    AND cd.federated_tenant_id = $1
                    WHERE c.federated_tenant_id = $1
                    ORDER BY c.catalog_id, cd.display_order
                """, federated_tenant_id)
            else:
                rows = await conn.fetch("""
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
                    AND cd.federated_tenant_id IS NULL
                    WHERE c.federated_tenant_id IS NULL
                    ORDER BY c.catalog_id, cd.display_order
                """)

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
