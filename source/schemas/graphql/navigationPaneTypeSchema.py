import graphene
from schemas.graphql.navigationPaneInputSchema import NavigationPaneType


class NavigationPaneResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(NavigationPaneType)


class NavigationPaneListResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(NavigationPaneType)


class NavigationPaneMutationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()
