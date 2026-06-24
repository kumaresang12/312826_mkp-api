import graphene

from schemas.graphql.appConfigSecretstoreInputSchema import AppConfigSecretstoreType


class AppConfigSecretstoreResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(AppConfigSecretstoreType)


class AppConfigSecretstoreListResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(AppConfigSecretstoreType)


class AppConfigSecretstoreMutationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()
