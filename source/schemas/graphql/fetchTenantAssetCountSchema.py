import graphene


class AssetCountSummaryType(graphene.ObjectType):
    Agents = graphene.Int()
    MCPs = graphene.Int()
    total_count = graphene.Int()


class AssetCountSubcatalogType(graphene.ObjectType):
    id = graphene.Int()
    level = graphene.String()
    name = graphene.String()
    Agents = graphene.Int()
    MCPs = graphene.Int()
    total_count = graphene.Int()


class AssetCountCatalogType(graphene.ObjectType):
    id = graphene.Int()
    level = graphene.String()
    name = graphene.String()
    Agents = graphene.Int()
    MCPs = graphene.Int()
    total_count = graphene.Int()
    subcatalogs = graphene.List(AssetCountSubcatalogType)


class FetchTenantAssetCountOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    tenant_name = graphene.String()
    grand_total = graphene.Field(AssetCountSummaryType)
    catalogs = graphene.List(AssetCountCatalogType)
