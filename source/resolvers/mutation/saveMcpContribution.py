import json
import base64
import os
from uuid import uuid4

import graphene
from graphene import JSONString
from graphene.types.generic import GenericScalar

from connector.database.postgresConnector import DBConnectionError, get_db_pool
from services.contributeService import upload_to_object_store, add_attached_entity
from services.secretStore.secretStoreClient import create_secret_in_store
from schemas.graphql.saveMcpContributionSchema import (
    MCPContributionItem,
    SaveMcpContributionData,
    SaveMcpContributionOutput,
)
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

class SaveMcpContribution(graphene.Mutation):
    class Arguments:
        name = graphene.String(required=True)
        mcp_type = graphene.String(required=True)
        version = graphene.String(required=True)
        publisher = graphene.String(required=False)
        tenant_id = graphene.Int(required=False)
        node_id = graphene.Int(required=False)
        description = graphene.String(required=False)
        license = graphene.String(required=False)
        domain = graphene.List(graphene.Int, required=False)
        capabilities = graphene.List(graphene.String, required=False)
        integrations = graphene.List(graphene.String, required=False)
        runtime = graphene.String(required=False)
        updated_by = graphene.String(required=False)
        usage = GenericScalar(required=False)
        manifest = JSONString(required=True)
        auth_details = graphene.String(required=False)
        request_headers = graphene.String(required=False)

    Output = SaveMcpContributionOutput

    @require_roles_with_response(
        SaveMcpContributionOutput,
        ADMIN, CONTRIBUTOR,
        unauthorized_kwargs={"data": SaveMcpContributionData(mcp_details=[])},
    )
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user")

            payload = kwargs
            manifest_input = payload.get("manifest")
            if not manifest_input:
                return SaveMcpContributionOutput(
                    status="failed",
                    status_message="manifest is required",
                    data=SaveMcpContributionData(mcp_details=[]),
                )

            if isinstance(manifest_input, str):
                try:
                    manifest_content = json.loads(manifest_input)
                except json.JSONDecodeError:
                    return SaveMcpContributionOutput(
                        status="failed",
                        status_message="manifest must be a valid JSON string",
                        data=SaveMcpContributionData(mcp_details=[]),
                    )
            elif isinstance(manifest_input, dict):
                manifest_content = manifest_input
            else:
                return SaveMcpContributionOutput(
                    status="failed",
                    status_message="manifest must be a JSON object or JSON string",
                    data=SaveMcpContributionData(mcp_details=[]),
                )

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            required_fields = {
                "name": payload.get("name"),
                "mcp_type": payload.get("mcp_type"),
                "version": payload.get("version"),
            }
            missing = [key for key, value in required_fields.items() if value in (None, "")]
            if missing:
                return SaveMcpContributionOutput(
                    status="failed",
                    status_message=f"Missing required input fields: {', '.join(missing)}",
                    data=SaveMcpContributionData(mcp_details=[]),
                )

            node_id = payload.get("node_id")

            user_email = user.get("email") if isinstance(user, dict) else None
            enterprise_mail_name = user_email.split("@")[0] if user_email and "@" in user_email else None
            publisher = payload.get("publisher") or enterprise_mail_name
            updated_by = payload.get("updated_by") or enterprise_mail_name

            if not publisher:
                return SaveMcpContributionOutput(
                    status="failed",
                    status_message="publisher is required when user context email is not available",
                    data=SaveMcpContributionData(mcp_details=[]),
                )

            def _list_or_none(value):
                return value if isinstance(value, list) else None

            usage_value = payload.get("usage")
            usage_json = json.dumps(usage_value) if usage_value is not None else None
            mcp_contribution_id = uuid4()

            auth_details = payload.get("auth_details")
            if isinstance(auth_details, str):
                auth_details = auth_details.strip()
                try:
                    auth_details = json.loads(base64.b64decode(auth_details).decode("utf-8")) if auth_details else None
                except Exception as exc:
                    raise Exception("auth_details must be a valid base64 encoded JSON string") from exc

            has_auth_details = isinstance(auth_details, dict) and len(auth_details) > 0

            request_headers = payload.get("request_headers")
            if isinstance(request_headers, str):
                request_headers = request_headers.strip()
                try:
                    request_headers = json.loads(base64.b64decode(request_headers).decode("utf-8")) if request_headers else None
                except Exception as exc:
                    raise Exception("request_headers must be a valid base64 encoded JSON string")

            has_request_headers = isinstance(request_headers, list) and len(request_headers) > 0

            async with db_pool.acquire() as connection:
                existing_mcp = await connection.fetchval("SELECT 1 FROM neump.mcp WHERE LOWER(name) = LOWER($1) LIMIT 1", payload.get("name"))

                if existing_mcp:
                    return SaveMcpContributionOutput(
                        status="failed",
                        status_message="MCP already exists",
                        data=SaveMcpContributionData(mcp_details=[]),
                    )

                async with connection.transaction():
                    try:
                        created = await connection.fetchrow(
                            """
                            SELECT id, contribution_id, asset_id, created_at
                            FROM neump.create_mcp(
                                p_name => $1,
                                p_type => $2,
                                p_version => $3,
                                p_publisher => $4,
                                p_tenant_id => $5,
                                p_node_id => $6,
                                p_description => $7,
                                p_license => $8,
                                p_domain => $9,
                                p_capabilities => $10,
                                p_integrations => $11,
                                p_runtime => $12,
                                p_published => $13,
                                p_active => $14,
                                p_status => $15,
                                p_deployed => $16,
                                p_usage => $17::jsonb,
                                p_contribution_id => $18::uuid,
                                p_merge_ref => $19,
                                p_updated_by => $20
                            )
                            """,
                            payload.get("name"),
                            payload.get("mcp_type"),
                            payload.get("version"),
                            publisher,
                            payload.get("tenant_id"),
                            node_id,
                            payload.get("description"),
                            payload.get("license"),
                            _list_or_none(payload.get("domain")),
                            _list_or_none(payload.get("capabilities")),
                            _list_or_none(payload.get("integrations")),
                            payload.get("runtime"),
                            False,
                            True,
                            "submitted",
                            False,
                            usage_json,
                            mcp_contribution_id,
                            "",
                            updated_by,
                        )
                    except Exception as create_err:
                        if "p_usage" not in str(create_err) and "does not exist" not in str(create_err) and "expected str" not in str(create_err):
                            raise

                        created = await connection.fetchrow(
                            """
                            SELECT id, contribution_id, asset_id, created_at
                            FROM neump.create_mcp(
                                p_name => $1,
                                p_type => $2,
                                p_version => $3,
                                p_publisher => $4,
                                p_tenant_id => $5,
                                p_node_id => $6,
                                p_description => $7,
                                p_license => $8,
                                p_domain => $9,
                                p_capabilities => $10,
                                p_integrations => $11,
                                p_runtime => $12,
                                p_published => $13,
                                p_active => $14,
                                p_status => $15,
                                p_deployed => $16,
                                p_merge_ref => $17,
                                p_updated_by => $18
                            )
                            """,
                            payload.get("name"),
                            payload.get("mcp_type"),
                            payload.get("version"),
                            publisher,
                            payload.get("tenant_id"),
                            node_id,
                            payload.get("description"),
                            payload.get("license"),
                            _list_or_none(payload.get("domain")),
                            _list_or_none(payload.get("capabilities")),
                            _list_or_none(payload.get("integrations")),
                            payload.get("runtime"),
                            False,
                            True,
                            "submitted",
                            False,
                            "",
                            updated_by,
                        )

                    if not created:
                        raise Exception("Failed to insert MCP contribution")

                    manifest_path_id = created.get("contribution_id")

                    if has_auth_details or has_request_headers:
                        secret_name = f"riaimkp/{os.getenv('ENVIRONMENT')}/mcp/authentication/{created['id']}"
                        combined_secret_payload = {
                            "auth_details": auth_details if has_auth_details else {},
                            "request_headers": request_headers if has_request_headers else [],
                        }

                        try:
                            await create_secret_in_store(
                                name=secret_name,
                                key_pairs=combined_secret_payload
                            )
                        except Exception as secret_err:
                            raise Exception(f"Secret creation failed: {str(secret_err)}") from secret_err

                        mcp_connection = manifest_content.setdefault("mcp_connection", {})
                        mcp_connection["secret_store_reference"] = secret_name

                    tool_response = await upload_to_object_store(
                        content=manifest_content,
                        file_name="manifest.json",
                        file_path=f"contribution/mcp/{manifest_path_id}/manifest/manifest.json",
                    )

                    upload_payload = json.loads(tool_response[0]["text"])
                    upload_status_code = upload_payload.get("status_code")

                    if int(upload_status_code) >= 400:
                        raise Exception("Manifest upload failed")

            if payload.get("tenant_id") and payload.get("node_id"):
                attached_entity_id = await add_attached_entity(
                    db_pool=db_pool,
                    tenant_id=payload.get("tenant_id"),
                    node_id=payload.get("node_id"),
                    entity_type=payload.get("mcp_type"),
                    entity_id=f"mcp_{created['id']}",
                    owner_service="mcp",
                    attached_by=updated_by,
                )

                if not attached_entity_id:
                    return SaveMcpContributionOutput(
                        status="failed",
                        status_message="Failed to attach mcp entity",
                        data=SaveMcpContributionData(mcp_details=[]),
                    )


            mcp_details = [
                MCPContributionItem(
                    id=created["id"],
                    contribution_id=created.get("contribution_id") or mcp_contribution_id,
                    asset_id=created["asset_id"],
                    name=payload.get("name"),
                    mcp_type=payload.get("mcp_type"),
                    version=payload.get("version"),
                    publisher=publisher,
                    usage=payload.get("usage"),
                    created_at=created["created_at"].isoformat() if created["created_at"] else None,
                )
            ]

            return SaveMcpContributionOutput(
                status="success",
                status_message="MCP contribution saved successfully",
                data=SaveMcpContributionData(mcp_details=mcp_details),
            )

        except Exception as e:
            return SaveMcpContributionOutput(
                status="failed",
                status_message=f"Unable to save MCP contribution: {str(e)}",
                data=SaveMcpContributionData(mcp_details=[]),
            )


'''
mutation SaveMcpContribution {
    saveMcpContribution(
        name: "<name>",
        mcpType: "deployed",
        version: "1.0.0",
        tenantId: 1,
        nodeId: 1,
        description: "<description>",
        license: "MIT",
        domain: [1, 2],
        capabilities: ["cap1", "cap2"],
        integrations: ["int1", "int2"],
        runtime: "python3.11",
        usage: {rating: "4.8", total_runs: "10"},
        manifest: "<manifest_json_string>"
        authDetails: "<auth_details_encoded_string>",
        requestHeaders: "<request_headers_encoded_string>"
    ) {
        status
        statusMessage
        data {
            mcpDetails {
                id
                assetId
                name
                mcpType
                version
                publisher
                usage
                createdAt
            }
        }
    }
}
''' 
