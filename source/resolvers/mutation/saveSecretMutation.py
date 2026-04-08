
import os
import json
import base64
import graphene
# from fastmcp import Client
from schemas.graphql.secretStoreSchema import SaveSecretInput, SaveSecretResponse
from connector.database.postgresConnector import get_db_pool, DBConnectionError


class SaveSecret(graphene.Mutation):

    class Arguments:
        input = SaveSecretInput(required=True)

    Output = SaveSecretResponse

    async def mutate(self, info, input):

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception("Database connection failed")

            async with db_pool.acquire() as conn:
                SecretStoreConfig = await conn.execute(
                    """
                    INSERT INTO neump.secret_store_config
                    (provider_type, region)
                    VALUES ($1, $2)
                    """,
                    input.provider_type,
                    input.region

                )

                if SecretStoreConfig != "error":
                    return SaveSecretResponse(
                        status_code=200,
                        status="success",
                        message="Secret store data inserted successfully "
                    )
                else:
                    return SaveSecretResponse(
                        status_code=500,
                        status="failed",
                        message="failed to insert secret store data"
                    )

        except Exception as e:
            return SaveSecretResponse(
                status_code=500,
                status="failed",
                message=str(e)

        )
