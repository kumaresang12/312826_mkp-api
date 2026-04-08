import graphene


class CatalogSearchResult(graphene.ObjectType):
    asset_id = graphene.String()
    name = graphene.String()
    description = graphene.String()
    score = graphene.Float()


class CatalogSearchResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    search_result = graphene.List(CatalogSearchResult)
