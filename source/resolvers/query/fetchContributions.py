from collections import defaultdict
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchContributionsSchema import FetchContributionsOutputSchema, ContributionItemModel, ValidationItemModel
from services.contributeService import fetch_agents_with_validations
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents

@require_roles_with_response(FetchContributionsOutputSchema, ADMIN, CONTRIBUTOR)
async def fetch_contributions(root, info, **kwargs):
    try:
        # Access user details from context
        user = info.context.get("user")

        agent_name = kwargs.get("agentName")
        departments = kwargs.get("departments")
        statuses = kwargs.get("statuses")
        failure_types = kwargs.get("failureTypes")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_agents_with_validations(
            db_pool,
            user,
            agent_name,
            departments,
            statuses
        )

        if not rows:
            return FetchContributionsOutputSchema(
                status_code=200,
                status_message="Success",
                data=[]
            )

        grouped = defaultdict(list)
        meta = {}

        for row in rows:
            cid = row["contribution_id"]

            if cid not in meta:
                meta[cid] = {
                    "agent_id": row["agent_id"],
                    "name": row["name"],
                    "agent_type": row["agent_type"],
                    "version": row["version"],
                    "contribution_status": row["contribution_status"],
                    "branch": row["branch"],
                    "merge_ref": row["merge_ref"],
                    "contribution_id": cid,
                    "duration": row["duration"],
                    "created_by": row["created_by"],
                    "department_name": row["department_name"],
                    "deployed": row["deployed"],
                    "runtime": row["runtime"],
                    "enabled_for_user": row["enabled_for_user"],
                    "repo_url":row["repo_url"]
                }

            if row["validator_id"] is not None:
                grouped[cid].append(
                    ValidationItemModel(
                        id=row["id"],
                        validator_id=row["validator_id"],
                        validator_name=row["validator_name"],
                        validator_status=row["validator_status"]
                    )
                )

        contributions = [
            ContributionItemModel(
                agent_id=meta[cid]["agent_id"],
                name=meta[cid]["name"],
                agent_type=meta[cid]["agent_type"],
                version=meta[cid]["version"],
                contribution_id=meta[cid]["contribution_id"],
                contribution_status=meta[cid]["contribution_status"],
                branch=meta[cid]["branch"],
                merge_ref=meta[cid]["merge_ref"],
                duration=meta[cid]["duration"],
                created_by=meta[cid]["created_by"],
                department_name= meta[cid]["department_name"],
                deployed=meta[cid]["deployed"],
                runtime=meta[cid]["runtime"],
                enabled_for_user= meta[cid]["enabled_for_user"],
                repo_url=meta[cid]["repo_url"],
                data=grouped.get(cid, [])
            )
            for cid in meta
        ]

        contributions_dict = [c.dict() for c in contributions]
        print("contributions_dict",contributions_dict)
        
        translating_fields = ["name", "department_name","contribution_status"]

        translated_data = await get_agents(contributions_dict, kwargs.get("lang", "en-English"), translating_fields)

        print("translated_data",translated_data)
        return FetchContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=translated_data
        )

    except Exception as e:
        print(f"ERROR while Fetching Contributions: {str(e)}")
        return FetchContributionsOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )
    
    
'''
query FetchContributions {
    fetchContributions(
        agentName: "<agent_name_pattern>"
        departments: ["<dept_1>", "<dept_2>"]
        statuses: ["<status_1>", "<status_2>"]
    ) {
        statusCode
        statusMessage
        data {
            agentId
            name
            agentType
            version
            contributionId
            contributionStatus
            branch
            mergeRef
            duration
            createdBy
            departmentName
            deployed
            runtime
            enabledForUser
            repo_url
            data {
                id
                validatorAgentId
                validatorAgentName
                validatorAgentStatus
            }
        }
    }
}

'''