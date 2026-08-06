"""
Thin GraphQL resolver for verifying connectivity to a GitLab group
via the same SCM MCP `test_scm_org_connection` tool used for ADO.

Reuses:
	- services.scmMcpCommon         (shared MCP plumbing)
	- services.adoConnectionCheckService.check_ado_org_connection
	  (provider-agnostic under the hood; passes scm_type through)
	- schemas.graphql.adoConnectionCheckSchema.AdoConnectionCheckOutputSchema
	  (provider-agnostic response shape)
"""
from schemas.graphql.adoConnectionCheckSchema import (
	AdoConnectionCheckOutputSchema,
	AdoConnectionCheckDetails,
)
from services.adoConnectionCheckService import check_ado_org_connection, TOOL_NAME


DEFAULT_GITLAB_BASE_URL = "https://gitlab.com"
DEFAULT_GITLAB_SCM_TYPE = "gitlab"


async def gitlab_connection_check(
	root,
	info,
	token,
	namespace,                                 # GitLab group
	workspace="",                              # not used by GitLab; kept for tool contract
	base_url=DEFAULT_GITLAB_BASE_URL,
	scmType=DEFAULT_GITLAB_SCM_TYPE,
):
	try:
		result = await check_ado_org_connection(
			token=token,
			namespace=namespace,
			workspace=workspace or "",
			base_url=base_url or DEFAULT_GITLAB_BASE_URL,
			scm_type=scmType or DEFAULT_GITLAB_SCM_TYPE,
		)

		is_success = (result.get("status") == "success")
		return AdoConnectionCheckOutputSchema(
			status="success" if is_success else "failed",
			status_code=200 if is_success else 500,
			details=AdoConnectionCheckDetails(
				tool_name=result.get("tool_name"),
				status=result.get("status"),
				message=result.get("message"),
				data=result.get("data") or {},
			),
		)

	except Exception as e:
		return AdoConnectionCheckOutputSchema(
			status="failed",
			status_code=500,
			details=AdoConnectionCheckDetails(
				tool_name=TOOL_NAME,
				status="failed",
				message=str(e),
				data={},
			),
		)
