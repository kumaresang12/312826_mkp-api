import graphene

class EmailNotificationSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()