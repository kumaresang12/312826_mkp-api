import graphene
from connector.database.postgresConnector import get_db_pool
import services.navigationPaneServicegraphql as service
from schemas.graphql.navigationPaneTypeSchema import (
    NavigationPaneResponseType,
    NavigationPaneListResponseType
)


class NavigationPaneQuery(graphene.ObjectType):

    fetch_navigation_pane = graphene.Field(NavigationPaneListResponseType)

    fetch_active_navigation_pane = graphene.Field(NavigationPaneListResponseType)

    navigation_pane = graphene.Field(
        NavigationPaneResponseType,
        navigation_pane_id=graphene.Int(required=True)
    )


    async def resolve_fetch_navigation_pane(self, info):
        pool = await get_db_pool()

        data = await service.get_all_navigation_panes(pool)

        return NavigationPaneListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )


    async def resolve_fetch_active_navigation_pane(self, info):
        pool = await get_db_pool()

        data = await service.get_active_navigation_panes(pool)

        return NavigationPaneListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )


    async def resolve_navigation_pane(self, info, navigation_pane_id):
        pool = await get_db_pool()

        pane = await service.get_navigation_pane_by_id(
            pool,
            navigation_pane_id
        )

        if not pane:
            return NavigationPaneResponseType(
                status_code=404,
                status_message="Failed",
                data="Navigation pane not found"
            )

        return NavigationPaneResponseType(
            status_code=200,
            status_message="Success",
            data=pane
        )
