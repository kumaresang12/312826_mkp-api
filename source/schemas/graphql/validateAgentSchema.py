import graphene
from graphene.types.generic import GenericScalar


class ValidateAgentInput(graphene.InputObjectType):
    manifest = GenericScalar(required=True)
    mcpConfig = GenericScalar()
    a2aConfig = GenericScalar()

class ValidateAgentData(graphene.ObjectType):
    validManifest = graphene.Boolean()
    errors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)

    agentName = graphene.String()
    agentMode = graphene.String()
    healthStatus = graphene.Int()
    chatStatus = graphene.String()

    chatResponse = GenericScalar()
    runtimeContext = GenericScalar()
    mcpDetails = GenericScalar()
    a2aDetails = GenericScalar()

class ValidateAgentOutput(graphene.ObjectType):
    data = graphene.Field(ValidateAgentData)
    status_code  = graphene.Int(name="statusCode")
    status_message  = graphene.String(name="statusMessage")
