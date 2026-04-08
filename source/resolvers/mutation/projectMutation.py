import graphene
from connector.database.postgresConnector import get_db_pool
import services.projectDetailsServicegraphql as service
from schemas.graphql.projectInputSchema import ProjectCreateInput
from schemas.graphql.projectTypeSchema import ProjectMutationResponseType


class CreateProject(graphene.Mutation):
    class Arguments:
        input = ProjectCreateInput(required=True)

    Output = ProjectMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()
        project_id = await service.create_project(pool, dict(input))

        return ProjectMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Project created with ID: {project_id}",
        )


class UpdateProject(graphene.Mutation):
    class Arguments:
        project_id = graphene.Int(required=True)
        input = ProjectCreateInput(required=True)

    Output = ProjectMutationResponseType

    async def mutate(self, info, project_id, input):
        pool = await get_db_pool()
        result = await service.update_project(pool, project_id, dict(input))

        if result == "UPDATE 0":
            return ProjectMutationResponseType(
                status_code=404,
                status_message="Failed",
                data=f"Project with ID {project_id} not found",
            )

        return ProjectMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Project updated successfully",
        )


class DeleteProject(graphene.Mutation):
    class Arguments:
        project_id = graphene.Int(required=True)

    Output = ProjectMutationResponseType

    async def mutate(self, info, project_id):
        pool = await get_db_pool()
        result = await service.delete_project(pool, project_id)

        if result == "DELETE 0":
            return ProjectMutationResponseType(
                status_code=404,
                status_message="Failed",
                data=f"Project with ID {project_id} not found",
            )

        return ProjectMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Project with ID {project_id} deleted successfully",
        )


class ProjectMutation(graphene.ObjectType):
    create_project = CreateProject.Field()
    update_project = UpdateProject.Field()
    delete_project = DeleteProject.Field()
