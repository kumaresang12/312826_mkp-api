import graphene


class TenantType(graphene.ObjectType):
	id = graphene.ID()
	code = graphene.String()
	name = graphene.String()
	description = graphene.String()
	max_depth = graphene.Int()
	status = graphene.String()
	created_by = graphene.String()
	updated_by = graphene.String()
	created_at = graphene.DateTime()
	updated_at = graphene.DateTime()


class BaseResponse(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()


class TenantMutationResponseType(BaseResponse):
	data = graphene.Field(TenantType)
