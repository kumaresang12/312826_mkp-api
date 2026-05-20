import graphene
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.editVectorConfigSchema import EditVectorConfigOutputSchema
from services.encryption.encryptionData import encrypt_key
from services.auth.check_kcrole_settings import check_roles_vector_updates
from services.auth.contibution_roles import ADMIN


class EditVectorConfig(graphene.Mutation):

    class Arguments:
        vector_config_id = graphene.Int(required=True)
        username = graphene.String(required=True)
        password = graphene.String(required=True)

    Output = EditVectorConfigOutputSchema

    @check_roles_vector_updates(EditVectorConfigOutputSchema, ADMIN)
    async def mutate(self, info, vector_config_id, username, password):

        try:
            db_pool = await get_db_pool()

            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            # Encrypt password
            encrypted_password, ok = encrypt_key(password)
            if not ok:
                return EditVectorConfigOutputSchema(
                    success=False,
                    username=None,
                    error_code="ENCRYPTION_FAILED",
                    message=f"Encryption failed: {encrypted_password}"
                )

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
                    encrypted_password, 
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
