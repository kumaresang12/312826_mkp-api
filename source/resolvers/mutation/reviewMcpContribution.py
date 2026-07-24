import graphene

from connector.database.postgresConnector import DBConnectionError, get_db_pool
from schemas.graphql.updateMcpContributionSchema import (
    MCPContributionStatusItem,
    UpdateMcpContributionData,
    UpdateMcpContributionOutput,
)
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


class ReviewMcpContributionMutation(graphene.Mutation):
    class Arguments:
        id = graphene.Int(required=True)

    Output = UpdateMcpContributionOutput

    @require_roles_with_response(
        UpdateMcpContributionOutput,
        ADMIN,
        CONTRIBUTOR,
        unauthorized_kwargs={"data": UpdateMcpContributionData(mcp_details=[])},
    )
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user")
            user_email = user.get("email") if isinstance(user, dict) else None
            enterprise_mail_name = user_email.split("@")[0] if user_email and "@" in user_email else None

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            async with db_pool.acquire() as connection:
                row = await connection.fetchrow(
                    """
                    SELECT id, contribution_id, asset_id, name, type, status, published, deployed, updated_by
                    FROM neump.update_mcp(
                        p_id => $1,
                        p_status => $2,
                        p_updated_by => $3
                    )
                    LIMIT 1
                    """,
                    kwargs.get("id"),
                    "in_review",
                    enterprise_mail_name,
                )

            if not row:
                return UpdateMcpContributionOutput(
                    status="failed",
                    status_message="MCP contribution not found or update failed",
                    data=UpdateMcpContributionData(mcp_details=[]),
                )

            return UpdateMcpContributionOutput(
                status="success",
                status_message="MCP contribution moved to review successfully",
                data=UpdateMcpContributionData(
                    mcp_details=[
                        MCPContributionStatusItem(
                            id=row["id"],
                            contribution_id=row["contribution_id"],
                            asset_id=row["asset_id"],
                            name=row["name"],
                            mcp_type=row["type"],
                            status=row["status"],
                            published=row["published"],
                            deployed=row["deployed"],
                            updated_by=row["updated_by"],
                        )
                    ]
                ),
            )

        except Exception as e:
            return UpdateMcpContributionOutput(
                status="failed",
                status_message=f"Unable to review MCP contribution: {str(e)}",
                data=UpdateMcpContributionData(mcp_details=[]),
            )


'''
mutation ReviewMcpContribution {
    reviewMcpContribution(id: 1) {
        status
        statusMessage
        data {
            mcpDetails {
                id
                contributionId
                assetId
                name
                mcpType
                status
                published
                deployed
                updatedBy
            }
        }
    }
}
'''
