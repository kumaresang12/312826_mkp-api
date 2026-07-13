import graphene


class CatalogItemInput(graphene.InputObjectType):
    asset_type_name = graphene.String(required=True)
    is_active = graphene.Boolean(required=True)


class AssetTypeBulkInput(graphene.InputObjectType):
    items = graphene.List(CatalogItemInput, required=True)


class AssetTypeItemResponseType(graphene.ObjectType):
    asset_type_id = graphene.Int()
    asset_type_name = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    image = graphene.String()
    reference_table_name = graphene.String()
    label = graphene.String()
    message = graphene.String()


class AssetTypeMutationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(AssetTypeItemResponseType)
