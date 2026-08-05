import graphene
from graphene.types.generic import GenericScalar


class CreateNodeInput(graphene.InputObjectType):
    parent_id = graphene.ID()
    name = graphene.String(required=True)
    slug = graphene.String(required=True)
    description = graphene.String()
    icon = graphene.String()
    sort_order = graphene.Int(default_value=0)
    metadata = GenericScalar()
    created_by = graphene.String()
