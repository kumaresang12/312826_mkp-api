import graphene


class InstallAgentToIHOutputSchema(graphene.ObjectType):
    status_code    = graphene.Int()
    status_message = graphene.String()
    succeeded      = graphene.List(graphene.String)  # asset_ids installed successfully
    failed         = graphene.List(graphene.String)  # "asset_id: reason" for each failure
