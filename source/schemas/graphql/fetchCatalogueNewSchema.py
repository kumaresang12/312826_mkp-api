from graphene import String, ObjectType, List, Int, Boolean

class Catalogue(ObjectType):
    catalog_id = Int()
    federated_tenant_id = Int()
    catalog_name = String()
    catalog_description = String()
    is_active = Boolean()

class FetchCatalogueNewOutput(ObjectType):
    status_code = String()
    status_message = String()
    data = List(Catalogue)