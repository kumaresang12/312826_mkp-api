import graphene
from graphene.types.generic import GenericScalar


class ValidateMcpData(graphene.ObjectType):
    validManifest = graphene.Boolean()
    validMcp = graphene.Boolean()

    errors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)
    suggestions = graphene.List(graphene.String)

    agentName = graphene.String()
    agentMode = graphene.String()

    chatStatus = graphene.String()
    chatResponse = GenericScalar()

    runtimeContext = GenericScalar()
    mcpDetails = GenericScalar()


class ValidateMcpOutput(graphene.ObjectType):
    data = graphene.Field(ValidateMcpData)
    statusCode = graphene.Int()
    statusMessage = graphene.String()
