import graphene
from graphene import ObjectType, Int, List, String

class UserAssetsModel(ObjectType):
    favorite_assets = List(String)
    recentlyused_assets = List(String)

class FetchUserAssetsOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = graphene.Field(UserAssetsModel)
