from graphene import Mutation, String

from schemas.graphql.deleteRepositorySchema import (
	DeleteRepositoryOutputSchema,
	DeleteRepositoryDetails,
)
from services.deleteRepositoryService import (
	delete_ado_repository,
	TOOL_NAME,
)
from services.scmMcpCommon import DEFAULT_ADO_BASE_URL, DEFAULT_SCM_TYPE


class DeleteRepositoryMutation(Mutation):
	"""
	GraphQL mutation to delete (deprovision) a repository in Azure DevOps
	and revoke collaborator access, via the SCM MCP
	`deprovision_repo_and_revoke_access` tool.
	"""

	class Arguments:
		repo_name = String(required=True)
		admin_token = String(required=True)
		collaborator_username = String(required=True)
		namespace = String(required=True)   # ADO organization
		workspace = String(required=True)   # ADO project
		base_url = String()
		scmType = String()

	Output = DeleteRepositoryOutputSchema

	async def mutate(
		self,
		info,
		repo_name,
		admin_token,
		collaborator_username,
		namespace,
		workspace,
		base_url=DEFAULT_ADO_BASE_URL,
		scmType=DEFAULT_SCM_TYPE,
	):
		try:
			result = await delete_ado_repository(
				admin_token=admin_token,
				namespace=namespace,
				workspace=workspace,
				repo_name=repo_name,
				collaborator_username=collaborator_username,
				base_url=base_url,
				scm_type=scmType,
			)

			is_success = (result.get("status") == "success")
			return DeleteRepositoryOutputSchema(
				status="success" if is_success else "failed",
				status_code=200 if is_success else 500,
				details=DeleteRepositoryDetails(
					tool_name=result.get("tool_name"),
					status=result.get("status"),
					message=result.get("message"),
					data=result.get("data") or {},
				),
			)

		except Exception as e:
			return DeleteRepositoryOutputSchema(
				status="failed",
				status_code=500,
				details=DeleteRepositoryDetails(
					tool_name=TOOL_NAME,
					status="failed",
					message=str(e),
					data={},
				),
			)
