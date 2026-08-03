import graphene
from graphene.types.generic import GenericScalar


class IncrementAgentRunCountResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = GenericScalar()


class FetchAgentRunCountsResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(GenericScalar)
