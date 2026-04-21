import graphene


class RegistryConfigInput(graphene.InputObjectType):
    registry_server = graphene.String(required=True)
    registry_type = graphene.String(required=True)   # e.g. gitlab, Azure, AWS
    username = graphene.String(required=True)
    password = graphene.String(required=True)


class RegistryConfigOutput(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()


class RegistryConfigModel(graphene.ObjectType):
    id = graphene.Int()
    registry_server = graphene.String()
    registry_type = graphene.String()
    username = graphene.String()


class FetchRegistryConfigOutput(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(RegistryConfigModel)
