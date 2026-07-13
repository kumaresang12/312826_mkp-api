import graphene
from graphene.types.generic import GenericScalar

class AssetModel(graphene.ObjectType):
    assets_id = graphene.String()
    asset_name = graphene.String()
    description = graphene.String()
    price = graphene.Int()
    image = graphene.String()
    agent_protocol = graphene.String()
    provider = graphene.String()

class IndustryModel(graphene.ObjectType):
    industry_id = graphene.Int()
    industry_name = graphene.String()
    asset_details = graphene.List(AssetModel)

class SolutionCatalogModel(graphene.ObjectType):
    solution_id = graphene.Int()
    solution_name = graphene.String()
    industry_details = graphene.List(IndustryModel)

class CatalogOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(GenericScalar)
    
