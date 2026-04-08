from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)

ALLOWED_ASSET_TYPES = {"MCP", "Agent", "Product", "Skill", "Method"}


async def update_asset_types(pool: Pool, items: list):
    async with pool.acquire() as conn:
        async with conn.transaction():
            try:
                result = []

                for item in items:
                    asset_type_name = item["asset_type_name"]
                    is_active = bool(item["is_active"])

                    # Validate asset type name
                    if asset_type_name not in ALLOWED_ASSET_TYPES:
                        raise ValueError(f"Invalid asset type: {asset_type_name}")

                    # Check if exists (case-insensitive)
                    existing = await conn.fetchrow("""
                        SELECT asset_type_id
                        FROM neump.asset_type
                        WHERE LOWER(asset_type_name) = LOWER($1)
                    """, asset_type_name)

                    if existing:
                        # UPDATE existing record
                        row = await conn.fetchrow("""
                            UPDATE neump.asset_type
                            SET is_active = $1
                            WHERE LOWER(asset_type_name) = LOWER($2)
                            RETURNING asset_type_id,
                                      asset_type_name,
                                      description,
                                      is_active,
                                      image,
                                      reference_table_name,
                                      label
                        """, is_active, asset_type_name)

                    else:
                        # INSERT new record
                        row = await conn.fetchrow("""
                            INSERT INTO neump.asset_type (
                                asset_type_name,
                                is_active
                            )
                            VALUES ($1, $2)
                            RETURNING asset_type_id,
                                      asset_type_name,
                                      description,
                                      is_active,
                                      image,
                                      reference_table_name,
                                      label
                        """, asset_type_name, is_active)

                    # Build status message
                    status_message = (
                        f"{row['asset_type_name']} Enabled successfully"
                        if row["is_active"]
                        else f"{row['asset_type_name']} Disabled successfully"
                    )

                    row_dict = dict(row)
                    row_dict["message"] = status_message

                    result.append(row_dict)

                return result

            except Exception as e:
                logger.error(f"Error updating asset types: {str(e)}")
                return None
