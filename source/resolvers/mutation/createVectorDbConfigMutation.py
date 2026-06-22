import graphene
from graphene import Mutation

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.createVectorDbConfig import create_vector_config
from schemas.graphql.createVectorDbConfigSchema import CreateVectorOutputSchema
from services.auth.check_kcrole_settings import check_roles_vector
from services.auth.contibution_roles import ADMIN


class CreateVectorConfig(graphene.Mutation):

    class Arguments:
        vector_type = graphene.String(required=True)
        url = graphene.String(required=True)
        port = graphene.Int(required=True)
        username = graphene.String(required=True)
        password = graphene.String(required=True)

    Output = CreateVectorOutputSchema

    @check_roles_vector(CreateVectorOutputSchema, ADMIN)
    async def mutate(self, info, **kwargs):

        vector_type = kwargs["vector_type"]
        url = kwargs["url"]
        port = kwargs["port"]
        username = kwargs["username"]
        password = kwargs["password"]

        try:
            pool = await get_db_pool()

        except DBConnectionError as e:
            return CreateVectorOutputSchema(
                success=False,
                vector_config_id=None,
                username=None,
                error_code="DB_CONNECTION_ERROR",
                message=f"Failed to connect to the database: {str(e)}"
            )

        try:
            success, vector_config_id, username_result, error = await create_vector_config(
                pool,
                vector_type,
                url,
                port,
                username,
                password
            )

            if not success:
                return CreateVectorOutputSchema(
                    success=False,
                    vector_config_id=None,
                    username=None,
                    error_code="VECTOR_CONFIG_EXISTS",
                    message=error
                )

            return CreateVectorOutputSchema(
                success=True,
                vector_config_id=vector_config_id,
                username=username_result,
                error_code=None,
                message="Vector configuration created successfully"
            )

        except Exception as e:
            return CreateVectorOutputSchema(
                success=False,
                vector_config_id=None,
                username=None,
                error_code="UNKNOWN_ERROR",
                message=f"Unexpected error: {str(e)}"
            )
