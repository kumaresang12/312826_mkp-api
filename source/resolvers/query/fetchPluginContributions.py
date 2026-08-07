from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchPluginContributionsSchema import (
    FetchPluginContributionsOutputSchema,
    PluginContributionItemModel,
)
from services.contributeService import fetch_plugins_for_contributions
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


@require_roles_with_response(FetchPluginContributionsOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetch_plugin_contributions(root, info, **kwargs):
    try:
        user = info.context.get("user")

        plugin_name = kwargs.get("pluginName")
        departments = kwargs.get("departments")
        statuses = kwargs.get("statuses")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_plugins_for_contributions(
            db_pool,
            user,
            plugin_name,
            departments,
            statuses,
        )

        if not rows:
            return FetchPluginContributionsOutputSchema(
                status_code=200,
                status_message="Success",
                data=[],
            )

        contributions = [
            PluginContributionItemModel(
                id=row["id"],
                contribution_id=row.get("contribution_id"),
                asset_id=row["asset_id"],
                name=row["name"],
                plugin_type=row["plugin_type"],
                version=row["version"],
                contribution_status=row["contribution_status"],
                repo_url=row.get("repo_url"),
                branch=row.get("branch"),
                merge_ref=row["merge_ref"],
                duration=row["duration"],
                publisher=row["publisher"],
                platform=row.get("platform"),
                department_name=row["department_name"],
                published=row["published"],
                usage=row.get("usage"),
                enabled_for_user=row["enabled_for_user"],
            )
            for row in rows
        ]

        return FetchPluginContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=contributions,
        )

    except Exception as e:
        print(f"ERROR while Fetching Plugin Contributions: {str(e)}")
        return FetchPluginContributionsOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[],
        )


'''
query fetchPluginContributions {
    fetchPluginContributions(
        pluginName: "<plugin_name_pattern>",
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
            pluginType
            version
            contributionStatus
            mergeRef
            duration
            publisher
            platform
            departmentName
            published
            usage
            enabledForUser
        }
    }
}
'''
