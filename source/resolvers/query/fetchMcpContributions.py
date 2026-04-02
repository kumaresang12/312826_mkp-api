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

        # ✅ Step 1: Convert rows → dict (NO schema yet)
        contributions_dict = [
            {
                "id": row["id"],
                "contribution_id": row.get("contribution_id"),
                "asset_id": row["asset_id"],
                "name": row["name"],
                "mcp_type": row["mcp_type"],
                "version": row["version"],
                "contribution_status": row["contribution_status"],
                "merge_ref": row["merge_ref"],
                "duration": row["duration"],
                "publisher": row["publisher"],
                "department_name": row["department_name"],
                "published": row["published"],
                "deployed": row["deployed"],
                "usage": row.get("usage"),
                "enabled_for_user": row["enabled_for_user"],
            }
            for row in rows
        ]

        lang = kwargs.get("lang", "en-English")

        # ✅ Step 2: Translation
        translating_fields = ["name", "department_name", "mcp_type", "publisher"]

        translated_data = await get_agents(
            contributions_dict,
            lang,
            translating_fields
        )

        # ✅ Step 3: Apply Graphene schema
        contributions = [
            McpContributionItemModel(
                id=item["id"],
                contribution_id=item["contribution_id"],
                asset_id=item["asset_id"],
                name=item["name"],
                mcp_type=item["mcp_type"],
                version=item["version"],
                contribution_status=item["contribution_status"],
                merge_ref=item["merge_ref"],
                duration=item["duration"],
                publisher=item["publisher"],
                department_name=item["department_name"],
                published=item["published"],
                deployed=item["deployed"],
                usage=item["usage"],
                enabled_for_user=item["enabled_for_user"],
            )
            for item in translated_data
        ]

        return FetchMcpContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=contributions,
        )

    except Exception as e:
        print(f"ERROR while Fetching MCP Contributions: {str(e)}")
        return FetchMcpContributionsOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[],
        )