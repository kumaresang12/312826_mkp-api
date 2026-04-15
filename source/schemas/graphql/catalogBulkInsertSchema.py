import graphene
from graphene.types.generic import GenericScalar


class CatalogBulkInsertInput(graphene.InputObjectType):
    catalog = GenericScalar(required=True)
    catalog_data = graphene.List(GenericScalar, required=True)
    department_data = graphene.List(GenericScalar, required=False)
    asset_type_data = graphene.List(GenericScalar, required=False)
    default_validations_data = graphene.List(GenericScalar, required=False)
    agents = graphene.List(GenericScalar, required=True)


class CatalogBulkInsertResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = GenericScalar()

