import graphene
from graphene.types.generic import GenericScalar


class ValidateA2AAgentInput(graphene.InputObjectType):
    a2aConfig = GenericScalar(required=True)
    manifestFile = GenericScalar(required=True)
    agentName = graphene.String(required=True)


class ValidateA2AAgentOutput(graphene.ObjectType):
    statusCode = graphene.Int()
    statusMessage = graphene.String()
    data = GenericScalar()