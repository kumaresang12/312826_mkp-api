import graphene
from connector.database.postgresConnector import get_db_pool
import services.projectDetailsServicegraphql as service
from schemas.graphql.projectTypeSchema import (
    ProjectListResponseType,
    ProjectResponseType,
)


class ProjectQuery(graphene.ObjectType):
    projects = graphene.Field(ProjectListResponseType)
    project = graphene.Field(
        ProjectResponseType,
        project_id=graphene.Int(required=True),
    )

    async def resolve_projects(self, info):
        pool = await get_db_pool()
        data = await service.get_all_projects(pool)

        return ProjectListResponseType(
            status_code=200,
            status_message="Success",
            data=data,
        )

    async def resolve_project(self, info, project_id):
        pool = await get_db_pool()
        project = await service.get_project_by_id(pool, project_id)

        if not project:
            return ProjectResponseType(
                status_code=404,
                status_message="Failed",
                data=None,
            )

        return ProjectResponseType(
            status_code=200,
            status_message="Success",
            data=project,
        )
