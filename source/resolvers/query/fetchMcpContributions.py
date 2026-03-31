from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchMcpContributionsSchema import FetchMcpContributionsOutputSchema, McpContributionItemModel
from services.contributeService import fetch_mcps_for_contributions
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents


@require_roles_with_response(FetchMcpContributionsOutputSchema, ADMIN, CONTRIBUTOR)
async def fetch_mcp_contributions(root, info, **kwargs):
    try:
        user = info.context.get("user")

        mcp_name = kwargs.get("mcpName")
        departments = kwargs.get("departments")
        statuses = kwargs.get("statuses")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_mcps_for_contributions(
            db_pool,
            user,
            mcp_name,
            departments,
            statuses,
        )

        if not rows:
            return FetchMcpContributionsOutputSchema(
                status_code=200,
                status_message="Success",
                data=[],
            )

        contributions = [
            McpContributionItemModel(
                id=row["id"],
                contribution_id=row.get("contribution_id"),
                asset_id=row["asset_id"],
                name=row["name"],
                mcp_type=row["mcp_type"],
                version=row["version"],
                contribution_status=row["contribution_status"],
                merge_ref=row["merge_ref"],
                duration=row["duration"],
                publisher=row["publisher"],
                department_name=row["department_name"],
                published=row["published"],
                deployed=row["deployed"],
                usage=row.get("usage"),
                enabled_for_user=row["enabled_for_user"],
            )
            for row in rows
        ]

        contributions_dict = [c.dict() for c in contributions]
        
        translating_fields = ["name", "department_name", "contribution_status"]


        translated_data = await get_agents(
            contributions_dict,
            kwargs.get("lang", "en-English"),
            translating_fields
        )


        return FetchMcpContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=translated_data,
        )

    except Exception as e:
        print(f"ERROR while Fetching MCP Contributions: {str(e)}")
        return FetchMcpContributionsOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[],
        )


'''
query FetchMcpContributions {
    fetchMcpContributions(
        mcpName: "<mcp_name_pattern>",
        departments: ["<dept_1>", "<dept_2>"],
        statuses: ["<status_1>", "<status_2>"]
    ) {
        statusCode
        statusMessage
        data {
            id
            contributionId
            assetId
            name
            mcpType
            version
            contributionStatus
            mergeRef
            duration
            publisher
            departmentName
            published
            deployed
            usage
            enabledForUser
        }
    }
}
'''
 