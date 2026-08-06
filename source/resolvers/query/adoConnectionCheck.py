from schemas.graphql.adoConnectionCheckSchema import (
    AdoConnectionCheckOutputSchema,
    AdoConnectionCheckDetails,
)
from services.adoConnectionCheckService import (
    check_ado_org_connection,
    DEFAULT_ADO_BASE_URL,
    DEFAULT_SCM_TYPE,
    TOOL_NAME,
)


async def ado_connection_check(
    root,
    info,
    token,
    namespace,
    workspace,
    base_url=DEFAULT_ADO_BASE_URL,
    scmType=DEFAULT_SCM_TYPE,
):
    try:
        result = await check_ado_org_connection(
            token=token,
            namespace=namespace,
            workspace=workspace,
            base_url=base_url,
            scm_type=scmType,
        )
        is_success = (result.get('status') == 'success')
        return AdoConnectionCheckOutputSchema(
            status='success' if is_success else 'failed',
            status_code=200 if is_success else 500,
            details=AdoConnectionCheckDetails(
                tool_name=result.get('tool_name'),
                status=result.get('status'),
                message=result.get('message'),
                data=result.get('data') or {},
            ),
        )
    except Exception as e:
        return AdoConnectionCheckOutputSchema(
            status='failed',
            status_code=500,
            details=AdoConnectionCheckDetails(
                tool_name=TOOL_NAME,
                status='failed',
                message=str(e),
                data={},
            ),
        )

