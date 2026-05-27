from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.objectStoreSchema import FetchObjectStoreOutputSchema, ObjectStoreModel
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN,CONTRIBUTOR,USER,REVIEWER

@check_roles_data_list(FetchObjectStoreOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetch_object_store_data(root,info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                object_storage_id,
                storage_type,
                bucket_name,
                is_active,
                region
            FROM neump.object_storage_config
            WHERE is_active = TRUE
            ORDER BY object_storage_id;
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            storedata = [ObjectStoreModel(
                object_storage_id=r["object_storage_id"],
                storage_type=r["storage_type"],
                bucket_name=r["bucket_name"],
                is_active=r["is_active"],
                region=r["region"]
            )
            for r in records
        ]
        return FetchObjectStoreOutputSchema(
            status_code=200,
            status_message="Success",
            data=storedata
        )
    except Exception as e:
        print(f"ERROR while Fetching Object Store Data: {str(e)}") 
        return FetchObjectStoreOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

'''query FetchObjectStore {
    fetchObjectStoredata {
        statusCode
        statusMessage
        data {
            objectStorageId
            storageType
            bucketName
            isActive
            region
        }
    }
}'''
