import graphene
from graphene.types.generic import GenericScalar


class AttachEntityInput(graphene.InputObjectType):
	owner_service = graphene.String()
	entity_type = graphene.String(required=True)
	entity_id = graphene.String(required=True)
	relation_metadata = GenericScalar()
	attached_by = graphene.String()
