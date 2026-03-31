from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchContributionCountSchema import FetchContributioCountOutputSchema, StatusCountModel
from services.contributeService import REVIEWER, fetch_combined_status_counts
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents

@require_roles_with_response(FetchContributioCountOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetch_contribution_counts(root, info, **kwargs):
    try:
        # Access user details from context
        user = info.context.get("user")
        statuses = kwargs.get("statuses")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows, total_count = await fetch_combined_status_counts(db_pool, user, statuses)

        result = [
            StatusCountModel(
                status=row["contribution_status"],
                count=row["count"]
            )
            for row in rows
        ]
        
        lang = kwargs.get("lang", "en-English")
        
        data_for_translation = [{"status": row["contribution_status"]}for row in rows]
        
        translated = await get_agents(data_for_translation,lang,["status"])
        
        result = [
            StatusCountModel(
                status=row["contribution_status"],
                count=row["count"],
                status_label=translated[i]["status"]
            )
            for i, row in enumerate(rows)
        ]

        return FetchContributioCountOutputSchema(
            status_code=200,
            status_message="Success",
            total_count=total_count,
            data=result
        )

    except Exception as e:
        print(f"ERROR while Fetching Agent Status Counts: {str(e)}")
        return FetchContributioCountOutputSchema(
            status_code=500,
            status_message="Failed",
            total_count=0,
            data=[]
        )
    
'''
query FetchContributionCount {
    fetchContributionCount(role: "<role>") {
        statusCode
        statusMessage
        totalCount
        data {
            status
            count
        }
    }
}
'''