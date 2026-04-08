import graphene


class CatalogToggleInput(graphene.InputObjectType):
    catalog_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)


class CatalogDataToggleInput(graphene.InputObjectType):
    catalog_data_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)


class SaveCatalogDataInput(graphene.InputObjectType):
    catalogs = graphene.List(CatalogToggleInput)
    catalog_items = graphene.List(CatalogDataToggleInput)


class SaveCatalogDataResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
