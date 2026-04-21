import graphene


class ContainerRegistryInput(graphene.InputObjectType):
    registry_server = graphene.String(required=True)
    username = graphene.String(required=True)
    password = graphene.String(required=True)
    image_name = graphene.String()   # required for pull / push, optional for connectivity
    image_tag = graphene.String()    # required for pull / push, optional for connectivity


class ContainerRegistryOutput(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    result = graphene.String()       # raw response string returned by the MCP tool
