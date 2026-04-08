import graphene
from graphene import ObjectType, String, Int, List

class CatalogDataModel(ObjectType):
    catalog_data_id = Int()
    catalog_data_name = String()
    icon = String()

class CatalogModel(ObjectType):
    catalog_id = Int()
    catalog_name = String()
    catalog_description = String()
    catalog_data = List(CatalogDataModel)

class FetchCatalogOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(CatalogModel)
