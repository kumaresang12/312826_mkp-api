from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchDomainSchema import DomainOutputSchema, DomainModel
from services.auth.graphql_auth import graphql_require_auth

async def fetch_domains(root,info):

    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                domain_id,
                domain_name,
                description,
                is_active
            FROM neump.domain
            WHERE is_active = TRUE
            ORDER BY domain_id
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            solutions = [DomainModel(
                domain_id=r["domain_id"],
                domain_name=r["domain_name"],
                description=r["description"],
                is_active=r["is_active"]
            )
            for r in records
        ]
        return DomainOutputSchema(
            status_code=200,
            status_message="Success",
            data=solutions
        )
    except Exception as e:
        print(f"ERROR while Fetching Domain Data: {str(e)}") 
        return DomainOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

'''
query FetchDomains {
    fetchDomains {
        statusCode
        statusMessage
        data {
            domainId
            domainName
            description
            isActive
        }
    }
}
'''
