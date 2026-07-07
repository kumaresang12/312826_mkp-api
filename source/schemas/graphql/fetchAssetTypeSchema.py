from graphene import ObjectType,Int,String,Boolean,List,Float

class AssetType(ObjectType):
    asset_type_id = Int()
    asset_type_name = String()
    description = String()
    is_active = Boolean()
    is_enabled = Boolean()
    image = String()
    reference_table_name = String()
    label = String()
    display_name = String()


class AssetTypeOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(AssetType)
