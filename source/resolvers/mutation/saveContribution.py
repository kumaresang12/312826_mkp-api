from uuid import uuid4
import json
from graphene import Mutation, String, Int, Float, NonNull, List, Boolean, JSONString
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveContributionSchema import SaveContributionOutputSchema
from services.contributeService import create_agent, upload_to_object_store
from services.fetchSCMConfigService import fetch_scm_config
from services.mcpService import create_repo
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()

class SaveContributionMutation(Mutation):
    class Arguments:
        agent_type = NonNull(String)
        name = NonNull(String)
        description = String()
        audience = List(String)
        version = String()
        department_id = Int()
        domain_ids = List(Int)
        capabilities = List(String)
        a2a_compliant = Boolean()
        mcp_compliant = Boolean()
        time_saved_per_exec = Float()
        cost_per_exec = Float()
        est_roi = Float()
        est_time_per_month = Float()
        est_net_val_per_month = Float()
        created_by = NonNull(String)
        catalog_id = List(Int)
        catalog_data_id = List(Int)
        usage = JSONString()
        integration = List(String)
        manifest = NonNull(JSONString)

    Output = SaveContributionOutputSchema

    @require_roles_with_response(
        SaveContributionOutputSchema,
        ADMIN, CONTRIBUTOR,
        unauthorized_kwargs={
            "status_details": "Unauthorized",
            "contribution_id": None,
            "agent_id": None,
            "repo_url": None,
            "branch": None,
            "final_manifest": None,
        }
    )
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            scm_details = await fetch_scm_config()
            scm = scm_details[0]

            base_url = scm.repo_url
            organization = scm.organization
            token_name = scm.token_name

            MCP_SERVERS = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http"
                }
            }

            scm_type = {
                "GitHub Enterprise": "github",
                "GitLab": "gitlab",
            }.get(scm.scm_name)

            repo_details = await create_repo(
                base_url=base_url,
                org_name=organization,
                repo_name=kwargs["name"],
                admin_token=token_name.strip(),
                collaborator_username=kwargs["created_by"],
                visibility="private",
                description="Initial commit",
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type
            )

            if not repo_details or repo_details.get("status") == "error" or not repo_details.get("data") or not repo_details["data"].get("repo"):
                return SaveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=repo_details.get("message", "Repository creation failed") if repo_details else "Repository creation failed",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None
                )

            # contribution_id = repo_details["repo_id"]
            contribution_id = uuid4()

            data = {
                **kwargs,
                "contribution_id": contribution_id,
                "repo_url": repo_details["data"]["repo"]["url"],
                "branch": repo_details["data"]["repo"]["feature_branch"]
            }

            created, agent_id, reason = await create_agent(
                db_pool=db_pool,
                **data
            )

            if not created or not agent_id:
                return SaveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=reason or "Contribution submission failed",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None
                )
            
            manifest = kwargs.get("manifest", {})
            source = manifest.get("source") or {}
            source["repoUrl"] = repo_details["data"]["repo"]["url"]
            source["branch"] = repo_details["data"]["repo"]["feature_branch"]
            manifest["source"] = source

            tool_response =  await upload_to_object_store(
                content=manifest, 
                file_name="manifest.json", 
                file_path= f"contribution/agent/{contribution_id}/manifest/manifest.json"
            )

            payload = json.loads(tool_response[0]["text"])
            upload_status_code = payload.get("status_code")

            if int(upload_status_code) >= 400:
                return SaveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None
                )

            return SaveContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details=f"Contribution submitted successfully",
                contribution_id=str(contribution_id),
                agent_id=agent_id,
                repo_url=repo_details["data"]["repo"]["url"],
                branch=repo_details["data"]["repo"]["feature_branch"],
                final_manifest=manifest
            )

        except Exception as e:
            print(f"Error creating contribution: {str(e)}")
            return SaveContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                agent_id=None,
                repo_url=None,
                branch=None,
                final_manifest=None
            )
        

'''
mutation saveContribution {
    saveContribution(
        agentType: "<agent_type>"
        name: "<agent_name>"
        description: "<agent_desc>"
        audience: "<audience>"
        capabilities: ["<cap1>", "<cap2>"]
        departmentId: <dep_id>
        domainIds: [1, 2]
        version: "<version>"
        a2aCompliant: true
        mcpCompliant: false
        timeSavedPerExec: <time_in_min>
        costPerExec: <cost>
        estRoi: <roi>
        estTimePerMonth: <time_in_hour>
        estNetValPerMonth: <cost>
        createdBy: "<user>"
        catalogId: [<catalog_id1>, <catalog_id2>]
        catalogDataId: [<catalog_data_id1>, <catalog_data_id2>]
        usage: "<usage json>"
        integration: ["<integration1>", "<integration2>"]
        manifest: "<manifest json>"
    ) {
        statusCode
        statusMessage
        statusDetails
        contributionId
        agentId
        repoUrl
        branch
        finalManifest
    }
}
'''