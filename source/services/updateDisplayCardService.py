from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def update_display_card_items(pool: Pool, input):
    """
    Update is_active flag for display card items
    """

    async with pool.acquire() as conn:
        async with conn.transaction():

            try:
                # Ensure input exists
                if input.card_items:
                    for item in input.card_items:
                        await conn.execute("""
                            UPDATE neump.display_card_items
                            SET is_active = $1
                            WHERE card_items_id = $2
                        """,
                        item.is_active,
                        item.card_items_id
                        )

                return True

            except Exception as e:
                # Log the exact error for debugging
                logger.error(f"Error updating display card items: {str(e)}")
                return False
