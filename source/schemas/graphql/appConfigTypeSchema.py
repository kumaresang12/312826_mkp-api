import graphene

from schemas.graphql.appConfigInputSchema import AppConfigType


class AppConfigResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(AppConfigType)


class AppConfigListResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(AppConfigType)


class AppConfigMutationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()
