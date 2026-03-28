import graphene


class CatalogDataType(graphene.ObjectType):
    catalog_data_id = graphene.Int()
    catalog_data_name = graphene.String()
    is_active = graphene.Boolean()
    icon = graphene.String()


class CatalogType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_description = graphene.String()
    is_active = graphene.Boolean()
    catalog_items = graphene.List(CatalogDataType)


class FetchCatalogDataResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(CatalogType)
