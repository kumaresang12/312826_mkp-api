import graphene


class CatalogDataType(graphene.ObjectType):
    catalog_data_id = graphene.Int()
    catalog_data_name = graphene.String()
    is_active = graphene.Boolean()
    icon = graphene.String()
    total_count = graphene.Int()


class CatalogType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_description = graphene.String()
    is_active = graphene.Boolean()
    catalog_items = graphene.List(CatalogDataType)
    total_count = graphene.Int()


class FetchCatalogDataResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(CatalogType)
    total_agents = graphene.Int()
    total_mcps = graphene.Int()
    total_skills = graphene.Int()
    grand_total = graphene.Int()

