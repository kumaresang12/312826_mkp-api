from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def update_department_catalog(pool: Pool, input):

    async with pool.acquire() as conn:
        async with conn.transaction():
            try:
                if input.catalogs:
                    for item in input.catalogs:
                        await conn.execute("""
                            UPDATE neump.department_catalog_mapper
                            SET is_active = $1
                            WHERE department_id = $2
                              AND catalog_id = $3
                        """,
                        item.is_active,
                        input.department_id,
                        item.catalog_id
                        )

                return True

            except Exception as e:
                logger.error(f"Error updating department catalogs: {str(e)}")
                return False
