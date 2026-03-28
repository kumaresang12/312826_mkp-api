# validateMCPAgentSchema.py

import graphene
from graphene.types.generic import GenericScalar


# -----------------------------------
# MCP Tool Type
# -----------------------------------
class MCPTool(graphene.ObjectType):
    name = graphene.String()
    description = graphene.String()


# -----------------------------------
# Response Data
# -----------------------------------
class ValidateMCPData(graphene.ObjectType):
    validMcp = graphene.Boolean()
    errors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)
    mcpEndpoint = graphene.String()
    toolCount = graphene.Int()
    tools = graphene.List(MCPTool)
    analysis = graphene.String()
    recommendations = graphene.List(graphene.String)


# -----------------------------------
# Main Response Wrapper
# -----------------------------------
class ValidateMCPResponse(graphene.ObjectType):
    statusCode = graphene.Int()
    statusMessage = graphene.String()
    data = graphene.Field(ValidateMCPData)


# -----------------------------------
# Input Type
# -----------------------------------
class ValidateMCPInput(graphene.InputObjectType):
    manifest = GenericScalar(required=True)


# -----------------------------------
# Query Definition
# -----------------------------------
class ValidateMCPAgentQuery(graphene.ObjectType):
    validateMCPAgent = graphene.Field(
        ValidateMCPResponse,
        input=ValidateMCPInput(required=True)
    )

    # ✅ FIX: Make resolver async
    async def resolve_validateMCPAgent(parent, info, input):
        from resolvers.validateMCPAgentQuery import validate_mcp_agent
        return await validate_mcp_agent(parent, info, input)
