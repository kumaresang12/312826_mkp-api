import graphene
from connector.database.postgresConnector import get_db_pool
import services.appConfigServicegraphql as service
from schemas.graphql.appConfigTypeSchema import (
    AppConfigResponseType,
    AppConfigListResponseType
)


class AppConfigQuery(graphene.ObjectType):

    fetch_config_by_type_and_name = graphene.Field(
        AppConfigResponseType,
        config_type=graphene.String(required=True),
        config_name=graphene.String(required=True)
    )

    fetch_config_by_id = graphene.Field(
        AppConfigResponseType,
        config_id=graphene.Int(required=True)
    )

    fetch_configs_by_type = graphene.Field(
        AppConfigListResponseType,
        config_type=graphene.String(required=True)
    )

    async def resolve_fetch_config_by_type_and_name(self, info, config_type, config_name):
        pool = await get_db_pool()
        data = await service.get_config_by_type_and_name(pool, config_type, config_name)

        if not data:
            return AppConfigResponseType(
                status_code=404,
                status_message="Failed",
                data=None
            )

        return AppConfigResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )

    async def resolve_fetch_config_by_id(self, info, config_id):
        pool = await get_db_pool()
        data = await service.get_config_by_id(pool, config_id)

        if not data:
            return AppConfigResponseType(
                status_code=404,
                status_message="Failed",
                data=None
            )

        return AppConfigResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )

    async def resolve_fetch_configs_by_type(self, info, config_type):
        pool = await get_db_pool()
        data = await service.get_all_configs_by_type(pool, config_type)

        
        if not data:
            return AppConfigListResponseType(
                status_code=404,
                status_message="Failed",
                data=None
            )

        return AppConfigResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )
