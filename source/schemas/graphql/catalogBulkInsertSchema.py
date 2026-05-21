import graphene
from graphene.types.generic import GenericScalar


class CatalogBulkInsertInput(graphene.InputObjectType):
    catalog = GenericScalar(required=True)
    catalog_data = graphene.List(GenericScalar, required=True)
    department_data = graphene.List(GenericScalar, required=False)
    asset_type_data = graphene.List(GenericScalar, required=False)
    default_validations_data = graphene.List(GenericScalar, required=False)
    agents = graphene.List(GenericScalar, required=True)
    non_compliant_agents = graphene.List(GenericScalar, required=False)
    agent_authentications = graphene.List(GenericScalar, required=False)
    runtime_configuration_data = graphene.List(GenericScalar, required=False)
    llm_config_data = graphene.List(GenericScalar, required=False)

class CatalogBulkInsertResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = GenericScalar()

