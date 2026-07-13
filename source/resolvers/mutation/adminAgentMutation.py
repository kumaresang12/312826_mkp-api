import graphene
from connector.database.postgresConnector import get_db_pool
import services.adminAgentServicegraphql as service
from schemas.graphql.adminAgentInputSchema import AdminAgentCreateInput, AdminAgentUpdateInput
from schemas.graphql.adminAgentTypeSchema import AdminAgentMutationResponseType


class CreateAdminAgent(graphene.Mutation):
    class Arguments:
        input = AdminAgentCreateInput(required=True)

    Output = AdminAgentMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()
        agent_id = await service.create_admin_agent(pool, dict(input))
        return AdminAgentMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Admin agent created with ID {agent_id}"
        )


class UpdateAdminAgent(graphene.Mutation):
    class Arguments:
        admin_agent_id = graphene.Int(required=True)
        input = AdminAgentUpdateInput(required=True)

    Output = AdminAgentMutationResponseType

    async def mutate(self, info, admin_agent_id, input):
        pool = await get_db_pool()
        updated = await service.update_admin_agent(pool, admin_agent_id, input.is_active)

        if not updated:
            return AdminAgentMutationResponseType(
                status_code=404,
                status_message="Admin agent not found",
                data=None
            )

        return AdminAgentMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Admin agent updated successfully"
        )


class DeleteAdminAgent(graphene.Mutation):
    class Arguments:
        admin_agent_id = graphene.Int(required=True)

    Output = AdminAgentMutationResponseType

    async def mutate(self, info, admin_agent_id):
        pool = await get_db_pool()
        result = await service.delete_admin_agent(pool, admin_agent_id)

        if result == "DELETE 0":
            return AdminAgentMutationResponseType(
                status_code=404,
                status_message="Admin agent not found",
                data=None
            )

        return AdminAgentMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Admin agent deleted successfully"
        )


class AdminAgentMutation(graphene.ObjectType):
    create_admin_agent = CreateAdminAgent.Field()
    update_admin_agent = UpdateAdminAgent.Field()
    delete_admin_agent = DeleteAdminAgent.Field()
