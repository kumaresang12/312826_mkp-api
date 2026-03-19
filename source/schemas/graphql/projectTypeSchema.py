import graphene
from schemas.graphql.projectInputSchema import ProjectType


# Base response (same as AdminAgent)
class BaseResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()


# Response for single project
class ProjectResponseType(BaseResponse):
    data = graphene.Field(ProjectType)


# Response for list of projects
class ProjectListResponseType(BaseResponse):
    data = graphene.List(ProjectType)


# Response for mutations
class ProjectMutationResponseType(BaseResponse):
    data = graphene.String()
