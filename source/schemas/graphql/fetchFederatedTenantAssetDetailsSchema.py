import graphene
from graphene.types.datetime import DateTime
from graphene.types.generic import GenericScalar

from schemas.graphql.authAgentTypeSchema import AgentAuthenticationType


class FederatedAssetDetailType(graphene.ObjectType):
    assets_id = graphene.String()
    asset_name = graphene.String()
    description = graphene.String()
    price = graphene.Int()
    image = graphene.String()
    agent_protocol = graphene.String()
    provider = graphene.String()


class FederatedIndustryDetailType(graphene.ObjectType):
    industry_id = graphene.Int()
    industry_name = graphene.String()
    asset_details = graphene.List(FederatedAssetDetailType)


class FederatedCatalogGroupType(graphene.ObjectType):
    solution_id = graphene.Int()
    solution_name = graphene.String()
    industry_details = graphene.List(FederatedIndustryDetailType)


class FederatedSubcatalogType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_data_id = graphene.Int()
    catalog_data_name = graphene.String()
    is_active = graphene.Boolean()
    icon = graphene.String()


class FederatedAgentType(graphene.ObjectType):
    agent_id = graphene.Int()
    asset_id = graphene.String()
    agent_type = graphene.String()
    contribution_id = graphene.String()
    name = graphene.String()
    description = graphene.String()
    audience = graphene.List(graphene.String)
    version = graphene.String()
    capabilities = graphene.List(graphene.String)
    domain_ids = graphene.List(graphene.Int)
    department_id = graphene.Int()
    repo_url = graphene.String()
    ecr_url = graphene.String()
    branch = graphene.String()
    agent_endpoint = graphene.String()
    validation_status = graphene.String()
    is_publish = graphene.Boolean()
    is_active = graphene.Boolean()
    a2a_compliant = graphene.Boolean()
    mcp_compliant = graphene.Boolean()
    time_saved_per_exec = graphene.Float()
    cost_per_exec = graphene.Float()
    est_roi = graphene.Float()
    est_time_per_month = graphene.Float()
    est_net_val_per_month = graphene.Float()
    created_by = graphene.String()
    created_at = DateTime()
    updated_at = DateTime()
    catalog_id = graphene.List(graphene.Int)
    catalog_data_id = graphene.List(graphene.Int)
    catalog_data_names = graphene.List(graphene.String)
    provider = graphene.String()
    image = graphene.String()
    price = graphene.Int()
    agent_protocol = graphene.String()
    federated_tenant_id = graphene.Int()
    agent_authentications = graphene.List(AgentAuthenticationType)


class FetchFederatedTenantAssetDetailsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    catalogdata = graphene.List(GenericScalar)
    subcatalogdata = graphene.List(GenericScalar)
    Agentdata = graphene.List(GenericScalar)
    catalog_data = graphene.List(FederatedCatalogGroupType)
    subcatalog_data = graphene.List(FederatedSubcatalogType)
    agent_data = graphene.List(FederatedAgentType)
