import os
import json
import base64
import graphene
from connector.database.postgresConnector import get_db_pool, DBConnectionError

from schemas.graphql.secretStoreSchema import FetchPrefixSecretsResponse,SecretStoreModel
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN,CONTRIBUTOR,USER,REVIEWER

@check_roles_data_list(FetchPrefixSecretsResponse, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetchSecretStoreConfig(self, info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                secret_store_id,
                provider_type,
                region,
                is_active
            FROM neump.secret_store_config
            WHERE is_active = TRUE
            ORDER BY secret_store_id;
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            storedata = [SecretStoreModel(
                secret_store_id=r["secret_store_id"],
                provider_type=r["provider_type"],
                region=r["region"],
                is_active=r["is_active"]
            )
            for r in records
        ]
        print(storedata)
        return FetchPrefixSecretsResponse(
            status_code=200,
            status_message="Success",
            data=storedata
        )
    except Exception as e:
        print(f"ERROR while Fetching secret Store Data: {str(e)}") 
        return FetchPrefixSecretsResponse(
            status_code=500,
            status_message="Failed",
            data=[]
        )   
