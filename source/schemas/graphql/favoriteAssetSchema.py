import graphene
from graphene import ObjectType, Int, String, List

class FavoriteAssetResponse(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()
