from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def fetch_display_cards(pool: Pool):
    """
    Fetch all display card items from DB
    """

    async with pool.acquire() as conn:

        try:
            rows = await conn.fetch("""
                SELECT
                    card_items_id,
                    card_name,
                    description,
                    logo,
                    is_active
                FROM neump.display_card_items
                ORDER BY card_items_id
            """)

            # Converting DB rows to list of dicts as it is GraphQL friendly
            result = []

            for row in rows:
                result.append({
                    "card_items_id": row["card_items_id"],
                    "card_name": row["card_name"],
                    "description": row["description"],
                    "logo": row["logo"],
                    "is_active": row["is_active"]
                })

            return result

        except Exception as e:
            logger.error(f"Error fetching display card items: {str(e)}")
            return None
