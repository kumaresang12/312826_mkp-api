import graphene
from graphene.types.generic import GenericScalar


class HierarchyNodeCreateType(graphene.ObjectType):
	id = graphene.ID()
	tenant_id = graphene.ID()
	parent_id = graphene.ID()
	name = graphene.String()
	slug = graphene.String()
	description = graphene.String()
	icon = graphene.String()
	depth = graphene.Int()
	sort_order = graphene.Int()
	status = graphene.String()
	metadata = GenericScalar()
	created_by = graphene.String()
	updated_by = graphene.String()
	created_at = graphene.DateTime()
	updated_at = graphene.DateTime()
	archived_at = graphene.DateTime()


class BaseResponse(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()


class HierarchyNodeMutationResponseType(BaseResponse):
	data = graphene.Field(HierarchyNodeCreateType)


class HierarchyNodeCreateMutationResponseType(BaseResponse):
	data = graphene.Field(HierarchyNodeCreateType)
