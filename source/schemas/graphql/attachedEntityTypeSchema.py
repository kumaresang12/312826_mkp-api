import graphene
from graphene.types.generic import GenericScalar


class AttachedEntityType(graphene.ObjectType):
	id = graphene.ID()
	tenant_id = graphene.ID()
	node_id = graphene.ID()
	owner_service = graphene.String()
	entity_type = graphene.String()
	entity_id = graphene.String()
	relation_metadata = GenericScalar()
	attached_by = graphene.String()
	attached_at = graphene.DateTime()
	detached_by = graphene.String()
	detached_at = graphene.DateTime()


class AttachEntityResponseType(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()
	data = graphene.Field(AttachedEntityType)
