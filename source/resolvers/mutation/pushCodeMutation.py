from graphene import Mutation, String, List
from graphene.types.generic import GenericScalar

from schemas.graphql.pushCodeSchema import (
	PushCodeOutputSchema,
	PushCodeDetails,
)
from services.pushCodeService import (
	push_code_to_ado_repository,
	TOOL_NAME,
)
from services.scmMcpCommon import DEFAULT_ADO_BASE_URL, DEFAULT_SCM_TYPE


class PushCodeMutation(Mutation):
	"""
	GraphQL mutation to commit (push) new/updated/deleted files into an
	existing Azure DevOps repository via the SCM MCP `commit_code` tool.

	`files` is a list of objects. Each object may look like:
		{ "path": "src/app.py", "content": "<utf-8 text>", "action": "create" }
		{ "path": "README.md",  "content": "<utf-8 text>", "action": "update" }
		{ "path": "old.py",                                 "action": "delete" }
	"""

	class Arguments:
		repository = String(required=True)        # ADO repo name
		token = String(required=True)             # ADO PAT
		branch = String(required=True)
		commit_message = String(required=True)
		files = List(GenericScalar, required=True)
		base_url = String()
		scmType = String()

	Output = PushCodeOutputSchema

	async def mutate(
		self,
		info,
		repository,
		token,
		branch,
		commit_message,
		files,
		base_url=DEFAULT_ADO_BASE_URL,
		scmType=DEFAULT_SCM_TYPE,
	):
		try:
			result = await push_code_to_ado_repository(
				token=token,
				repository=repository,
				branch=branch,
				commit_message=commit_message,
				files=files,
				base_url=base_url,
				scm_type=scmType,
			)

			is_success = (result.get("status") == "success")
			return PushCodeOutputSchema(
				status="success" if is_success else "failed",
				status_code=200 if is_success else 500,
				details=PushCodeDetails(
					tool_name=result.get("tool_name"),
					status=result.get("status"),
					message=result.get("message"),
					data=result.get("data") or {},
				),
			)

		except Exception as e:
			return PushCodeOutputSchema(
				status="failed",
				status_code=500,
				details=PushCodeDetails(
					tool_name=TOOL_NAME,
					status="failed",
					message=str(e),
					data={},
				),
			)
