import graphene


class RuntimeCreateInput(graphene.InputObjectType):

    runtime_name = graphene.String(required=True)
    endpoint = graphene.String()
    description = graphene.String()
    runtime_framework_name = graphene.String()
    cloud_provider = graphene.String()
    region = graphene.String()
    status = graphene.String()
    is_active = graphene.Boolean()


class RuntimeUpdateInput(graphene.InputObjectType):

    runtime_name = graphene.String()
    endpoint = graphene.String()
    description = graphene.String()
    runtime_framework_name = graphene.String()
    cloud_provider = graphene.String()
    region = graphene.String()
    status = graphene.String()
    is_active = graphene.Boolean()
