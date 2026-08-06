from collections import defaultdict
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchContributionByDepartmentSchema import FetchContributionByDepartmentOutputSchema,DepartmentContributionModel,StatusCountModel
from services.contributeService import fetch_combined_department_status_counts

from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents

@require_roles_with_response(FetchContributionByDepartmentOutputSchema, ADMIN, CONTRIBUTOR)
async def fetch_department_contribution_counts(root, info, **kwargs):
    try:
        # Access user details from context
        user = info.context.get("user")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_combined_department_status_counts(db_pool,user)

        if not rows:
            return FetchContributionByDepartmentOutputSchema(
                status_code=200,
                status_message="Success",
                data=[]
            )

        grouped = defaultdict(lambda: {
            "department_name": None,
            "statuses": [],
            "total_count": 0
        })

        for row in rows:
            dept_id = row["department_id"]

            grouped[dept_id]["department_name"] = row["department_name"]
            grouped[dept_id]["statuses"].append(
                StatusCountModel(
                    status=row["contribution_status"],
                    count=row["count"]
                )
            )
            grouped[dept_id]["total_count"] += row["count"]

        result = [
            DepartmentContributionModel(
                department_id=dept_id,
                department_name=data["department_name"],
                total_count=data["total_count"],
                statuses=data["statuses"]
            )
            for dept_id, data in grouped.items()
        ]
        
        lang = kwargs.get("lang", "en-English")
        data_for_translation = [{"department_name": dept.department_name}for dept in result]
        translated = await get_agents(data_for_translation, lang, ["department_name"])
        for i, dept in enumerate(result):
            dept.department_name = translated[i]["department_name"]

        return FetchContributionByDepartmentOutputSchema(
            status_code=200,
            status_message="Success",
            data=result
        )

    except Exception as e:
        print(f"ERROR while Fetching Department Contribution Counts: {str(e)}")
        return FetchContributionByDepartmentOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )
    
'''
query FetchContributionByDepartment {
    fetchContributionByDepartment(role: "<role>") {
        statusCode
        statusMessage
        data {
            departmentId
            departmentName
            totalCount
            statuses {
                status
                count
            }
        }
    }
}
'''