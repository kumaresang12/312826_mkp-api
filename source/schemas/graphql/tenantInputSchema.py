import graphene


class CreateTenantInput(graphene.InputObjectType):
	code = graphene.String(required=True)
	name = graphene.String(required=True)
	description = graphene.String()
	max_depth = graphene.Int(default_value=9)
	created_by = graphene.String()

