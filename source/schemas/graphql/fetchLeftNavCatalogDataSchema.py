import graphene


class LeftNavCatalogDataType(graphene.ObjectType):
    catalog_data_id = graphene.Int()
    catalog_data_name = graphene.String()
    is_active = graphene.Boolean()
    icon = graphene.String()


class LeftNavCatalogType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_description = graphene.String()
    catalog_items = graphene.List(LeftNavCatalogDataType)


class FetchLeftNavCatalogResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(LeftNavCatalogType)
