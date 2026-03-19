from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogueSchemas import Product, FetchProductOutput


async def fetch_products_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        asset_id = kwargs.get("asset_id")
        query = (
            " SELECT * FROM neump.product WHERE asset_id = $1 AND is_active = TRUE AND is_publish = TRUE"
            if asset_id
            else " SELECT * FROM neump.product WHERE is_active = TRUE AND is_publish = TRUE"
        )
        async with db_pool.acquire() as connection:
            if asset_id:
                records = await connection.fetch(query, asset_id)
            else:
                records = await connection.fetch(query)
            products = [
                Product(
                    asset_id=r["asset_id"],
                    product_type=r["product_type"],
                    contribution_id=r["contribution_id"],
                    name=r["name"],
                    description=r["description"],
                    audience=r["audience"],
                    version=r["version"],
                    capabilities=r["capabilities"],
                    domain_ids=r["domain_ids"],
                    department_id=r["department_id"],
                    repo_url=r["repo_url"],
                    ecr_url=r["ecr_url"],
                    branch=r["branch"],
                    product_endpoint=r["product_endpoint"],
                    validation_status=r["validation_status"],
                    is_publish=r["is_publish"],
                    is_active=r["is_active"],
                    a2a_compliant=r["a2a_compliant"],
                    mcp_compliant=r["mcp_compliant"],
                    time_saved_per_exec=r["time_saved_per_exec"],
                    cost_per_exec=r["cost_per_exec"],
                    est_roi=r["est_roi"],
                    est_time_per_month=r["est_time_per_month"],
                    est_net_val_per_month=r["est_net_val_per_month"],
                    created_by=r["created_by"],
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                )
                for r in records
            ]
        return FetchProductOutput(
            status_code=200,
            status_message="Success",
            data=products,
        )
    except Exception as e:
        print(f"ERROR while Fetching Products Data: {str(e)}")
        return FetchProductOutput(
            status_code=500,
            status_message="Failed",
            data=[],
        )
