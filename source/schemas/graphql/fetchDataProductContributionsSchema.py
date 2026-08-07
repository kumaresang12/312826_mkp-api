import graphene


class DataProductContributionItemModel(graphene.ObjectType):
    id = graphene.Int()
    contribution_id = graphene.UUID()
    asset_id = graphene.String()
    name = graphene.String()
    description = graphene.String()
    data_product_type = graphene.String()
    version = graphene.String()
    publisher = graphene.String()
    domain = graphene.List(graphene.Int)
    department = graphene.Int()
    department_name = graphene.String()
    published = graphene.Boolean()
    contribution_status = graphene.String()
    catalog = graphene.List(graphene.Int)
    catalog_data = graphene.List(graphene.Int)
    usage = graphene.JSONString()
    duration = graphene.String()
    enabled_for_user = graphene.Boolean()


class FetchDataProductContributionsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(DataProductContributionItemModel)
