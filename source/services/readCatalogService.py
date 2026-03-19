from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def fetch_catalog_items(pool: Pool):
    async with pool.acquire() as conn:
        try:
            query = """
                SELECT
                    asset_type_id,
                    asset_type_name,
                    description,
                    is_active,
                    image,
                    reference_table_name,
                    label
                FROM neump.asset_type
                ORDER BY asset_type_id;
            """

            rows = await conn.fetch(query)

            return [dict(row) for row in rows]

        except Exception as e:
            logger.error(f"Error fetching asset types: {str(e)}")
            return None
