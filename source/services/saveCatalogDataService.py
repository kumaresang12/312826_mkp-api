from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def save_catalog_data(pool: Pool, input):

    async with pool.acquire() as conn:
        async with conn.transaction():

            try:

                if input.catalogs:
                    for catalog in input.catalogs:
                        await conn.execute("""
                            UPDATE neump.catalog
                            SET is_active=$1
                            WHERE catalog_id=$2
                        """,
                        catalog.is_active,
                        catalog.catalog_id
                        )

                if input.catalog_items:
                    for item in input.catalog_items:
                        await conn.execute("""
                            UPDATE neump.catalog_data
                            SET is_active=$1
                            WHERE catalog_data_id=$2
                        """,
                        item.is_active,
                        item.catalog_data_id
                        )

                return True

            except Exception as e:
                logger.error(f"Error saving catalog data: {str(e)}")
                return False
