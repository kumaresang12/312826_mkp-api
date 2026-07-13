from graphene import Mutation, Int, String, UUID
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.updateProvisionStatusSchema import UpdateProvisionStatusOutputSchema

class update_provision_status(Mutation):
    class Arguments:
        provision_id = UUID(required=True)
        status = String(required=True)

    Output = UpdateProvisionStatusOutputSchema

    async def mutate(self, info, **kwargs):
        try:

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            # ---- Update provision status ----
            async with db_pool.acquire() as conn:
                    row = await conn.execute(
                        """
                        UPDATE neump.provision
                        SET status = $1
                        WHERE order_Id = $2
                        """,
                        kwargs['status'],
                        kwargs['provision_id']
                    )

            if not row:
                return UpdateProvisionStatusOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    data="No matching record found to update"
                )


            return UpdateProvisionStatusOutputSchema(
                status_code=200,
                status_message="Success",
                data="Provision status updated successfully"
            )

        except Exception as e:
            print(f"ERROR while Updating Provision Status: {str(e)}")
            return UpdateProvisionStatusOutputSchema(
                status_code=500,
                status_message="Failed",
                data="An unexpected error occurred while updating provision status."
            )
'''
mutation UpdateProvisionStatus {
    updateProvisionStatus(
        provisionId: <provision_id>
        status: "<status>"
    ) {
        statusCode
        statusMessage
        data
    }
}
'''