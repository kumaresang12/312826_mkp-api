import graphene


class DBValidationType(graphene.ObjectType):
    toolName = graphene.String()
    status = graphene.String()
    message = graphene.String()


class ValidationDetailsType(graphene.ObjectType):
    overallStatus = graphene.String()
    validations = graphene.List(DBValidationType)


class DBConnectionResponseType(graphene.ObjectType):
    status = graphene.String()
    statusCode = graphene.Int()
    details = graphene.Field(ValidationDetailsType)
