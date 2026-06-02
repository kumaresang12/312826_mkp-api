from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchSCMConfigSchema import SCMConfigModel, fetchSCMConfigOutputSchema
from services.encryption.encryptionData import decrypt_key, encrypt_key
import base64
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN,CONTRIBUTOR,USER,REVIEWER

@check_roles_data_list(fetchSCMConfigOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetch_scmConfig(root,info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
            scm_name,
            repo_url,
            organization,
            token_name
            FROM neump.scm_config;
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            print(records)
            scmDetails = [SCMConfigModel(
                scm_name = r['scm_name'],
                repo_url = r['repo_url'],
                organization = r['organization'],
                token_name = decrypt_key(r['token_name'])[0]
            )
            for r in records
        ]
        print(scmDetails)
        return fetchSCMConfigOutputSchema(
            status_code=200,
            status_message="Success",
            data=scmDetails
        )
    except Exception as e:
        print(f"ERROR while Fetching Solution Data: {str(e)}")
        return fetchSCMConfigOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

