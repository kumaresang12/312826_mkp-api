import graphene


class DisplayCardToggleInput(graphene.InputObjectType):
    card_items_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)


class UpdateDisplayCardItemsInput(graphene.InputObjectType):
    card_items = graphene.List(DisplayCardToggleInput)


class UpdateDisplayCardItemsResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
