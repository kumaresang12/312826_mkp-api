import graphene


class AddCatalogInput(graphene.InputObjectType):
    catalog_name = graphene.String(required=True)
    catalog_description = graphene.String()


class CatalogItemResponseType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_description = graphene.String()
    is_active = graphene.Boolean()


class AddCatalogResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(CatalogItemResponseType)
