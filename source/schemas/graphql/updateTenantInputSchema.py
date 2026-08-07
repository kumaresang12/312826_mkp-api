import graphene


class UpdateTenantInput(graphene.InputObjectType):
	name = graphene.String()
	description = graphene.String()
	max_depth = graphene.Int()
	updated_by = graphene.String()
