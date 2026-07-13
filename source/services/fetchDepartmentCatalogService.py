from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def fetch_department_catalog(pool: Pool, department_id: int):
    async with pool.acquire() as conn:
        try:
            rows = await conn.fetch("""
                SELECT
                    d.department_id,
                    d.department_name,

                    c.catalog_id,
                    c.catalog_name,
                    c.catalog_description,

                    m.is_active,

                    cd.catalog_data_id,
                    cd.catalog_data_name,
                    cd.icon

                FROM neump.department d

                LEFT JOIN neump.department_catalog_mapper m
                    ON d.department_id = m.department_id

                LEFT JOIN neump.catalog c
                    ON m.catalog_id = c.catalog_id

                LEFT JOIN neump.catalog_data cd
                    ON m.catalog_data_id = cd.catalog_data_id

                WHERE d.department_id = $1

                ORDER BY c.catalog_id, cd.display_order, cd.catalog_data_id
            """, department_id)

            if not rows:
                return None

            department_data = {
                "department_id": rows[0]["department_id"],
                "department_name": rows[0]["department_name"],
                "catalogs": []
            }

            catalogs_map = {}

            for row in rows:
                if not row["catalog_id"]:
                    continue

                catalog_id = row["catalog_id"]

                if catalog_id not in catalogs_map:
                    catalogs_map[catalog_id] = {
                        "catalog_id": catalog_id,
                        "catalog_name": row["catalog_name"],
                        "catalog_description": row["catalog_description"],
                        "is_active": False,  # derived
                        "catalog_items": []
                    }
                    department_data["catalogs"].append(catalogs_map[catalog_id])

                if row["catalog_data_id"]:
                    item_active = row["is_active"]

                    catalogs_map[catalog_id]["catalog_items"].append({
                        "catalog_data_id": row["catalog_data_id"],
                        "catalog_data_name": row["catalog_data_name"],
                        "is_active": item_active,
                        "icon": row["icon"]
                    })

                    # derive catalog active
                    if item_active:
                        catalogs_map[catalog_id]["is_active"] = True

            return department_data

        except Exception as e:
            logger.error(f"Error fetching department catalogs: {str(e)}")
            return None
