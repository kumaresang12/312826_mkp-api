import graphene

class DBConnectionInput(graphene.InputObjectType):
    host = graphene.String(required=True)
    port = graphene.Int(required=True)
    user = graphene.String(required=True)
    password = graphene.String(required=True)
    database = graphene.String(required=True)
