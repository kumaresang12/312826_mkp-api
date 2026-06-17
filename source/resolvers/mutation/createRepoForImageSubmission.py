from graphene import Mutation, String, Int, Float, NonNull, List, Boolean, JSONString
from schemas.graphql.createRepoForImageSubmissionSchema import CreateRepoForImageSubmissionOutputSchema
from services.fetchSCMConfigService import fetch_scm_config
from services.mcpService import create_repo
import os
from dotenv import load_dotenv
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

if(os.path.exists(".env")):
    load_dotenv()

class CreateRepoForImageSubmissionMutation(Mutation):
    class Arguments:
        name = NonNull(String)
        created_by = NonNull(String)

    Output = CreateRepoForImageSubmissionOutputSchema

    @check_roles_with_response(CreateRepoForImageSubmissionOutputSchema, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"status_details":"User not authorized to perform the action", "repo_url":None, "branch":None,})
    async def mutate(self, info, **kwargs):
        try:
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
                return CreateRepoForImageSubmissionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=repo_details.get("message", "Repository creation failed") if repo_details else "Repository creation failed",
                    repo_url=None,
                    branch=None,
                )
            return CreateRepoForImageSubmissionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Repo Created Successfully",
                repo_url=repo_details["data"]["repo"]["url"],
                branch=repo_details["data"]["repo"]["feature_branch"],
            )
        except Exception as e:
            print(f"Error creating contribution: {str(e)}")
            return CreateRepoForImageSubmissionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                repo_url=None,
                branch=None,
            )
        

'''
mutation saveContribution {
    saveContribution(
        name: "<agent_name>"
        createdBy: "<user>"
    ) {
        statusCode
        statusMessage
        statusDetails
        repoUrl
        branch
    }
}
'''