import graphene
from graphene.types.generic import GenericScalar


class ValidateA2AAgentData(graphene.ObjectType):
    validManifest = graphene.Boolean()
    validA2Aagent = graphene.Boolean()

    errors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)
    suggestions = graphene.List(graphene.String)

    agentName = graphene.String()
    agentMode = graphene.String()

    # Additional diagnostic fields
    streaming = graphene.Boolean()
    inputMode = graphene.String()
    responseKind = graphene.String()
    taskState = graphene.String()

    agentResponseSummary = GenericScalar()
    rawAgentResponse = GenericScalar()
    manifestHealthResult = GenericScalar()


class ValidateA2AAgentOutput(graphene.ObjectType):
    data = graphene.Field(ValidateA2AAgentData)
    statusCode = graphene.Int()
    statusMessage = graphene.String()