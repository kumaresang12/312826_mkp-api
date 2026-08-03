import graphene


class BulkAgentSecretItem(graphene.ObjectType):
    agent_id = graphene.String()
    name = graphene.String()
    agent_authentication_id = graphene.String()
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.JSONString()


class BulkSecretOutputSchema(graphene.ObjectType):
    success = graphene.Boolean()
    status_code = graphene.Int()
    status_message = graphene.String()
    message = graphene.String()
    total = graphene.Int()
    fetched = graphene.Int()
    failed = graphene.Int()
    results = graphene.List(BulkAgentSecretItem)
