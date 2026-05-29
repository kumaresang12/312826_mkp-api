import graphene
from graphene.types.generic import GenericScalar

class ValidateA2AAgentOutput(graphene.ObjectType):
    statusCode = graphene.Int()
    statusMessage = graphene.String()
    data = GenericScalar()