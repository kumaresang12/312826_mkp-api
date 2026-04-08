import graphene
import base64
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.editVectorConfigSchema import EditVectorConfigOutputSchema


def encode_password(password: str) -> str:
    return base64.b64encode(password.encode("utf-8")).decode("utf-8")


class EditVectorConfig(graphene.Mutation):

    class Arguments:
        vector_config_id = graphene.Int(required=True)
        username = graphene.String(required=True)
        password = graphene.String(required=True)

    Output = EditVectorConfigOutputSchema

    async def mutate(self, info, vector_config_id, username, password):

        try:
            db_pool = await get_db_pool()

            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            encoded_password = encode_password(password)

            query = """
                UPDATE neump.vector_config
                SET password = $1
                WHERE vector_config_id = $2
                AND username = $3
                AND is_active = true
                RETURNING username;
            """

            async with db_pool.acquire() as connection:

                result = await connection.fetchval(
                    query,
                    encoded_password,
                    vector_config_id,
                    username
                )

            if not result:

                return EditVectorConfigOutputSchema(
                    success=False,
                    username=None,
                    error_code="NOT_FOUND",
                    message="Vector config not found"
                )

            return EditVectorConfigOutputSchema(
                success=True,
                username=result,
                error_code=None,
                message="Password updated successfully"
            )

        except Exception as e:

            return EditVectorConfigOutputSchema(
                success=False,
                username=None,
                error_code="UPDATE_FAILED",
                message=f"Failed to update password: {str(e)}"
            )
