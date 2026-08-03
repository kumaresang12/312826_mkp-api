from collections import defaultdict
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchContributionsSchema import FetchContributionsOutputSchema, ContributionItemModel, ValidationItemModel
from services.contributeService import fetch_agents_with_validations
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER
from services.languageTranslationService import get_agents

@require_roles_with_response(FetchContributionsOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetch_contributions(root, info, **kwargs):
    try:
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
                    "repo_url": row["repo_url"],
                    "data": [],
                    "a2a_compliant":row["a2a_compliant"],
                    "mcp_compliant":row["mcp_compliant"]
                }

            if row["validator_id"] is not None:
                meta[cid]["data"].append({
                    "id": row["id"],
                    "validator_id": row["validator_id"],
                    "validator_name": row["validator_name"],
                    "validator_status": row["validator_status"]
                })

        contributions_dict = list(meta.values())

        lang = kwargs.get("lang", "en-English")

        top_payload = [
            {
                "name": item["name"],
                "department_name": item["department_name"],
                "created_by":item["created_by"]
            }
            for item in contributions_dict
        ]

        translated_top = await get_agents(
            top_payload,
            lang,
            ["name", "department_name","created_by"]
        )

        for i, t in enumerate(translated_top):
            contributions_dict[i]["name"] = t.get("name", contributions_dict[i]["name"])
            contributions_dict[i]["department_name"] = t.get("department_name", contributions_dict[i]["department_name"])
            contributions_dict[i]["created_by"] = t.get(
                "created_by",
                contributions_dict[i]["created_by"]
            )

        validator_payload = []
        index_map = []

        for i, item in enumerate(contributions_dict):
            for j, v in enumerate(item.get("data", [])):
                validator_payload.append({
                    "validator_name": v.get("validator_name")
                })
                index_map.append((i, j))

        if validator_payload:
            translated_validators = await get_agents(
                validator_payload,
                lang,
                ["validator_name"]
            )

            for (i, j), t in zip(index_map, translated_validators):
                contributions_dict[i]["data"][j]["validator_name"] = t.get(
                    "validator_name",
                    contributions_dict[i]["data"][j]["validator_name"]
                )

        contributions = [
            ContributionItemModel(
                agent_id=item["agent_id"],
                name=item["name"],
                agent_type=item["agent_type"],
                version=item["version"],
                contribution_id=item["contribution_id"],
                contribution_status=item["contribution_status"],
                branch=item["branch"],
                merge_ref=item["merge_ref"],
                duration=item["duration"],
                created_by=item["created_by"],
                department_name=item["department_name"],
                deployed=item["deployed"],
                runtime=item["runtime"],
                enabled_for_user=item["enabled_for_user"],
                repo_url=item["repo_url"],
                a2a_compliant=item["a2a_compliant"],
                mcp_compliant=item["mcp_compliant"],
                data=[
                    ValidationItemModel(
                        id=v["id"],
                        validator_id=v["validator_id"],
                        validator_name=v["validator_name"],
                        validator_status=v["validator_status"]
                    )
                    for v in item.get("data", [])
                ]
            )
            for item in contributions_dict
        ]

        return FetchContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=contributions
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
            a2a_compliant
            mcp_compliant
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