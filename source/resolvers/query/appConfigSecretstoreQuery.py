import graphene
from connector.database.postgresConnector import get_db_pool

import services.appConfigSecretstoreServicegraphql as service

from schemas.graphql.appConfigSecretstoreTypeSchema import (
    AppConfigSecretstoreResponseType,
    AppConfigSecretstoreListResponseType
)

from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


class AppConfigSecretstoreQuery(graphene.ObjectType):
    fetch_config_secretstore_by_type_and_name = graphene.Field(
        AppConfigSecretstoreResponseType,
        config_type=graphene.String(required=True),
        config_name=graphene.String(required=True)
    )

    fetch_config_secretstore_by_id = graphene.Field(
        AppConfigSecretstoreResponseType,
        config_id=graphene.Int(required=True)
    )

    fetch_config_secretstores_by_type = graphene.Field(
        AppConfigSecretstoreListResponseType,
        config_type=graphene.String(required=True)
    )

    @require_roles_with_response(AppConfigSecretstoreResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_config_secretstore_by_type_and_name(
        self,
        info,
        config_type,
        config_name
    ):
        try:
            pool = await get_db_pool()

            data = await service.get_config_secretstore_by_type_and_name(
                pool,
                config_type,
                config_name
            )

            if not data:
                return AppConfigSecretstoreResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None
                )

            return AppConfigSecretstoreResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except ValueError as e:
            return AppConfigSecretstoreResponseType(
                status_code=500,
                status_message=str(e),
                data=None
            )

    @require_roles_with_response(AppConfigSecretstoreResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_config_secretstore_by_id(self, info, config_id):
        try:
            pool = await get_db_pool()

            data = await service.get_config_secretstore_by_id(pool, config_id)

            if not data:
                return AppConfigSecretstoreResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None
                )

            return AppConfigSecretstoreResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except ValueError as e:
            return AppConfigSecretstoreResponseType(
                status_code=500,
                status_message=str(e),
                data=None
            )

    @require_roles_with_response(AppConfigSecretstoreListResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_config_secretstores_by_type(self, info, config_type):
        try:
            pool = await get_db_pool()

            data = await service.get_all_config_secretstores_by_type(pool, config_type)

            if not data:
                return AppConfigSecretstoreListResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None
                )

            return AppConfigSecretstoreListResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except ValueError as e:
            return AppConfigSecretstoreListResponseType(
                status_code=500,
                status_message=str(e),
                data=None
            )
