from graphql import GraphQLError
from graphene import Mutation, String, List, Field
from schemas.graphql.scmConfigSchema import SCMConfigOutputSchema
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.encryption.encryptionData import decrypt_key, encrypt_key
import base64
from services.auth.check_kcrole_settings import check_roles_scm_config
from services.auth.contibution_roles import ADMIN


class SCMConfigMutation(Mutation):

    class Arguments:
        scm_name = String(required=True)
        repo_url = String(required=True)
        organization = String(required=True)
        token_name = String(required=True)

    SCMConfigoutput = List(SCMConfigOutputSchema)

    @check_roles_scm_config(SCMConfigOutputSchema, ADMIN)
    async def mutate(self, info, **kwargs):
        result=[]

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(get_db_pool.error))
            if kwargs:
                async with db_pool.acquire() as conn:
                    token = kwargs['token_name']
                    encoded_token = encrypt_key(token)[0]
                    SCMConfigResult = await conn.execute(
                        """
                        INSERT INTO neump.scm_config (scm_name, repo_url, organization, token_name)
                        values ($1,$2,$3,$4)
                        """,
                        kwargs['scm_name'],
                        kwargs['repo_url'],
                        kwargs['organization'],
                        encoded_token
                    )
                    if SCMConfigResult != "error":
                        result.append({"status_code": 200, "status_message": "success", "data": "SCM data inserted successfully "})
                    else:
                        result.append({"StatusCode": 500,  "status_message": "failed", "data": "An unexpected error occurred while inserting data."})
            else:
                result.append({"StatusCode": 500, "status_message": "failed", "data": "Provide data to insert data"})

        except(Exception, GraphQLError) as e:
            result.append({"StatusCode": 500,  "status_message": "failed", "data": "An unexpected error occurred while inserting data."})

        return SCMConfigMutation(SCMConfigoutput = result)

