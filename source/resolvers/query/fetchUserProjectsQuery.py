from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.projectTypeSchema import ProjectListResponseType
from services.fetchUserProjectsService import get_projects_by_enterprise_id
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER


@check_roles_data_list(ProjectListResponseType, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def fetch_user_projects_resolver(root, info, **kwargs):
    enterprise_id = kwargs.get("enterprise_id", "")

    try:
        pool = await get_db_pool()
        if isinstance(pool, DBConnectionError):
            return ProjectListResponseType(
                status_code=500,
                status_message="Database connection failed",
                data=[]
            )

        data = await get_projects_by_enterprise_id(pool, enterprise_id)

        return ProjectListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )

    except Exception as e:
        return ProjectListResponseType(
            status_code=500,
            status_message=f"Unexpected error: {str(e)}",
            data=[]
        )
