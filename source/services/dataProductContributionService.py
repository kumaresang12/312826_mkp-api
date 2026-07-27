async def fetch_data_product_details(db_pool, data_product_id: int):
    query = """
        SELECT
            id,
            contribution_id,
            asset_id,
            name,
            description,
            type,
            version,
            publisher,
            domain,
            department,
            published,
            active,
            status,
            catalog,
            catalog_data,
            usage,
            updated_by,
            created_at,
            last_updated
        FROM neump.dataproduct
        WHERE id = $1
        LIMIT 1
    """

    async with db_pool.acquire() as connection:
        row = await connection.fetchrow(query, data_product_id)

    return dict(row) if row else None


async def update_data_product_status(
    db_pool,
    data_product_id: int,
    status: str,
    updated_by: str | None = None,
) -> bool:
    query = """
        UPDATE neump.dataproduct
        SET status = $1,
            updated_by = $2,
            last_updated = now()
        WHERE id = $3
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(
            query,
            status,
            updated_by,
            data_product_id,
        )

    return result == "UPDATE 1"


async def activate_data_product_contribution(
    db_pool,
    data_product_id: int,
    updated_by: str | None = None,
) -> bool:
    query = """
        UPDATE neump.dataproduct
        SET published = TRUE,
            updated_by = $1,
            last_updated = now()
        WHERE id = $2
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(
            query,
            updated_by,
            data_product_id,
        )

    return result == "UPDATE 1"
