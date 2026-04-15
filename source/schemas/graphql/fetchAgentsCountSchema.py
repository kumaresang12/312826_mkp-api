import graphene


class FetchAgentsCountResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    count = graphene.Int()
