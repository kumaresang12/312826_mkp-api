from schemas.graphql.cartSchema import (
    FetchCartOutput, 
    FetchedData, 
    CartData, 
    MessageObject
)
from connector.database.postgresConnector import get_db_pool, DBConnectionError

async def fetch_cart_query(root, info, **kwargs):
    # 1. Extract arguments
    name = kwargs.get('name')
    status = kwargs.get('status')
    
    
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    try:
        async with db_pool.acquire() as conn:
            cart_rows = await conn.fetch(
                """
                SELECT assets,order_id 
                FROM neump.provision 
                WHERE name = $1 AND status = $2
                """,
                name,
                status
            )

            assets = []
            for row in cart_rows:
                if row['assets']:
                    assets.extend(row['assets'])
            
            if not assets:
                return FetchCartOutput(
                    status_code=200,
                    status_message="Cart is empty",
                    data=FetchedData(
                        cart_count=0, 
                        total_price=0, 
                        cart_data=[]
                    )
                )
            
            query = """SELECT 
                a.agent_id,
                a.asset_id,
                a.agent_type,
                a.contribution_id,
                a.description,
                a.name,
                a.audience,
                a.capabilities,
                a.repo_url,
                a.ecr_url,
                a.branch,
                a.agent_endpoint,
                a.validation_status,
                a.is_publish,
                a.is_active, 
                a.a2a_compliant, 
                a.mcp_compliant, 
                a.time_saved_per_exec,
                a.est_roi,
                a.est_time_per_month,
                a.created_by,
                a.created_at,
                a.updated_at,
                a.version,
                a.cost_per_exec,
                a.est_net_val_per_month,
                d.department_name,
                COALESCE(
                    ARRAY_AGG(v.validator_name) 
                    FILTER (WHERE v.validator_name IS NOT NULL),
                    '{}'
                ) AS validators_list
            FROM neump.agent a
            LEFT JOIN neump.department d ON a.department_id = d.department_id
            LEFT JOIN neump.contribution_validation v ON a.contribution_id::text = v.contribution_id::text
            WHERE a.asset_id = ANY($1::text[])
            GROUP BY                
                a.agent_id,
                a.asset_id,
                a.agent_type,
                a.description,
                a.contribution_id,
                a.name,
                a.audience,
                a.capabilities,
                a.repo_url,
                a.ecr_url,
                a.branch,
                a.agent_endpoint,
                a.validation_status,
                a.is_publish,
                a.is_active, 
                a.a2a_compliant, 
                a.mcp_compliant, 
                a.time_saved_per_exec,
                a.est_roi,
                a.est_time_per_month,
                a.created_by,
                a.created_at,
                a.updated_at,
                a.version,
                a.cost_per_exec,
                a.est_net_val_per_month,
                d.department_name;
            """
            print(query) 
            agent_rows = await conn.fetch(query, assets)
            print(agent_rows)

            final_data_objects = [] 
            total_price_sum = 0

            for row in agent_rows:
                cost_per_exec = row['cost_per_exec'] if row['cost_per_exec'] is not None else 0
                est_time_per_month = row['est_time_per_month'] if row['est_time_per_month'] is not None else 0
                current_price = cost_per_exec * est_time_per_month
                total_price_sum += current_price
                agent_obj = CartData(
                    order_id = cart_rows[0]['order_id'],
                    agent_id=row['agent_id'],
                    asset_id=row['asset_id'],
                    agent_type=row['agent_type'],
                    contribution_id=row['contribution_id'],
                    description=row['description'],
                    name=row['name'],
                    audience=row['audience'],
                    capabilities=row['capabilities'],
                    repo_url=row['repo_url'],
                    ecr_url=row['ecr_url'],
                    branch=row['branch'],
                    agent_endpoint=row['agent_endpoint'],
                    validation_status=row['validation_status'],
                    is_publish=row['is_publish'],
                    is_active=row['is_active'],
                    a2a_compliant=row['a2a_compliant'],
                    mcp_compliant=row['mcp_compliant'],
                    time_saved_per_exec=row['time_saved_per_exec'],
                    est_roi=row['est_roi'],
                    est_time_per_month=row['est_time_per_month'],
                    est_net_val_per_month=row['est_net_val_per_month'],
                    created_by=row['created_by'],
                    created_at=row['created_at'],
                    updated_at=row['updated_at'],
                    version=row['version'],
                    cost_per_exec=row['cost_per_exec'],
                    department_name=row['department_name'],
                    prices=current_price,
                    validators_list = row['validators_list'] if row['validators_list'] is not None else []
                )
                final_data_objects.append(agent_obj)
                print(final_data_objects)



            return FetchCartOutput(
                status_code=200,
                status_message="Success",
                data=FetchedData(
                    cart_count=len(final_data_objects),
                    total_price=total_price_sum,
                    cart_data=final_data_objects
                )
            )

    except Exception as e:
        print(f"Error in resolve_fetch_cart: {str(e)}")
        return FetchCartOutput(
            status_code=500,
            status_message=f"Error: {str(e)}",
            data=MessageObject(message="An error occurred while fetching the cart.")
        )
