from graphql import GraphQLError
from datetime import datetime
from graphene import Mutation, String, List
from schemas.graphql.cartSchema import RemoveCartOutputSchema,RemoveCartInputSchema
from connector.database.postgresConnector import get_db_pool, DBConnectionError
class RemoveCartMutation(Mutation):

    class Arguments:
        name = String(required = True)
        asset = String(required = True)
        status = String(required = True)

    removeCartoutput = List(RemoveCartOutputSchema)

    async def mutate(self, info, **kwargs):
        result=[]

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(get_db_pool.error))
            if kwargs:
                async with db_pool.acquire() as conn:
                    removeCartResult = await conn.execute(
                        """
                        UPDATE neump.provision
                        SET assets = array_remove(assets, $1)
                        WHERE name = $2 AND status = $3
                        """,
                        kwargs['asset'],
                        kwargs['name'],
                        kwargs['status']
                    )
                    if removeCartResult != "error":
                        result.append({"status_code": 200, "status_message": "success", "data": "Asset removed successfully "})
                    else:
                        result.append({"StatusCode": 500,  "status_message": "failed", "data": "An unexpected error occurred while removing the asset."})
            else:
                result.append({"StatusCode": 500, "status_message": "failed", "data": "Provide data to remove asset"})

        except(Exception, GraphQLError) as e:
            result.append({"StatusCode": 500,  "status_message": "failed", "data": "An unexpected error occurred while removing the asset."})

        return RemoveCartMutation(removeCartoutput = result)


