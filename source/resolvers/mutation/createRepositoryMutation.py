from graphene import Mutation, String

from schemas.graphql.createRepositorySchema import (
	CreateRepositoryOutputSchema,
	CreateRepositoryDetails,
)
from services.createRepositoryService import (
	create_ado_repository,
	TOOL_NAME,
)
from services.scmMcpCommon import DEFAULT_ADO_BASE_URL, DEFAULT_SCM_TYPE


class CreateRepositoryMutation(Mutation):
	"""
	GraphQL mutation to create (provision) a new repository in Azure DevOps
	and add a collaborator, via the SCM MCP `provision_repo_with_collaborator`
	tool.
	"""

	class Arguments:
		repo_name = String(required=True)
		admin_token = String(required=True)
		collaborator_username = String(required=True)
		namespace = String(required=True)   # ADO organization
		workspace = String(required=True)   # ADO project
		service_account_username = String()  # ADO-only, optional but recommended
		visibility = String()                # "private" (default) | "public"
		description = String()
		base_url = String()
		scmType = String()

	Output = CreateRepositoryOutputSchema

	async def mutate(
		self,
		info,
		repo_name,
		admin_token,
		collaborator_username,
		namespace,
		workspace,
		service_account_username=None,
		visibility="private",
		description="",
		base_url=DEFAULT_ADO_BASE_URL,
		scmType=DEFAULT_SCM_TYPE,
	):
		try:
			result = await create_ado_repository(
				admin_token=admin_token,
				namespace=namespace,
				workspace=workspace,
				repo_name=repo_name,
				collaborator_username=collaborator_username,
				service_account_username=service_account_username,
				visibility=visibility,
				description=description,
				base_url=base_url,
				scm_type=scmType,
			)

			is_success = (result.get("status") == "success")
			return CreateRepositoryOutputSchema(
				status="success" if is_success else "failed",
				status_code=200 if is_success else 500,
				details=CreateRepositoryDetails(
					tool_name=result.get("tool_name"),
					status=result.get("status"),
					message=result.get("message"),
					data=result.get("data") or {},
				),
			)

		except Exception as e:
			return CreateRepositoryOutputSchema(
				status="failed",
				status_code=500,
				details=CreateRepositoryDetails(
					tool_name=TOOL_NAME,
					status="failed",
					message=str(e),
					data={},
				),
			)
