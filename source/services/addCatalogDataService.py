from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def add_catalog_data(pool: Pool, item: dict):

    async with pool.acquire() as conn:

        try:

            catalog_id = item["catalog_id"]
            catalog_data_name = item["catalog_data_name"].strip()
            is_active = item["is_active"]

            # Check catalog exists
            catalog = await conn.fetchrow(
                """
                SELECT catalog_id
                FROM neump.catalog
                WHERE catalog_id = $1
                """,
                catalog_id
            )

            if not catalog:
                return {"error": "Invalid catalog_id"}

            # Duplicate check
            duplicate = await conn.fetchrow(
                """
                SELECT catalog_data_id
                FROM neump.catalog_data
                WHERE catalog_id = $1
                AND LOWER(catalog_data_name) = LOWER($2)
                """,
                catalog_id,
                catalog_data_name
            )

            if duplicate:
                return {"error": "Catalog data with this name already exists for this catalog"}

            row = await conn.fetchrow(
                """
                INSERT INTO neump.catalog_data
                (catalog_id, catalog_data_name, is_active)
                VALUES ($1,$2,$3)
                RETURNING catalog_data_id, catalog_id, catalog_data_name, is_active
                """,
                catalog_id,
                catalog_data_name,
                is_active
            )

            return dict(row)

        except Exception as e:
            logger.error(f"Error adding catalog data: {str(e)}")
            return {"error": "Database error while adding catalog data"}
