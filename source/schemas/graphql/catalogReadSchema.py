import graphene


class CatalogItemType(graphene.ObjectType):
    asset_type_id = graphene.Int()
    asset_type_name = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    image = graphene.String()
    reference_table_name = graphene.String()
    label = graphene.String()


class CatalogQueryResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(CatalogItemType)
