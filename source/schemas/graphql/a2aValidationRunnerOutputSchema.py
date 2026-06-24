import graphene
from graphene.types.generic import GenericScalar


class BaseResponseModel(graphene.ObjectType):
    status = graphene.String()
    status_message = graphene.String()


class AgentDetails(BaseResponseModel):
    data = GenericScalar()