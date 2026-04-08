import graphene


class AddCatalogDataInput(graphene.InputObjectType):
    catalog_id = graphene.Int(required=True)
    catalog_data_name = graphene.String(required=True)
    is_active = graphene.Boolean(required=True)


class CatalogDataItemResponseType(graphene.ObjectType):
    catalog_data_id = graphene.Int()
    catalog_id = graphene.Int()
    catalog_data_name = graphene.String()
    is_active = graphene.Boolean()


class AddCatalogDataResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(CatalogDataItemResponseType)
