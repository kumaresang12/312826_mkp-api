import graphene
from connector.database.postgresConnector import get_db_pool
import services.navigationPaneServicegraphql as service

from schemas.graphql.navigationPaneInputSchema import (
    NavigationPaneCreateInput,
    NavigationPaneUpdateInput,
    SaveNavigationPaneConfigInput
)

from schemas.graphql.navigationPaneTypeSchema import (
    NavigationPaneMutationResponseType
)


class AddNavigationPane(graphene.Mutation):

    class Arguments:
        input = NavigationPaneCreateInput(required=True)

    Output = NavigationPaneMutationResponseType

    async def mutate(self, info, input):

        pool = await get_db_pool()

        pane_id = await service.create_navigation_pane(
            pool,
            dict(input)
        )

        return NavigationPaneMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Navigation pane created with ID {pane_id}"
        )


class UpdateNavigationPane(graphene.Mutation):

    class Arguments:
        navigation_pane_id = graphene.Int(required=True)
        input = NavigationPaneUpdateInput(required=True)

    Output = NavigationPaneMutationResponseType

    async def mutate(self, info, navigation_pane_id, input):

        pool = await get_db_pool()

        updated = await service.update_navigation_pane(
            pool,
            navigation_pane_id,
            dict(input)
        )

        if not updated:
            return NavigationPaneMutationResponseType(
                status_code=404,
                status_message="Navigation pane not found",
                data=None
            )

        return NavigationPaneMutationResponseType(
            status_code=200,
            status_message="Navigation pane updated successfully",
            data="Success"
        )


class DeleteNavigationPane(graphene.Mutation):

    class Arguments:
        navigation_pane_id = graphene.Int(required=True)

    Output = NavigationPaneMutationResponseType

    async def mutate(self, info, navigation_pane_id):

        pool = await get_db_pool()

        result = await service.delete_navigation_pane(
            pool,
            navigation_pane_id
        )

        if result == "DELETE 0":
            return NavigationPaneMutationResponseType(
                status_code=404,
                status_message="Navigation pane not found",
                data=None
            )

        return NavigationPaneMutationResponseType(
            status_code=200,
            status_message="Navigation pane deleted successfully",
            data="Success"
        )


class SaveNavigationPaneConfig(graphene.Mutation):

    class Arguments:
        input = SaveNavigationPaneConfigInput(required=True)

    Output = NavigationPaneMutationResponseType

    async def mutate(self, info, input):

        pool = await get_db_pool()

        panes_data = [dict(pane) for pane in input.panes]

        updated_count = await service.save_navigation_pane_config(
            pool,
            panes_data
        )

        return NavigationPaneMutationResponseType(
            status_code=200,
            status_message="Navigation pane configuration saved successfully",
            data=f"{updated_count} records updated"
        )


class NavigationPaneMutation(graphene.ObjectType):

    add_navigation_pane = AddNavigationPane.Field()

    update_navigation_pane = UpdateNavigationPane.Field()

    delete_navigation_pane = DeleteNavigationPane.Field()

    save_navigation_pane_config = SaveNavigationPaneConfig.Field()
