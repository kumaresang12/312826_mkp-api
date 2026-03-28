import graphene


class RuntimeCreateInput(graphene.InputObjectType):

    runtime_name = graphene.String(required=True)
    description = graphene.String()
    runtime_service = graphene.String()
    runtime_type = graphene.String(required=True)

    cloud_provider = graphene.String()
    common_runtime_type = graphene.String()
    namespace = graphene.String()

    runtime_input_registration_details = graphene.JSONString()
    status = graphene.String()
    is_active = graphene.Boolean()


class RuntimeUpdateInput(graphene.InputObjectType):

    runtime_name = graphene.String()
    description = graphene.String()
    runtime_service = graphene.String()
    runtime_type = graphene.String()

    cloud_provider = graphene.String()
    common_runtime_type = graphene.String()
    namespace = graphene.String()

    runtime_input_registration_details = graphene.JSONString()
    status = graphene.String()
    is_active = graphene.Boolean()
