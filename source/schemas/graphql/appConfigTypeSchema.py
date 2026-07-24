import graphene

from schemas.graphql.appConfigInputSchema import AppConfigType, AppConfigTypeWithoutSecret


class AppConfigResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(AppConfigTypeWithoutSecret)


class AppConfigListResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(AppConfigType)


class AppConfigMutationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()
