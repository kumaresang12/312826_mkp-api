import graphene
from graphene.types.generic import GenericScalar

class ValidateAgentData(graphene.ObjectType):
    validManifest = graphene.Boolean()
    errors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)
    suggestions = graphene.List(graphene.String)

    agentName = graphene.String()
    agentMode = graphene.String()
    healthStatus = graphene.Int()
    chatStatus = graphene.String()

    chatResponse = GenericScalar()
    uiValidation = GenericScalar()
    mcpDetails = GenericScalar()
    a2aDetails = GenericScalar()
    llmAnalysis   = GenericScalar()

class ValidateAgentOutput(graphene.ObjectType):
    data = graphene.Field(ValidateAgentData)
    statusCode = graphene.Int()
    statusMessage = graphene.String()
