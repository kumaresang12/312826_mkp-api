from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchSolutionSchema import SolutionOutputSchema, SolutionModel
from services.auth.graphql_auth import graphql_require_auth

async def fetch_solutions(root,info):

    user = graphql_require_auth(info)
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                solution_id,
                solution_name,
                description,
                is_active,
                image,
                reference_table_name
            FROM neump.solution
            WHERE is_active = TRUE
            ORDER BY solution_id
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            solutions = [SolutionModel(
                solution_id=r["solution_id"],
                solution_name=r["solution_name"],
                description=r["description"],
                is_active=r["is_active"],
                image=r["image"],
                reference_table_name=r["reference_table_name"]
            )
            for r in records
        ]
        return SolutionOutputSchema(
            status_code=200,
            status_message="Success",
            data=solutions
        )
    except Exception as e:
        print(f"ERROR while Fetching Solution Data: {str(e)}") 
        return SolutionOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

'''
query FetchSolutions {
    fetchSolutions {
        statusCode
        statusMessage
        data {
            solutionId
            solutionName
            description
            isActive
            image
            referenceTableName
        }
    }
}
'''
