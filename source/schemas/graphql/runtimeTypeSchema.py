import graphene


class RuntimeType(graphene.ObjectType):

    runtime_id = graphene.Int()
    runtime_name = graphene.String()
    endpoint = graphene.String()
    description = graphene.String()
    runtime_framework_name = graphene.String()
    cloud_provider = graphene.String()
    region = graphene.String()
    status = graphene.String()
    is_active = graphene.Boolean()

    created_at = graphene.DateTime()
    updated_at = graphene.DateTime()


class RuntimeListResponseType(graphene.ObjectType):

    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(RuntimeType)


class RuntimeMutationResponseType(graphene.ObjectType):

    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()
