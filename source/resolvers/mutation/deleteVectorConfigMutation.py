import graphene
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.deleteVectorConfigSchema import DeleteVectorConfigOutputSchema
from services.auth.check_kcrole_settings import check_roles_vector_updates
from services.auth.contibution_roles import ADMIN


class DeleteVectorConfig(graphene.Mutation):

    class Arguments:
        vector_config_id = graphene.Int(required=True)
        username = graphene.String(required=True)
        hard_delete = graphene.Boolean(required=False)

    Output = DeleteVectorConfigOutputSchema

    @check_roles_vector_updates(DeleteVectorConfigOutputSchema, ADMIN)
    async def mutate(self, info, vector_config_id, username, hard_delete=False):

        try:
            db_pool = await get_db_pool()

            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            async with db_pool.acquire() as connection:

                if hard_delete:

                    query = """
                        DELETE FROM neump.vector_config
                        WHERE vector_config_id = $1
                        AND username = $2
                        RETURNING username;
                    """

                else:

                    query = """
                        UPDATE neump.vector_config
                        SET is_active = false
                        WHERE vector_config_id = $1
                        AND username = $2
                        RETURNING username;
                    """

                result = await connection.fetchval(
                    query,
                    vector_config_id,
                    username
                )

            if not result:

                return DeleteVectorConfigOutputSchema(
                    success=False,
                    username=None,
                    error_code="NOT_FOUND",
                    message="Vector configuration not found"
                )

            return DeleteVectorConfigOutputSchema(
                success=True,
                username=result,
                error_code=None,
                message="Vector configuration deleted successfully"
            )

        except Exception as e:

            return DeleteVectorConfigOutputSchema(
                success=False,
                username=None,
                error_code="DELETE_FAILED",
                message=f"Failed to delete vector configuration: {str(e)}"
            )
