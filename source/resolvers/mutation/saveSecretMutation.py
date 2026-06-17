
import os
import json
import base64
import graphene
# from fastmcp import Client
from schemas.graphql.secretStoreSchema import SaveSecretInput, SaveSecretResponse
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.encryption.encryptionData import encrypt_key
from services.auth.check_kcrole_settings import check_roles_save_secret
from services.auth.contibution_roles import ADMIN



class SaveSecret(graphene.Mutation):

    class Arguments:
        input = SaveSecretInput(required=True)

    Output = SaveSecretResponse

    @check_roles_save_secret(SaveSecretResponse, ADMIN) 
    async def mutate(self, info, input):

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception("Database connection failed")
            
            encrypted_access_key, ok = encrypt_key(input.access_key)
            if not ok:
                raise Exception(f"Encryption failed: {encrypted_access_key}")
            
            encrypted_secret_key, ok = encrypt_key(input.secret_key)
            if not ok:
                raise Exception(f"Encryption failed: {encrypted_secret_key}")

            encrypted_kms_key, ok = encrypt_key(input.kms_key)
            if not ok:
                raise Exception(f"Encryption failed: {encrypted_kms_key}")
             
            async with db_pool.acquire() as conn:
                SecretStoreConfig = await conn.execute(
                    """
                    INSERT INTO neump.secret_store_config
                    (provider_type, region, access_key, secret_key, kms_key, config_mode)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    """,
                    input.provider_type,
                    input.region,
                    encrypted_access_key,
                    encrypted_secret_key,
                    encrypted_kms_key,
                    input.config_mode
                    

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
