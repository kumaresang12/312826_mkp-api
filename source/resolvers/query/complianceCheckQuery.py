import graphene
from connector.database.postgresConnector import get_db_pool
import services.complianceCheckServicegraphql as service
from schemas.graphql.complianceCheckTypeSchema import (
    ComplianceCheckResponseType,
    ComplianceCheckListResponseType
)


class ComplianceCheckQuery(graphene.ObjectType):
    fetch_active_compliance_checks = graphene.Field(
        ComplianceCheckListResponseType,
        asset_type=graphene.String(),
        contribution_type=graphene.String()
    )
    compliance_check = graphene.Field(
        ComplianceCheckResponseType,
        compliance_check_id=graphene.Int(required=True)
    )
    fetch_compliance_check_config = graphene.Field(ComplianceCheckListResponseType)

    async def resolve_fetch_active_compliance_checks(self, info, asset_type=None, contribution_type=None):
        pool = await get_db_pool()

        if asset_type and contribution_type:
            data = await service.get_compliance_checks_by_asset_and_contribution(
                pool, asset_type, contribution_type
            )
        else:
            data = await service.get_all_compliance_checks(pool)

        return ComplianceCheckListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )

    async def resolve_fetch_compliance_check_config(self, info):
        pool = await get_db_pool()
        data = await service.get_all_compliance_checks_setting(pool)

        return ComplianceCheckListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )

    async def resolve_compliance_check(self, info, compliance_check_id):
        pool = await get_db_pool()
        check = await service.get_compliance_check_by_id(pool, compliance_check_id)

        if not check:
            return ComplianceCheckResponseType(
                status_code=404,
                status_message="Failed",
                data=None
            )

        return ComplianceCheckResponseType(
            status_code=200,
            status_message="Success",
            data=check
        )

