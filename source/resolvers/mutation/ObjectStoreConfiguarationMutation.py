import base64

from graphql import GraphQLError
from graphene import Mutation, String, List, Int
from schemas.graphql.objectStoreSchema import ObjectStoreConfigOutputSchema
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.encryption.encryptionData import decrypt_key, encrypt_key
from services.auth.check_kcrole_settings import check_roles_object_store_config
from services.auth.contibution_roles import ADMIN

class ObjectStoreConfiguration(Mutation):
    class Arguments:
        query_type = String(required=True)
        storage_type = String(required=True)
        bucket_name = String(required=True)
        region = String(required=True)
        access_key = String(required=True)
        secret_key = String(required=True)
        object_storage_id = Int()

    object_storage_config_output = List(ObjectStoreConfigOutputSchema)

    @check_roles_object_store_config(ObjectStoreConfigOutputSchema, ADMIN)
    async def mutate(self, info, **kwargs):
        result = []

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception("Database connection failed")
            
            encrypted_access_key, ok = encrypt_key(kwargs["access_key"])
            if not ok:
                raise Exception(f"Encryption failed: {encrypted_access_key}")
            
            encrypted_secret_key, ok = encrypt_key(kwargs["secret_key"])
            if not ok:
                raise Exception(f"Encryption failed: {encrypted_secret_key}")
            
            async with db_pool.acquire() as conn:
                if kwargs["query_type"] == "insert":
                    await conn.execute(
                        """
                        INSERT INTO neump.object_storage_config
                        (storage_type, bucket_name, region, access_key, secret_key)
                        VALUES ($1, $2, $3, $4, $5)
                        """,
                        kwargs["storage_type"],
                        kwargs["bucket_name"],
                        kwargs["region"],
                        encrypted_access_key,
                        encrypted_secret_key
                        
                    )
                elif kwargs["query_type"] == "update":
                    if not kwargs.get("object_storage_id"):
                        raise GraphQLError("objectStorageId is required for update operation")                   
                    await conn.execute(
                        """
                        UPDATE neump.object_storage_config
                        SET  access_key = $1, secret_key = $2
                        WHERE object_storage_id = $3
                        """,
                        encrypted_access_key,
                        encrypted_secret_key,
                        kwargs["object_storage_id"]
                    )

                result.append({
                    "status_code": 200,
                    "status_message": "success",
                    "data": f"Storage data {kwargs['query_type'] == 'insert' and 'inserted' or 'updated'} successfully"
                })

        except Exception as e:
            result.append({
                "status_code": 500,
                "status_message": "failed",
                "data": str(e)
            })

        return ObjectStoreConfiguration(
            object_storage_config_output=result
        )
    

"""
  mutation ObjectStoreConfiguration{
    ObjectStoreConfiguration(
      queryType: <"insert" or "update">
      accessKey: <accessKey>
      bucketName: <bucketName>
      region: <region>
      secretKey: <secretKey>
      storageType: <storageType>
      objectStorageId: <objectStorageId>  # Required only for update operation
    ) {
      objectStorageConfigOutput {
        statusCode
        statusMessage
        data
      }
    }
  }
"""
