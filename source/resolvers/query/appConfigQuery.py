import graphene

from connector.database.postgresConnector import get_db_pool
import services.appConfigServicegraphql as service

from schemas.graphql.appConfigTypeSchema import (
    AppConfigResponseType,
    AppConfigListResponseType,
)

from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


class AppConfigQuery(graphene.ObjectType):
    fetch_config_by_type_and_name = graphene.Field(
        AppConfigResponseType,
        config_type=graphene.String(required=True),
        config_name=graphene.String(required=True),
    )

    fetch_config_by_id = graphene.Field(
        AppConfigResponseType,
        config_id=graphene.Int(required=True),
    )

    fetch_configs_by_type = graphene.Field(
        AppConfigListResponseType,
        config_type=graphene.String(required=True),
    )

    @require_roles_with_response(AppConfigResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_config_by_type_and_name(
        self,
        info,
        config_type,
        config_name,
    ):
        try:
            pool = await get_db_pool()

            data = await service.get_config_by_type_and_name(
                pool,
                config_type,
                config_name,
            )

            if not data:
                return AppConfigResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None,
                )

            return AppConfigResponseType(
                status_code=200,
                status_message="Success",
                data=data,
            )

        except ValueError as exc:
            return AppConfigResponseType(
                status_code=400,
                status_message=str(exc),
                data=None,
            )

        except Exception as exc:
            return AppConfigResponseType(
                status_code=500,
                status_message=str(exc),
                data=None,
            )

    @require_roles_with_response(AppConfigResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_config_by_id(self, info, config_id):
        try:
            pool = await get_db_pool()

            data = await service.get_config_by_id(pool, config_id)

            if not data:
                return AppConfigResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None,
                )

            return AppConfigResponseType(
                status_code=200,
                status_message="Success",
                data=data,
            )

        except ValueError as exc:
            return AppConfigResponseType(
                status_code=400,
                status_message=str(exc),
                data=None,
            )

        except Exception as exc:
            return AppConfigResponseType(
                status_code=500,
                status_message=str(exc),
                data=None,
            )

    @require_roles_with_response(AppConfigListResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_configs_by_type(self, info, config_type):
        try:
            pool = await get_db_pool()

            data = await service.get_all_configs_by_type(pool, config_type)

            if not data:
                return AppConfigListResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None,
                )

            return AppConfigListResponseType(
                status_code=200,
                status_message="Success",
                data=data,
            )

        except ValueError as exc:
            return AppConfigListResponseType(
                status_code=400,
                status_message=str(exc),
                data=None,
            )

        except Exception as exc:
            return AppConfigListResponseType(
                status_code=500,
                status_message=str(exc),
                data=None,
            )
