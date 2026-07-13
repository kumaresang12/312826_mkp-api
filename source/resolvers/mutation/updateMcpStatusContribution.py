import graphene

from connector.database.postgresConnector import DBConnectionError, get_db_pool
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER
from schemas.graphql.updateMcpContributionSchema import (
    MCPContributionStatusItem,
    UpdateMcpContributionData,
    UpdateMcpContributionOutput,
)


class UpdateMcpStatusContribution(graphene.Mutation):
    class Arguments:
        id = graphene.Int(required=True)
        status = graphene.String(required=True)

    Output = UpdateMcpContributionOutput

    @require_roles_with_response( 
        UpdateMcpContributionOutput, 
        ADMIN, REVIEWER, 
        unauthorized_kwargs={"data": UpdateMcpContributionData(mcp_details=[])}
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
                    SELECT id, contribution_id, asset_id, name, type, version, publisher, status, published, deployed, updated_by
                    FROM neump.update_mcp(
                        p_id => $1,
                        p_status => $2,
                        p_updated_by => $3
                    )
                    LIMIT 1
                    """,
                    kwargs.get("id"),
                    kwargs.get("status"),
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
                status_message="MCP contribution status updated successfully",
                data=UpdateMcpContributionData(
                    mcp_details=[
                        MCPContributionStatusItem(
                            id=row["id"],
                            contribution_id=row["contribution_id"],
                            asset_id=row["asset_id"],
                            name=row["name"],
                            mcp_type=row["type"],
                            version=row["version"],
                            publisher=row["publisher"],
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
                status_message=f"Unable to update MCP contribution status: {str(e)}",
                data=UpdateMcpContributionData(mcp_details=[]),
            )


'''
mutation UpdateMcpStatusContribution {
    updateMcpStatusContribution(id: 1, status: "approved") {
        status
        statusMessage
        data {
            mcpDetails {
                id
                contributionId
                assetId
                name
                mcpType
                version
                publisher
                status
                published
                deployed
                updatedBy
            }
        }
    }
}
'''
 