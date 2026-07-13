import graphene


class DisplayCardItemType(graphene.ObjectType):
    card_items_id = graphene.Int()
    card_name = graphene.String()
    description = graphene.String()
    logo = graphene.String()
    is_active = graphene.Boolean()


class FetchDisplayCardResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(DisplayCardItemType)
