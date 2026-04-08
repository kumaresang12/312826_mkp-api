from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def add_catalog(pool: Pool, item: dict):

    async with pool.acquire() as conn:

        try:

            catalog_name = item["catalog_name"].strip()
            catalog_description = item.get("catalog_description")

            if catalog_description is not None:
                catalog_description = catalog_description.strip()

            # Duplicate check
            existing = await conn.fetchrow(
                """
                SELECT catalog_id
                FROM neump.catalog
                WHERE LOWER(catalog_name) = LOWER($1)
                """,
                catalog_name
            )

            if existing:
                return {"error": "Catalog with this name already exists"}

            row = await conn.fetchrow(
                """
                INSERT INTO neump.catalog
                (catalog_name, catalog_description)
                VALUES ($1,$2)
                RETURNING catalog_id, catalog_name, catalog_description, is_active
                """,
                catalog_name,
                catalog_description
            )

            return dict(row)

        except Exception as e:
            logger.error(f"Error adding catalog: {str(e)}")
            return {"error": "Database error while adding catalog"}
