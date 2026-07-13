import json
import graphene

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.editVectorConfigSchema import EditVectorConfigOutputSchema
from services.awsVectorSecretManagerService import update_vector_secret_password
from services.auth.check_kcrole_settings import check_roles_vector_updates
from services.auth.contibution_roles import ADMIN

VECTOR_CONFIG_TYPE = "VECTOR_DB_CONFIG"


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

            async with db_pool.acquire() as connection:
                row = await connection.fetchrow(
                    """
                    SELECT
                        id,
                        config_data
                    FROM neump.app_configurations
                    WHERE id = $1
                      AND config_type = $2
                      AND is_active = true
                    """,
                    vector_config_id,
                    VECTOR_CONFIG_TYPE
                )

            if not row:
                return EditVectorConfigOutputSchema(
                    success=False,
                    username=None,
                    error_code="NOT_FOUND",
                    message="Vector config not found"
                )

            config_data = row["config_data"]

            if isinstance(config_data, str):
                config_data = json.loads(config_data)

            secret_name = config_data.get("username") or config_data.get("password")

            if not secret_name:
                return EditVectorConfigOutputSchema(
                    success=False,
                    username=None,
                    error_code="SECRET_NAME_NOT_FOUND",
                    message="Secret name not found in vector config"
                )

            secret_update = await update_vector_secret_password(
                secret_name=secret_name,
                password=password
            )

            if not secret_update["success"]:
                return EditVectorConfigOutputSchema(
                    success=False,
                    username=None,
                    error_code="SECRET_UPDATE_FAILED",
                    message=secret_update["message"]
                )

            async with db_pool.acquire() as connection:
                await connection.execute(
                    """
                    UPDATE neump.app_configurations
                    SET updated_at = CURRENT_TIMESTAMP
                    WHERE id = $1
                      AND config_type = $2
                    """,
                    vector_config_id,
                    VECTOR_CONFIG_TYPE
                )

            return EditVectorConfigOutputSchema(
                success=True,
                username=username,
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
