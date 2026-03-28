import graphene


class RuntimeType(graphene.ObjectType):

    runtime_id = graphene.Int()
    runtime_name = graphene.String()
    description = graphene.String()
    runtime_service = graphene.String()
    runtime_type = graphene.String()
    cloud_provider = graphene.String()
    common_runtime_type = graphene.String()
    namespace = graphene.String()
    runtime_input_registration_details = graphene.JSONString()
    runtime_output_registration_details = graphene.JSONString()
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
