from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchSkillContributionsSchema import (
    FetchSkillContributionsOutputSchema,
    SkillContributionItemModel,
)
from services.contributeService import fetch_skills_for_contributions
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


@require_roles_with_response(FetchSkillContributionsOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def fetch_skill_contributions(root, info, **kwargs):
    try:
        user = info.context.get("user")

        skill_name = kwargs.get("skillName")
        departments = kwargs.get("departments")
        statuses = kwargs.get("statuses")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_skills_for_contributions(
            db_pool,
            user,
            skill_name,
            departments,
            statuses,
        )

        if not rows:
            return FetchSkillContributionsOutputSchema(
                status_code=200,
                status_message="Success",
                data=[],
            )

        contributions = [
            SkillContributionItemModel(
                id=row["id"],
                contribution_id=row.get("contribution_id"),
                asset_id=row["asset_id"],
                name=row["name"],
                skill_type=row["skill_type"],
                executable=row.get("executable"),
                version=row["version"],
                contribution_status=row["contribution_status"],
                repo_url=row.get("repo_url"),
                branch=row.get("branch"),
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

        return FetchSkillContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=contributions,
        )

    except Exception as e:
        print(f"ERROR while Fetching Skill Contributions: {str(e)}")
        return FetchSkillContributionsOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[],
        )


'''
query FetchContributionSkill {
    fetchContributionSkill(
        skillName: "<skill_name_pattern>",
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
            skillType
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
