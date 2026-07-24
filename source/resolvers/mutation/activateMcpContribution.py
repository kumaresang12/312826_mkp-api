import graphene
import os
from dotenv import load_dotenv

from connector.database.postgresConnector import DBConnectionError, get_db_pool
from services.contributeService import fetch_from_object_store
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER
from schemas.graphql.updateMcpContributionSchema import (
    MCPContributionStatusItem,
    UpdateMcpContributionData,
    UpdateMcpContributionOutput,
)

if(os.path.exists(".env")):
    load_dotenv()


class ActivateMcpContribution(graphene.Mutation):
    class Arguments:
        id = graphene.Int(required=True)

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
            row = None

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            async with db_pool.acquire() as connection:
                current = await connection.fetchrow(
                    """
                    SELECT id, contribution_id, asset_id, status, active
                    FROM neump.get_mcp_by_id($1)
                    LIMIT 1
                    """,
                    kwargs.get("id"),
                )

                if not current:
                    return UpdateMcpContributionOutput(
                        status="failed",
                        status_message="MCP contribution not found",
                        data=UpdateMcpContributionData(mcp_details=[]),
                    )

                current_status = (current["status"] or "").strip().lower()
                is_active = bool(current["active"])

                if current_status != "approved" or not is_active:
                    return UpdateMcpContributionOutput(
                        status="failed",
                        status_message="MCP contribution can be activated only when status is approved and active is true",
                        data=UpdateMcpContributionData(mcp_details=[]),
                    )

                if os.getenv('SERVER_MODE') == "production":
                    manifest_path_id = current.get("contribution_id") or current.get("asset_id")
                    embedding_asset_id = current.get("asset_id") or current.get("contribution_id")
                    manifest = await fetch_from_object_store(
                        file_name="manifest.json",
                        file_path=f"contribution/mcp/{manifest_path_id}/manifest/manifest.json"
                    )

                    if not manifest:
                        return UpdateMcpContributionOutput(
                            status="failed",
                            status_message="Manifest not found for MCP contribution",
                            data=UpdateMcpContributionData(mcp_details=[]),
                        )

                    embedding_response = await create_agent_embeddings({
                        "asset_id": embedding_asset_id,
                        "manifest": manifest,
                    })

                    if embedding_response.get("status_code") == 1:
                        return UpdateMcpContributionOutput(
                            status="failed",
                            status_message=embedding_response.get("status_message") or "Embedding creation failed",
                            data=UpdateMcpContributionData(mcp_details=[]),
                        )

                row = await connection.fetchrow(
                    """
                    SELECT id, contribution_id, asset_id, name, type, version, publisher, status, published, deployed, updated_by
                    FROM neump.update_mcp(
                        p_id => $1,
                        p_published => $2,
                        p_deployed => $3,
                        p_updated_by => $4
                    )
                    LIMIT 1
                    """,
                    kwargs.get("id"),
                    True,
                    True,
                    enterprise_mail_name,
                )

            if not row:
                return UpdateMcpContributionOutput(
                    status="failed",
                    status_message="MCP contribution not found or activation failed",
                    data=UpdateMcpContributionData(mcp_details=[]),
                )

            return UpdateMcpContributionOutput(
                status="success",
                status_message="MCP contribution activated successfully",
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
                status_message=f"Unable to activate MCP contribution: {str(e)}",
                data=UpdateMcpContributionData(mcp_details=[]),
            )


'''
mutation ActivateMcpContribution {
    activateMcpContribution(id: 1) {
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
 