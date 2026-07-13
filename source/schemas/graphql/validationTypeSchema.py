import graphene
from schemas.graphql.validationInputSchema import ValidationType


class ValidationResponseType(graphene.ObjectType):

    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(ValidationType)


class ValidationListResponseType(graphene.ObjectType):

    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(ValidationType)


class ValidationMutationResponseType(graphene.ObjectType):

    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()