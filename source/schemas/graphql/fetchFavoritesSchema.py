import graphene
from graphene import ObjectType, Int, List, String
from graphene.types.generic import GenericScalar

class UserAssetsModel(ObjectType):
    favorite_assets = List(GenericScalar)
    recentlyused_assets = List(GenericScalar)

class FetchUserAssetsOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = graphene.Field(UserAssetsModel)
