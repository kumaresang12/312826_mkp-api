import uuid6
from graphene import NonNull, String, List, Mutation, Field
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.cartSchema import AddCartOutputSchema

class AddCartMutation(Mutation):
    class Arguments:
        name = String(required=True)
        assets = List(NonNull(String), required=True)
    
    Output = AddCartOutputSchema
    
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))
            async with db_pool.acquire() as conn:
                exists = await conn.fetchrow(
                    """
                    SELECT order_id, assets 
                    FROM neump.provision 
                    WHERE name = $1 AND status = 'In-cart'
                    """,
                    kwargs['name']
                )
                if exists:
                    await conn.execute(
                        """
                        UPDATE neump.provision 
                        SET assets = COALESCE(assets, ARRAY[]::varchar[]) || $1 
                        WHERE order_id = $2
                        """,
                        kwargs['assets'],
                        exists['order_id']
                    )
                    return AddCartOutputSchema(status_code = 200, status_message="success", data=f"Order created successfully with order id {exists['order_id']}")
                else:
                    new_order_id = str(uuid6.uuid7().hex)
                    await conn.execute(
                        """
                        INSERT INTO neump.provision (order_id, name, status, assets, order_type)
                        VALUES ($1, $2, 'In-cart', $3, 'provision')
                        """,
                        new_order_id, 
                        kwargs['name'], 
                        kwargs['assets']
                    )
                    return AddCartOutputSchema(status_code = 200, status_message="success", data=f"Order created successfully with order id {new_order_id}")
        except Exception as e:
            print(f"error: {str(e)}") 
            return AddCartOutputSchema(status_code = 500, status_message = "failed", data="An unexpected error occurred while processing your cart.")

        
