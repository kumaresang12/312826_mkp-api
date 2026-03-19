import graphene


class OperationResult(graphene.ObjectType):
    # Represents each Milvus operation result
    name = graphene.String(required=True)
    success = graphene.Boolean(required=True)
    message = graphene.String(required=True)


class ValidationData(graphene.ObjectType):
    validation_successful = graphene.Boolean(required=True)
    operations = graphene.List(OperationResult, required=True)


class ValidationResponse(graphene.ObjectType):
    status_code = graphene.Int(required=True)
    status_message = graphene.String(required=True)
    data = graphene.Field(ValidationData)
