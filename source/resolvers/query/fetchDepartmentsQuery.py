from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchDepartmentSchema import DepartmentOutputSchema, DepartmentModel
from services.auth.graphql_auth import graphql_require_auth
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER

@check_roles_data_list(DepartmentOutputSchema, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_departments(root,info, **kwargs):

    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                department_id,
                department_name,
                description,
                is_active,
                department_name AS display_name
            FROM neump.department
            WHERE is_active = TRUE
            ORDER BY department_id
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            solutions = [
                {
                    "department_id": r["department_id"],
                    "department_name": r["department_name"],
                    "description": r["description"],
                    "is_active": r["is_active"],
                    "display_name": r["display_name"],
                }
                for r in records
            ]
            
        translating_fields = ["display_name"]
        translated_data = await get_agents( solutions, kwargs.get("lang", "en-English"), translating_fields)

        return DepartmentOutputSchema(
            status_code=200,
            status_message="Success",
            data=translated_data
        )
    except Exception as e:
        print(f"ERROR while Fetching Department Data: {str(e)}") 
        return DepartmentOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

'''
query FetchDepartments {
    fetchDepartments {
        statusCode
        statusMessage
        data {
            departmentId
            departmentName
            description
            isActive
        }
    }
}
'''
