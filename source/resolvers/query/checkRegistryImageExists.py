import httpx
import urllib.parse
from schemas.graphql.checkRegistryImageExistsSchema import CheckImageExistsOutput
from services.fetchSCMConfigService import fetch_scm_config
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN,  CONTRIBUTOR

@check_roles_with_response(CheckImageExistsOutput, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":None})
async def check_image_exists(root, info, **kwargs):
    try:
        scm_details = await fetch_scm_config()
        scm = scm_details[0]
        
        GITLAB_BASE_URL = scm.repo_url
        PRIVATE_TOKEN = scm.token_name
        PROJECT_PATH = kwargs.get("project_path")

        headers = {"PRIVATE-TOKEN": PRIVATE_TOKEN.strip()}

        async with httpx.AsyncClient(timeout=10.0) as client:
            encoded_path = urllib.parse.quote_plus(PROJECT_PATH)
            project_url = f"{GITLAB_BASE_URL}/api/v4/projects/{encoded_path}"

            project_response = await client.get(project_url, headers=headers)

            if project_response.status_code != 200:
                raise Exception(f"Failed to get project: {project_response.text}")

            project_id = project_response.json()["id"]

            repos_url = f"{GITLAB_BASE_URL}/api/v4/projects/{project_id}/registry/repositories"
            repos_response = await client.get(repos_url, headers=headers)

            if repos_response.status_code != 200:
                raise Exception(f"Failed to fetch repositories: {repos_response.text}")

            repositories = repos_response.json()

            if not repositories:
                return CheckImageExistsOutput(
                    status_code=200,
                    status_message="No image found",
                    data=False
                )
            # Check if Any Repo Has Tags
            for repo in repositories:
                tags_url = f"{repos_url}/{repo['id']}/tags?per_page=1"
                tags_response = await client.get(tags_url, headers=headers)
                if tags_response.status_code == 200 and tags_response.json():
                    return CheckImageExistsOutput(
                        status_code=200,
                        status_message="Image exists in registry",
                        data=True
                    )
            return CheckImageExistsOutput(
                status_code=200,
                status_message="No image found",
                data=False
            )

    except Exception as e:
        print(f"ERROR in check_image_exists: {str(e)}")
        return CheckImageExistsOutput(
            status_code=500,
            status_message="Failed",
            data=False
        )