import graphene
from graphene.types.generic import GenericScalar


class UpdateNodeInput(graphene.InputObjectType):
	name = graphene.String()
	slug = graphene.String()
	description = graphene.String()
	icon = graphene.String()
	sort_order = graphene.Int()
	metadata = GenericScalar()
	updated_by = graphene.String()
